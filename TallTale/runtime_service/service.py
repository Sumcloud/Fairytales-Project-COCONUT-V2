"""Local runtime service the game talks to (127.0.0.1 only). The API key never enters the game.

POST /interpret  {play_id, node_id, text, attempt} -> {action: branch|reask|buttons, branch_id, reply, ...}
POST /route      the game's route_log at an ending (backup copy; also written locally by the game)
GET  /health
Every interpret call is written immediately to plays/<play_id>/play.jsonl.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from ..config import AppConfig
from ..gateway import Gateway
from ..logging import JsonlLogger
from ..planner.schema import StoryPlan
from ..providers import ProviderError
from .schema import InterpretRequest, InterpretResponse, InterpretResult


class PlayContext:
    def __init__(self, cfg: AppConfig, run_dir: Path, play_id: str, providers):
        self.cfg = cfg
        self.run_dir = Path(run_dir)
        self.play_id = play_id
        self.final = json.loads((self.run_dir / "final_story.json").read_text(encoding="utf-8"))
        self.plan = StoryPlan.model_validate(self.final["plan"])
        self.max_len = int(self.final.get("brief", {}).get("max_free_text_length", 60))
        self.age = self.final.get("brief", {}).get("child_age_range", "5-7")
        self.play_dir = self.run_dir / "plays" / play_id
        self.play_dir.mkdir(parents=True, exist_ok=True)
        self.log = JsonlLogger(self.play_dir / "play.jsonl", run_id=self.final.get("run_id"), play_id=play_id)
        # provider calls are logged in the run log, with the play id attached
        self.gw = Gateway(cfg, providers, JsonlLogger(self.run_dir / "log.jsonl", run_id=self.final.get("run_id"), play_id=play_id))


def _clean_reply(text: str) -> str:
    text = re.sub(r"[\[\]{}<>]", "", text or "").strip()
    words = text.split()
    return " ".join(words[:20])


def interpret(ctx: PlayContext, req: InterpretRequest) -> InterpretResponse:
    cfg = ctx.cfg
    node = ctx.plan.node_map().get(req.node_id)
    if node is None or node.type != "open_prompt" or node.open_prompt is None:
        return InterpretResponse(action="buttons", reason="unknown node")
    op = node.open_prompt
    text = req.text.replace("{", "").replace("}", "")[: ctx.max_len].strip()
    record = {"node_id": req.node_id, "raw_text": req.text, "attempt": req.attempt, "source": "player"}

    def done(resp: InterpretResponse, **extra) -> InterpretResponse:
        ctx.log.event("interpret", **record, result=resp.model_dump(), **extra)
        return resp

    if not text:
        return done(InterpretResponse(action="reask", reason="empty"))
    # moderation of the player's text; if moderation is unavailable, play it safe with buttons
    try:
        flagged = ctx.gw.moderate_texts([(f"{req.node_id}.player", text)], source="player")
    except ProviderError:
        return done(InterpretResponse(action="buttons", fallback_used=True, reason="moderation unavailable"))
    if flagged:
        return done(InterpretResponse(action="buttons", fallback_used=True, reason="unsafe input"), flagged_unsafe=True)

    context = " ".join(line.text for line in node.lines)
    try:
        res: InterpretResult = ctx.gw.structured(
            "interpret", "interpret.system", "interpret.user", InterpretResult,
            system_vars={"age": ctx.age, "replies_enabled": cfg.runtime.child_facing_replies},
            user_vars={"context": context, "question": op.question, "branches": [b.model_dump() for b in op.branches],
                       "fallback": op.fallback_branch_id, "text": text},
            timeout=max(1.0, cfg.runtime.timeout_seconds - 1.5),
            count_towards_cap=False,
        )
    except Exception as e:  # any exception -> buttons
        return done(InterpretResponse(action="buttons", fallback_used=True, reason=f"interpretation failed: {type(e).__name__}"))

    valid = {b.id for b in op.branches}
    base = {"confidence": res.confidence}
    if res.flagged_unsafe:
        return done(InterpretResponse(action="buttons", fallback_used=True, reason="unsafe input", **base), flagged_unsafe=True)
    if res.input_quality in ("garbled", "off_topic"):
        # no reply to garbled or unrelated text: the game re-asks with its pre-approved line
        return done(InterpretResponse(action="reask", reason=res.input_quality, **base))
    if res.branch_id not in valid:
        return done(InterpretResponse(action="buttons", fallback_used=True, reason="invalid branch", **base))
    if res.confidence < cfg.runtime.confidence_threshold:
        if cfg.runtime.on_low_confidence == "fallback":
            return done(InterpretResponse(action="branch", branch_id=op.fallback_branch_id, fallback_used=True, reason="low confidence", **base))
        return done(InterpretResponse(action="buttons", fallback_used=True, reason="low confidence", **base))

    reply = ""
    if cfg.runtime.child_facing_replies and res.child_facing_reply:
        reply = _clean_reply(res.child_facing_reply)
        try:
            if ctx.gw.moderate_texts([(f"{req.node_id}.reply", reply)], source="ai"):
                reply = ""
        except ProviderError:
            reply = ""
    return done(InterpretResponse(action="branch", branch_id=res.branch_id, reply=reply, **base))


def create_runtime_app(ctx: PlayContext) -> FastAPI:
    app = FastAPI(title="Tall-Tales runtime service")

    @app.get("/health")
    def health():
        return {"ok": True, "play_id": ctx.play_id}

    @app.post("/interpret")
    def interpret_route(req: InterpretRequest):
        if req.play_id != ctx.play_id:
            return JSONResponse(InterpretResponse(action="buttons", reason="unknown play").model_dump())
        try:
            return interpret(ctx, req).model_dump()
        except Exception as e:  # never let the game see an error page
            ctx.log.event("interpret_error", node_id=req.node_id, error=str(e))
            return InterpretResponse(action="buttons", fallback_used=True, reason="service error").model_dump()

    @app.post("/route")
    def route(payload: dict):
        if payload.get("play_id") != ctx.play_id:
            return {"ok": False}
        name = f"route_{payload.get('ending', 'unknown')}.json"
        (ctx.play_dir / name).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        ctx.log.event("route_received", ending=payload.get("ending"), entries=len(payload.get("route_log", [])))
        return {"ok": True}

    return app
