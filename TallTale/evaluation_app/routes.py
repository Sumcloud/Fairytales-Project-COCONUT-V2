"""Parent evaluation of one playthrough: the route on the pinboard, the child's answers, ratings."""
from __future__ import annotations

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from ..logging import now_iso
from ..planner.graph import graph_layout
from ..export.route import build_route

RATINGS = [
    ("lesson_landed", "Did the lesson land?"),
    ("child_enjoyed", "Did the child enjoy it?"),
    ("my_story", "Does this feel like my story?"),
    ("images_consistent", "Were the images consistent?"),
]


def register(app, C, get_run, T, P):
    def play_dir(run, play_id):
        d = run.dir / "plays" / play_id
        if not d.is_dir():
            raise HTTPException(404, "Play not found")
        return d

    def final_plan(run):
        from ..planner.schema import StoryPlan

        final = run.read_json("final_story.json")
        if not final:
            raise HTTPException(409, "Story not approved")
        return final, StoryPlan.model_validate(final["plan"])

    @app.get("/runs/{run_id}/plays/{play_id}", response_class=HTMLResponse)
    def evaluate_page(request: Request, run_id: str, play_id: str, playthrough: str | None = None):
        run = get_run(run_id)
        d = play_dir(run, play_id)
        final, plan = final_plan(run)
        route = build_route(plan, d, playthrough)
        ev = run.read_json(f"plays/{play_id}/evaluation.json")
        return T(request, "evaluate.html", run_id=run_id, play_id=play_id, plan=plan, route=route,
                 ratings=RATINGS, evaluation=ev, assets=final.get("assets", {}))

    @app.get("/api/runs/{run_id}/plays/{play_id}/route")
    def api_route(run_id: str, play_id: str, playthrough: str | None = None):
        run = get_run(run_id)
        d = play_dir(run, play_id)
        final, plan = final_plan(run)
        route = build_route(plan, d, playthrough)
        if not route:
            return {"route": None}
        return {
            "plan": plan.model_dump(mode="json"),
            "layout": graph_layout(plan),
            "visited": route["visited"],
            "edges": route["edges"],
            "ending_id": route["ending_id"],
            "assets": {k: {**a, "url": f"/runs/{run_id}/file/{a['file']}"} for k, a in final.get("assets", {}).items()},
        }

    @app.post("/api/runs/{run_id}/plays/{play_id}/evaluation")
    async def api_save_eval(run_id: str, play_id: str, request: Request):
        run = get_run(run_id)
        play_dir(run, play_id)
        form = await request.form()
        ratings = {}
        for key, _label in RATINGS:
            v = form.get(key)
            if v and v.isdigit() and 1 <= int(v) <= 5:
                ratings[key] = int(v)
        understood = {k.split("__", 1)[1]: form.get(k) for k in form.keys() if k.startswith("understood__")}
        ev = {
            "run_id": run_id,
            "play_id": play_id,
            "playthrough": form.get("playthrough"),
            "saved": now_iso(),
            "ratings": ratings,
            "understood": understood,
            "reflection": form.get("reflection", ""),
            "source": "parent",
        }
        run.write_json(f"plays/{play_id}/evaluation.json", ev)
        run.log.event("evaluation", **ev)
        return {"ok": True}

    @app.post("/api/runs/{run_id}/plays/{play_id}/export")
    def api_export(run_id: str, play_id: str, playthrough: str | None = None):
        from ..export.pdf import export_play
        from ..workflow import gateway_for

        run = get_run(run_id)
        play_dir(run, play_id)
        try:
            res = export_play(C(), run, play_id, gateway_for(C(), run, P()), playthrough)
        except ValueError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
        return {"ok": True, "storybook": f"/runs/{run_id}/file/{res['storybook_rel']}", "report": f"/runs/{run_id}/file/{res['report_rel']}"}
