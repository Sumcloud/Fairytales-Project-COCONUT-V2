"""The creative flow, shared by the CLI and the web app.

brief -> plan (+ repair) -> images -> review (one feedback round) -> revision (+ graph checks,
cohesion check) -> approve / reject -> finalise -> build -> play -> evaluate -> export
"""
from __future__ import annotations

import base64
import json
import secrets
from pathlib import Path

from .assets.images import generate_reference_images, generate_story_images
from .brief.schema import Brief
from .brief.suggest import StyleInterpretations, SuggestionCards
from .config import AppConfig
from .gateway import CapReached, Gateway
from .logging import JsonlLogger, now_iso
from .planner.pipeline import PlanningFailed, attribution, diff_plans, feedback_items, plan_story, revise_plan
from .providers import ProviderError, get_providers
from .runs import Run

_PROVIDER_CACHE: dict = {}


def providers_for(cfg: AppConfig):
    key = cfg.provider
    if key not in _PROVIDER_CACHE:
        _PROVIDER_CACHE[key] = get_providers(key)
    return _PROVIDER_CACHE[key]


def gateway_for(cfg: AppConfig, run: Run, providers=None) -> Gateway:
    return Gateway(cfg, providers or providers_for(cfg), run.log, budget_store=run)


class FlowError(RuntimeError):
    pass


# ---------------------------------------------------------------------- planning


def run_planning(cfg: AppConfig, run: Run, providers=None) -> None:
    """Plan the story and generate its images. Updates run state as it goes (the pinboard polls it)."""
    gw = gateway_for(cfg, run, providers)
    brief = run.brief
    run.update_state(status="planning", error=None)
    try:
        plan = plan_story(gw, brief, progress=lambda step, **d: run.progress(step, **d))
        v = run.save_plan(plan, source="ai", note="initial plan")
        run.log.event("attribution", version=v, sources=attribution(plan, brief))
        run.progress("plan_ready", version=v)
        run.update_state(status="generating_images")
        if cfg.reference_images:
            generate_reference_images(run, gw, plan)
        generate_story_images(run, gw, plan, v, on_image=lambda nid, e: run.progress("image", node_id=nid, file=e["file"], status=e["status"]))
        run.update_state(status="review")
        run.progress("ready_for_review")
    except (PlanningFailed, CapReached, ProviderError) as e:
        run.log.event("run_failed", stage="planning", error=str(e))
        run.update_state(status="failed", error=str(e))
        run.progress("failed", error=str(e))


def submit_feedback(cfg: AppConfig, run: Run, feedback: dict, providers=None) -> None:
    st = run.state()
    if st["status"] != "review":
        raise FlowError(f"Feedback can only be given while the story is in review (now: {st['status']}).")
    if st.get("review_rounds", 0) >= cfg.caps.max_review_rounds:
        raise FlowError(f"Only {cfg.caps.max_review_rounds} feedback round(s) allowed (max_review_rounds).")
    rnd = st.get("review_rounds", 0) + 1
    items = feedback_items(feedback)
    run.write_json(f"feedback/round{rnd}.json", {"submitted": now_iso(), "raw": feedback, "items": items})
    run.log.event("feedback", round=rnd, source="parent", raw=feedback, items=items)
    run.update_state(status="revising", review_rounds=rnd, error=None)
    gw = gateway_for(cfg, run, providers)
    brief = run.brief
    old_v = st["current_version"]
    old = run.plan(old_v)
    try:
        new, changes, contradictions = revise_plan(gw, old, brief, feedback, progress=lambda s, **d: run.progress(s, **d))
        v = run.save_plan(new, source="ai+parent_feedback", note=f"revision after feedback round {rnd}")
        diff = diff_plans(old, new, changes)
        diff["contradictions_found"] = contradictions
        diff["feedback_items"] = items
        run.write_json(f"changes/v{v}.json", diff)
        run.log.event("revision_diff", round=rnd, from_version=old_v, to_version=v, diff=diff)
        changed = {d["node_id"] for d in diff["nodes"] if d["status"] in ("changed", "added")}
        run.log.event("attribution", version=v, sources=attribution(new, brief, changed))
        regen = {i["target"] for i in items if i["scope"] == "image" and i["regenerate"]}
        run.update_state(status="generating_images")
        generate_story_images(run, gw, new, v, regenerate=regen, on_image=lambda nid, e: run.progress("image", node_id=nid, file=e["file"], status=e["status"], cached=e.get("cached", False)))
        run.update_state(status="revised")
        run.progress("revision_ready", version=v)
    except (PlanningFailed, CapReached, ProviderError) as e:
        run.log.event("run_failed", stage="revision", error=str(e))
        run.update_state(status="failed", error=str(e))
        run.progress("failed", error=str(e))


def approve(cfg: AppConfig, run: Run, providers=None) -> dict:
    st = run.state()
    if st["status"] not in ("revised", "review"):
        raise FlowError(f"Only a story in review can be approved (now: {st['status']}).")
    if st["status"] == "review" and cfg.caps.max_review_rounds > 0 and st.get("review_rounds", 0) == 0:
        # approving without feedback is allowed: the parent may be happy with the first version
        run.log.event("note", message="Approved without feedback round")
    v = st["current_version"]
    plan = run.plan(v)
    gw = gateway_for(cfg, run, providers)
    assets = run.read_json(f"assets/v{v}.json", {})
    # remaining assets: retry images that fell back to a placeholder because of an API error
    retry = {nid for nid, a in assets.items() if a.get("status") == "placeholder"}
    if retry:
        try:
            assets = generate_story_images(run, gw, plan, v + 0, regenerate=retry)
        except Exception as e:  # never block approval on a retry
            run.log.event("warning", message=f"Retry of placeholder images failed: {e}")
    final = {
        "run_id": run.id,
        "approved": now_iso(),
        "version": v,
        "plan": plan.model_dump(mode="json"),
        "assets": assets,
        "brief": run.brief.model_dump(mode="json"),
    }
    run.write_json("final_story.json", final)
    run.log.event("artefact_version", artefact="final_story", version=v, source="ai+parent_feedback", content=final)
    run.update_state(status="approved")
    run.progress("approved", version=v)
    return final


def reject(cfg: AppConfig, run: Run) -> None:
    st = run.state()
    if st["status"] not in ("revised", "review"):
        raise FlowError(f"Only a story in review can be rejected (now: {st['status']}).")
    run.update_state(status="rejected")
    run.log.event("rejected", version=st["current_version"])
    run.progress("rejected")


def new_run_from_brief(cfg: AppConfig, run: Run) -> Run:
    new = Run.create(cfg, run.brief, parent_run=run.id)
    new.log.event("note", message=f"Started from the brief of {run.id}")
    return new


# ---------------------------------------------------------------------- brief builder helpers


class DraftStore:
    """Budget and artefact store for brief-builder calls made before a run exists."""

    def __init__(self, cfg: AppConfig, draft_id: str | None = None):
        self.id = draft_id or "draft-" + secrets.token_hex(4)
        self.dir = cfg.runs_path / "_drafts" / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.log = JsonlLogger(self.dir / "log.jsonl", draft_id=self.id)

    def read_json(self, rel, default=None):
        p = self.dir / rel
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

    def write_json(self, rel, data):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")


def suggest_cards(cfg: AppConfig, draft: DraftStore, phase: str, partial: dict, count: int = 3) -> list[dict]:
    gw = Gateway(cfg, providers_for(cfg), draft.log, budget_store=draft)
    res = gw.structured("brief", "planner.system", "brief.suggest", SuggestionCards, system_vars={"brief": _safe_brief_vars(partial), "max_images": 0},
                        user_vars={"phase": phase, "brief": {k: v for k, v in partial.items() if isinstance(v, (str, int, float))}, "count": count},
                        count_towards_cap=False)
    return [c.model_dump() for c in res.cards][:count]


def _safe_brief_vars(partial: dict) -> dict:
    base = Brief.model_construct(**{k: v for k, v in Brief.model_construct().__dict__.items()})
    d = {f: getattr(base, f, None) for f in Brief.model_fields}
    d.update({k: v for k, v in partial.items() if k in Brief.model_fields})
    d.setdefault("forbidden_themes", [])
    for k in ("child_age_range", "language"):
        d[k] = d.get(k) or {"child_age_range": "5-7", "language": "en"}[k]
    d["forbidden_themes"] = d.get("forbidden_themes") or []
    d["allow_sad_endings"] = bool(d.get("allow_sad_endings"))
    d["open_prompt_share"] = float(d.get("open_prompt_share") or 0.3)
    d["length"] = int(d.get("length") or 10)
    d["number_of_endings"] = int(d.get("number_of_endings") or 3)
    return d


def style_previews(cfg: AppConfig, draft: DraftStore, art_style: str, universe: str) -> list[dict]:
    """Interpret the parent's art-style words a few ways and render one small sample image each."""
    gw = Gateway(cfg, providers_for(cfg), draft.log, budget_store=draft)
    n = max(1, min(3, cfg.caps.max_style_previews))
    res = gw.structured("brief", "planner.system", "brief.style_interpret", StyleInterpretations,
                        system_vars={"brief": _safe_brief_vars({"art_style": art_style, "universe": universe}), "max_images": 0},
                        user_vars={"art_style": art_style, "universe": universe or "a fairytale world", "count": n},
                        count_towards_cap=False)
    out = []
    for i, opt in enumerate(res.options[:n]):
        item = {"label": opt.label, "interpretation": opt.interpretation, "image": None}
        try:
            prompt = gw.render("image.style_preview", interpretation=opt.interpretation, universe=universe or "a fairytale world")
            png = gw.image(prompt, quality="low", kind="preview", node_id=f"preview{i}")
            (draft.dir / f"preview{i}.png").write_bytes(png)
            item["image"] = "data:image/png;base64," + base64.b64encode(png).decode()
        except (ProviderError, CapReached) as e:
            item["error"] = str(e)
        out.append(item)
    return out
