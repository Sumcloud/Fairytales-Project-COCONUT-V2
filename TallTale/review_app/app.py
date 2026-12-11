"""Local web app (FastAPI + Jinja2 + plain JavaScript): story table, pinboard review, settings,
build and play, evaluation. Every CLI action is also available here."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import workflow as wf
from ..brief.schema import BriefError, parse_brief
from ..compiler import CompileError, compile_story, run_lint
from ..config import AppConfig, load_config, save_local_settings
from ..planner.graph import graph_layout
from ..planner.schema import story_order
from ..runs import Run

HERE = Path(__file__).parent
STRINGS = json.loads((HERE / "ui_strings.json").read_text(encoding="utf-8"))


def create_app(cfg: AppConfig | None = None, providers=None) -> FastAPI:
    state = {"cfg": cfg or load_config(), "providers": providers}
    app = FastAPI(title="Tall-Tales")
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    app.mount("/fonts", StaticFiles(directory=HERE.parent / "assets" / "fonts"), name="fonts")
    templates = Jinja2Templates(directory=str(HERE / "templates"))

    def C() -> AppConfig:
        return state["cfg"]

    def P():
        return state["providers"] or wf.providers_for(C())

    def T(request: Request, name: str, **ctx):
        cfg = C()
        return templates.TemplateResponse(request, name, {"cfg": cfg, "t": STRINGS.get(cfg.language, STRINGS["en"]), **ctx})

    def get_run(run_id: str) -> Run:
        try:
            return Run.open(C(), run_id)
        except FileNotFoundError:
            raise HTTPException(404, "Story not found")

    def bg(fn, *args):
        threading.Thread(target=fn, args=args, daemon=True).start()

    # ------------------------------------------------------------------ pages
    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        return T(request, "home.html", runs=[r for r in Run.list(C()) if not r["run_id"].startswith("_")])

    @app.get("/new", response_class=HTMLResponse)
    def new_story(request: Request, from_run: str | None = None):
        prefill = None
        if from_run:
            prefill = get_run(from_run).brief.model_dump(mode="json")
        else:
            example = Path(__file__).resolve().parents[2] / "templates" / "brief.yaml"
            prefill = None
            _ = example
        return T(request, "new.html", prefill=prefill)

    @app.get("/runs/{run_id}", response_class=HTMLResponse)
    def run_page(request: Request, run_id: str):
        run = get_run(run_id)
        return T(request, "run.html", run_id=run.id, brief=run.brief.model_dump(mode="json"))

    @app.get("/runs/{run_id}/file/{path:path}")
    def run_file(run_id: str, path: str):
        run = get_run(run_id)
        p = (run.dir / path).resolve()
        if run.dir.resolve() not in p.parents or not p.is_file():
            raise HTTPException(404)
        return FileResponse(p)

    # ------------------------------------------------------------------ brief builder API
    @app.post("/api/brief/suggest")
    async def api_suggest(request: Request):
        body = await request.json()
        draft = wf.DraftStore(C(), body.get("draft_id"))
        try:
            cards = wf.suggest_cards(C(), draft, body.get("phase", "lesson"), body.get("brief") or {})
        except Exception as e:
            return JSONResponse({"draft_id": draft.id, "cards": [], "error": str(e)}, status_code=200)
        return {"draft_id": draft.id, "cards": cards}

    @app.post("/api/brief/style-preview")
    async def api_style_preview(request: Request):
        body = await request.json()
        draft = wf.DraftStore(C(), body.get("draft_id"))
        try:
            opts = wf.style_previews(C(), draft, body.get("art_style", ""), body.get("universe", ""))
        except Exception as e:
            return {"draft_id": draft.id, "options": [], "error": str(e)}
        return {"draft_id": draft.id, "options": opts}

    @app.post("/api/brief/validate")
    async def api_validate(request: Request):
        body = await request.json()
        try:
            b = parse_brief(body.get("brief") or {})
        except BriefError as e:
            return {"ok": False, "errors": str(e).splitlines()[1:]}
        return {"ok": True, "yaml": yaml.safe_dump(b.model_dump(mode="json"), sort_keys=False, allow_unicode=True)}

    @app.post("/api/brief/create")
    async def api_create(request: Request):
        body = await request.json()
        try:
            b = parse_brief(body.get("brief") or {})
        except BriefError as e:
            return JSONResponse({"ok": False, "errors": str(e).splitlines()[1:]}, status_code=400)
        run = Run.create(C(), b, parent_run=body.get("from_run"))
        if body.get("draft_id"):
            run.log.event("note", message=f"Brief built in the story table (draft {body['draft_id']})")
        bg(wf.run_planning, C(), run, P())
        return {"ok": True, "run_id": run.id, "url": f"/runs/{run.id}"}

    @app.post("/briefs/upload")
    async def upload_brief(request: Request):
        form = await request.form()
        f = form.get("brief_file")
        if f is None:
            raise HTTPException(400, "No file")
        try:
            data = yaml.safe_load(await f.read())
            b = parse_brief(data if isinstance(data, dict) else {})
        except (BriefError, yaml.YAMLError) as e:
            return HTMLResponse(f"<pre>{str(e)}</pre><p><a href='/new'>Back</a></p>", status_code=400)
        run = Run.create(C(), b)
        bg(wf.run_planning, C(), run, P())
        return RedirectResponse(f"/runs/{run.id}", status_code=303)

    # ------------------------------------------------------------------ run API
    @app.get("/api/runs/{run_id}/state")
    def api_state(run_id: str):
        run = get_run(run_id)
        st = run.state()
        v = st.get("current_version") or 0
        plan = run.plan(v) if v else None
        out = {"state": st, "plan": None}
        if plan:
            out["plan"] = plan.model_dump(mode="json")
            out["order"] = [n.id for n in story_order(plan)]
            out["layout"] = graph_layout(plan)
            assets = run.read_json(f"assets/v{v}.json", None)
            if assets is None:  # images still being generated: show what is ready from progress
                assets = {}
                for p in st.get("progress", []):
                    if p.get("step") == "image" and p.get("node_id"):
                        assets[p["node_id"]] = {"file": p["file"], "status": p.get("status")}
            out["assets"] = {k: {**a, "url": f"/runs/{run_id}/file/{a['file']}"} for k, a in assets.items()}
            out["changes"] = run.read_json(f"changes/v{v}.json")
            if v > 1:
                prev = run.plan(v - 1)
                out["previous_plan"] = prev.model_dump(mode="json") if prev else None
        out["budget"] = run.read_json("budget.json", {})
        out["plays"] = sorted([p.name for p in (run.dir / "plays").iterdir()] if (run.dir / "plays").exists() else [])
        out["built"] = (run.dir / "renpy" / "game" / "script.rpy").exists()
        out["build"] = run.read_json("build.json")
        out["review_rounds_left"] = C().caps.max_review_rounds - st.get("review_rounds", 0)
        return out

    @app.post("/api/runs/{run_id}/feedback")
    async def api_feedback(run_id: str, request: Request):
        run = get_run(run_id)
        form = await request.form()
        fb = {"nodes": {}, "images": {}, "general": form.get("general", "")}
        for key in form.keys():
            parts = key.split("__")
            if len(parts) != 3:
                continue
            scope, nid, field = parts
            if scope not in ("node", "image"):
                continue
            bucket = fb["nodes" if scope == "node" else "images"].setdefault(nid, {"text": "", "chips": [], "regenerate": False})
            if field == "text":
                bucket["text"] = form.get(key, "")
            elif field == "chips":
                bucket["chips"] = [c for c in form.getlist(key) if c]
            elif field == "regenerate":
                bucket["regenerate"] = True
        st = run.state()
        if st["status"] != "review" or st.get("review_rounds", 0) >= C().caps.max_review_rounds:
            return JSONResponse({"ok": False, "error": "This story is not waiting for feedback."}, status_code=409)
        bg(_safe(wf.submit_feedback, run), C(), run, fb, P())
        return {"ok": True}

    def _safe(fn, run):
        def inner(*a):
            try:
                fn(*a)
            except Exception as e:  # surface in the UI instead of a silent thread death
                run.update_state(status="failed", error=str(e))
        return inner

    @app.post("/api/runs/{run_id}/approve")
    def api_approve(run_id: str):
        run = get_run(run_id)
        try:
            wf.approve(C(), run, P())
        except wf.FlowError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=409)
        return {"ok": True}

    @app.post("/api/runs/{run_id}/reject")
    def api_reject(run_id: str):
        run = get_run(run_id)
        try:
            wf.reject(C(), run)
        except wf.FlowError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=409)
        return {"ok": True}

    @app.post("/api/runs/{run_id}/new-from-brief")
    def api_new_from_brief(run_id: str):
        return {"ok": True, "url": f"/new?from_run={run_id}"}

    @app.post("/api/runs/{run_id}/build")
    def api_build(run_id: str):
        run = get_run(run_id)
        final = run.read_json("final_story.json")
        if not final:
            return JSONResponse({"ok": False, "error": "Approve the story first."}, status_code=409)
        try:
            res = compile_story(final, run.dir, C().renpy.sdk_path, C().runtime.max_reasks)
        except CompileError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
        res["lint"] = run_lint(res["project_dir"], C().renpy.sdk_path)
        run.write_json("build.json", res)
        run.log.event("build", **{k: v for k, v in res.items() if k != "lint"}, lint_ok=res["lint"].get("ok"))
        return {"ok": True, **res}

    @app.post("/api/runs/{run_id}/play")
    def api_play(run_id: str):
        from ..runtime_service.play import play

        run = get_run(run_id)
        try:
            info = play(C(), run, P(), wait=False)
        except (CompileError, OSError) as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
        return {"ok": True, **info}

    # ------------------------------------------------------------------ settings
    @app.get("/api/settings")
    def api_settings():
        cfg = C()
        return {
            "active_tier": cfg.active_tier,
            "tiers": {k: v.model_dump() for k, v in cfg.tiers.items()},
            "image_quality": cfg.models.image_quality,
            "caps": cfg.caps.model_dump(),
            "child_facing_replies": cfg.runtime.child_facing_replies,
            "confidence_threshold": cfg.runtime.confidence_threshold,
            "sdk_path": cfg.renpy.sdk_path,
            "provider": cfg.provider,
            "cost_estimates": cfg.cost_estimates,
        }

    @app.post("/api/settings")
    async def api_save_settings(request: Request):
        body = await request.json()
        changes: dict = {}
        if body.get("active_tier") in C().tiers:
            changes["active_tier"] = body["active_tier"]
        if body.get("custom"):
            changes.setdefault("tiers", {})["custom"] = {k: str(v) for k, v in body["custom"].items() if k in ("planner", "cohesion", "brief", "interpret", "image", "image_quality")}
        if body.get("image_quality") in ("low", "medium", "high") and body.get("active_tier") == "custom":
            changes.setdefault("tiers", {}).setdefault("custom", {})["image_quality"] = body["image_quality"]
        caps = body.get("caps") or {}
        cap_changes = {}
        for k in ("max_images_per_story", "max_text_calls_per_story", "max_image_calls_per_story"):
            if k in caps and str(caps[k]).strip():
                cap_changes[k] = int(caps[k])
        if "max_cost_per_story_usd" in caps:
            v = str(caps["max_cost_per_story_usd"]).strip()
            cap_changes["max_cost_per_story_usd"] = float(v) if v else None
        if cap_changes:
            changes["caps"] = cap_changes
        rt = {}
        if "child_facing_replies" in body:
            rt["child_facing_replies"] = bool(body["child_facing_replies"])
        if "confidence_threshold" in body and str(body["confidence_threshold"]).strip():
            rt["confidence_threshold"] = max(0.0, min(1.0, float(body["confidence_threshold"])))
        if rt:
            changes["runtime"] = rt
        if "sdk_path" in body:
            changes["renpy"] = {"sdk_path": (body["sdk_path"] or "").strip() or None}
        if body.get("provider") in ("openai", "mock"):
            changes["provider"] = body["provider"]
        save_local_settings(changes)
        state["cfg"] = load_config()
        return {"ok": True}

    # ------------------------------------------------------------------ evaluation
    from ..evaluation_app.routes import register as register_eval

    register_eval(app, C, get_run, T, P)
    return app
