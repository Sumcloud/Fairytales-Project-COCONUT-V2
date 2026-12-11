"""`TallTale play`: start the local service, create a play_id, write the session file, launch Ren'Py."""
from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

import uvicorn

from ..compiler.renpy_compiler import CompileError, renpy_launcher
from ..config import AppConfig
from ..runs import Run, new_id
from .service import PlayContext, create_runtime_app


class RuntimeServer:
    """uvicorn in a background thread, so the web app can start plays too."""

    def __init__(self, ctx: PlayContext, host: str, port: int):
        self.ctx = ctx
        self.config = uvicorn.Config(create_runtime_app(ctx), host=host, port=port, log_level="warning")
        self.server = uvicorn.Server(self.config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def start(self, wait: float = 5.0) -> None:
        self.thread.start()
        t0 = time.time()
        while not self.server.started and time.time() - t0 < wait:
            time.sleep(0.05)

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)


def prepare_play(cfg: AppConfig, run: Run) -> tuple[str, Path]:
    if not (run.dir / "final_story.json").exists():
        raise CompileError("This story is not approved yet.")
    project = run.dir / "renpy"
    if not (project / "game" / "script.rpy").exists():
        raise CompileError("This story has not been built yet. Run: TallTale build " + run.id)
    play_id = new_id("play-")
    play_dir = run.dir / "plays" / play_id
    play_dir.mkdir(parents=True, exist_ok=True)
    session = {
        "play_id": play_id,
        "port": cfg.runtime.port,
        "run_dir": str(run.dir),
        "play_dir": str(play_dir),
        "timeout": cfg.runtime.timeout_seconds,
    }
    (project / "game" / "tt_session.json").write_text(json.dumps(session, indent=2), encoding="utf-8")
    (play_dir / "session.json").write_text(json.dumps(session, indent=2), encoding="utf-8")
    run.log.event("play_started", play_id=play_id)
    return play_id, project


def play(cfg: AppConfig, run: Run, providers, wait: bool = True) -> dict:
    play_id, project = prepare_play(cfg, run)
    ctx = PlayContext(cfg, run.dir, play_id, providers)
    ctx.log.event("play_started", source="system")
    server = RuntimeServer(ctx, cfg.runtime.host, cfg.runtime.port)
    server.start()
    if not cfg.renpy.sdk_path:
        server.stop()
        raise CompileError("Set renpy.sdk_path in config.yaml or the settings overlay to launch the game.")
    proc = subprocess.Popen(renpy_launcher(cfg.renpy.sdk_path) + [str(project)])
    info = {"play_id": play_id, "pid": proc.pid, "project": str(project)}
    if wait:
        try:
            proc.wait()
        finally:
            server.stop()
            ctx.log.event("play_ended", source="system")
    else:
        def _reap():
            proc.wait()
            server.stop()
            ctx.log.event("play_ended", source="system")

        threading.Thread(target=_reap, daemon=True).start()
    return info
