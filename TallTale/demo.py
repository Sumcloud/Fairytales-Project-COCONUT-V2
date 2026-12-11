"""`TallTale demo`: the whole pipeline offline with the MockProvider, including a simulated play."""
from __future__ import annotations

import time
from pathlib import Path

from . import workflow as wf
from .brief.schema import load_brief
from .compiler import compile_story, run_lint
from .config import ROOT, AppConfig
from .export.pdf import export_play
from .providers import get_providers
from .runs import Run
from .runtime_service.play import prepare_play
from .runtime_service.schema import InterpretRequest
from .runtime_service.service import PlayContext, interpret


def run_demo(cfg: AppConfig, brief_path: Path | None = None) -> dict:
    providers = get_providers("mock", bad_plans=1, contradictions=1)  # exercise the repair loops too
    brief = load_brief(brief_path or ROOT / "examples" / "brief.yaml")
    run = Run.create(cfg, brief)
    wf.run_planning(cfg, run, providers)
    if run.state()["status"] != "review":
        return {"run_id": run.id, "error": run.state().get("error")}
    wf.submit_feedback(cfg, run, {
        "nodes": {"keep_path": {"text": "Make this a little less sad.", "chips": ["too_scary"]}},
        "images": {"start": {"text": "", "chips": ["change_image"], "regenerate": True}},
        "general": "Lovely story. Keep the sentences short.",
    }, providers)
    wf.approve(cfg, run, providers)
    final = run.read_json("final_story.json")
    build = compile_story(final, run.dir, cfg.renpy.sdk_path, cfg.runtime.max_reasks)
    build["lint"] = run_lint(build["project_dir"], cfg.renpy.sdk_path)
    run.write_json("build.json", build)

    # simulated play: the same service logic the game calls, then the route the game would write
    play_id, _ = prepare_play(cfg, run)
    ctx = PlayContext(cfg, run.dir, play_id, providers)
    t = time.time()
    log = [{"kind": "node", "node_id": "start", "t": t, "seconds_on_node": 9.5},
           {"kind": "node", "node_id": "berries", "t": t + 10, "seconds_on_node": 8.0},
           {"kind": "node", "node_id": "moss_hungry", "t": t + 18, "seconds_on_node": 21.0}]
    r1 = interpret(ctx, InterpretRequest(play_id=play_id, node_id="moss_hungry", text="xqzt"))
    log.append({"kind": "reask", "node_id": "moss_hungry", "t": t + 25, "text": "xqzt"})
    r2 = interpret(ctx, InterpretRequest(play_id=play_id, node_id="moss_hungry", text="share the berrys with moss", attempt=2))
    log.append({"kind": "open_answer", "node_id": "moss_hungry", "t": t + 35, "text": "share the berrys with moss", "branch_id": r2.branch_id, "mode": "text", "confidence": r2.confidence, "fallback_used": r2.fallback_used})
    for i, nid in enumerate(["share_path", "river", "end_feast"]):
        log.append({"kind": "node", "node_id": nid, "t": t + 40 + i * 10, "seconds_on_node": 9.0})
    log.append({"kind": "ending", "node_id": "end_feast", "t": t + 75, "tag": "lesson_achieved"})
    run.write_json(f"plays/{play_id}/route_end_feast.json", {"play_id": play_id, "run_id": run.id, "ending": "end_feast", "route_log": log})
    run.write_json(f"plays/{play_id}/evaluation.json", {"run_id": run.id, "play_id": play_id, "ratings": {"lesson_landed": 4, "child_enjoyed": 5, "my_story": 4, "images_consistent": 3},
                                                         "understood": {"moss_hungry": "yes"}, "reflection": "Demo evaluation.", "source": "parent"})
    run.log.event("evaluation", play_id=play_id, ratings={"lesson_landed": 4, "child_enjoyed": 5, "my_story": 4, "images_consistent": 3}, source="parent", demo=True)
    exp = export_play(cfg, run, play_id, wf.gateway_for(cfg, run, providers))
    return {
        "run_id": run.id,
        "run_dir": str(run.dir),
        "status": run.state()["status"],
        "plan_versions": run.state()["current_version"],
        "budget": run.read_json("budget.json"),
        "renpy_project": build["project_dir"],
        "build_warnings": build["warnings"],
        "lint": build["lint"].get("ok"),
        "play_id": play_id,
        "interpret_garbled": r1.action,
        "interpret_answer": {"action": r2.action, "branch": r2.branch_id},
        "storybook": exp["storybook"],
        "parent_report": exp["report"],
    }
