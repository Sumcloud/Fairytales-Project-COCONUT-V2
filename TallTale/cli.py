"""Command line interface. Every command is also available in the web app (TallTale serve)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import workflow as wf
from .brief.schema import BriefError, load_brief
from .compiler import CompileError, compile_story, run_lint
from .config import load_config
from .runs import Run


def _cfg(args):
    over = {}
    if getattr(args, "provider", None):
        over["provider"] = args.provider
    if getattr(args, "tier", None):
        over["active_tier"] = args.tier
    return load_config(args.config, over or None)


def cmd_plan(args):
    cfg = _cfg(args)
    try:
        brief = load_brief(args.brief)
    except BriefError as e:
        print(e, file=sys.stderr)
        return 2
    run = Run.create(cfg, brief)
    print(f"Planning story {run.id} with provider '{cfg.provider}', tier '{cfg.active_tier}'...")
    wf.run_planning(cfg, run)
    st = run.state()
    if st["status"] == "failed":
        print("Stopped: " + st["error"], file=sys.stderr)
        return 1
    print(f"Ready for review. Run `TallTale serve` and open http://{cfg.web.host}:{cfg.web.port}/runs/{run.id}")
    return 0


def cmd_serve(args):
    import uvicorn

    from .review_app import create_app

    cfg = _cfg(args)
    print(f"Tall-Tales is running on http://{cfg.web.host}:{cfg.web.port}  (provider: {cfg.provider}, tier: {cfg.active_tier})")
    uvicorn.run(create_app(cfg), host=cfg.web.host, port=args.port or cfg.web.port, log_level="warning")
    return 0


def cmd_build(args):
    cfg = _cfg(args)
    run = Run.open(cfg, args.run_id)
    final = run.read_json("final_story.json")
    if not final:
        print("This story is not approved yet. Approve it in the web app first.", file=sys.stderr)
        return 2
    try:
        res = compile_story(final, run.dir, cfg.renpy.sdk_path, cfg.runtime.max_reasks)
    except CompileError as e:
        print(e, file=sys.stderr)
        return 1
    for w in res["warnings"]:
        print("Warning:", w)
    res["lint"] = run_lint(res["project_dir"], cfg.renpy.sdk_path)
    run.write_json("build.json", res)
    run.log.event("build", project_dir=res["project_dir"], lint_ok=res["lint"].get("ok"))
    print("Ren'Py project:", res["project_dir"])
    print("Lint:", "passed" if res["lint"]["ok"] else res["lint"]["output"][-2000:])
    return 0 if res["lint"]["ok"] in (True, None) else 1


def cmd_play(args):
    from .runtime_service.play import play

    cfg = _cfg(args)
    run = Run.open(cfg, args.run_id)
    try:
        info = play(cfg, run, wf.providers_for(cfg), wait=True)
    except CompileError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"Play {info['play_id']} finished. Evaluate it at http://{cfg.web.host}:{cfg.web.port}/runs/{run.id}/plays/{info['play_id']}")
    return 0


def cmd_export(args):
    from .export.pdf import export_play

    cfg = _cfg(args)
    run = Run.open(cfg, args.run_id)
    try:
        res = export_play(cfg, run, args.play_id, wf.gateway_for(cfg, run))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print("Storybook:", res["storybook"])
    print("Parent report:", res["report"])
    return 0


def cmd_demo(args):
    from .demo import run_demo

    cfg = load_config(args.config, {"provider": "mock"})
    out = run_demo(cfg)
    print(json.dumps(out, indent=2))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="TallTale", description="Tall-Tales: co-create a fairytale visual novel with an LLM.")
    p.add_argument("--config", default=None, help="path to config.yaml")
    p.add_argument("--provider", choices=["openai", "mock"], help="override the provider")
    p.add_argument("--tier", choices=["economy", "medium", "premium", "custom"], help="override the model tier")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("plan", help="plan a story from a brief.yaml and generate its images")
    s.add_argument("brief")
    s.set_defaults(fn=cmd_plan)
    s = sub.add_parser("serve", help="start the web app (story table, review, evaluation)")
    s.add_argument("--port", type=int, default=None)
    s.set_defaults(fn=cmd_serve)
    s = sub.add_parser("build", help="compile an approved story to a Ren'Py project and lint it")
    s.add_argument("run_id")
    s.set_defaults(fn=cmd_build)
    s = sub.add_parser("play", help="start the local service, create a play id and launch Ren'Py")
    s.add_argument("run_id")
    s.set_defaults(fn=cmd_play)
    s = sub.add_parser("export", help="export the storybook and parent report PDFs for a play")
    s.add_argument("run_id")
    s.add_argument("play_id")
    s.set_defaults(fn=cmd_export)
    s = sub.add_parser("demo", help="run the whole pipeline offline with the MockProvider")
    s.set_defaults(fn=cmd_demo)
    args = p.parse_args(argv)
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
