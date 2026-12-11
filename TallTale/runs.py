"""Run storage: every artefact version of a story lives under runs/<run_id>/."""
from __future__ import annotations

import json
import secrets
import threading
from datetime import datetime
from pathlib import Path

from .brief.schema import Brief, dump_brief, load_brief
from .config import AppConfig
from .logging import JsonlLogger, now_iso
from .planner.schema import StoryPlan

_STATE_LOCK = threading.RLock()


def new_id(prefix: str) -> str:
    return f"{prefix}{datetime.now().strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"


class Run:
    def __init__(self, cfg: AppConfig, run_id: str):
        self.cfg = cfg
        self.id = run_id
        self.dir = cfg.runs_path / run_id
        self.log = JsonlLogger(self.dir / "log.jsonl", run_id=run_id)

    # ------------------------------------------------------------------ creation
    @classmethod
    def create(cls, cfg: AppConfig, brief: Brief, parent_run: str | None = None) -> "Run":
        run = cls(cfg, new_id("run-"))
        (run.dir / "plans").mkdir(parents=True, exist_ok=True)
        (run.dir / "images").mkdir(exist_ok=True)
        dump_brief(brief, run.dir / "brief.yaml")
        run.write_state(
            {
                "run_id": run.id,
                "created": now_iso(),
                "status": "created",
                "current_version": 0,
                "review_rounds": 0,
                "progress": [],
                "error": None,
                "parent_run": parent_run,
                "tier": cfg.active_tier,
                "provider": cfg.provider,
            }
        )
        run.log.event("artefact_version", artefact="brief", version=1, source="parent", content=brief.model_dump(mode="json"))
        return run

    @classmethod
    def open(cls, cfg: AppConfig, run_id: str) -> "Run":
        run = cls(cfg, run_id)
        if not (run.dir / "state.json").exists():
            raise FileNotFoundError(f"Run '{run_id}' not found in {cfg.runs_path}")
        return run

    @staticmethod
    def list(cfg: AppConfig) -> list[dict]:
        out = []
        if not cfg.runs_path.exists():
            return out
        for d in sorted(cfg.runs_path.iterdir(), reverse=True):
            st = d / "state.json"
            if st.exists():
                s = json.loads(st.read_text(encoding="utf-8"))
                title = None
                v = s.get("current_version") or 0
                if v:
                    try:
                        title = json.loads((d / "plans" / f"v{v}.json").read_text(encoding="utf-8")).get("title")
                    except Exception:
                        pass
                s["title"] = title
                out.append(s)
        return out

    # ------------------------------------------------------------------ state
    def state(self) -> dict:
        with _STATE_LOCK:
            return json.loads((self.dir / "state.json").read_text(encoding="utf-8"))

    def write_state(self, st: dict) -> None:
        with _STATE_LOCK:
            tmp = self.dir / "state.json.tmp"
            tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.dir / "state.json")

    def update_state(self, **changes) -> dict:
        with _STATE_LOCK:
            st = self.state()
            st.update(changes)
            self.write_state(st)
            return st

    def progress(self, step: str, **data) -> None:
        with _STATE_LOCK:
            st = self.state()
            st.setdefault("progress", []).append({"ts": now_iso(), "step": step, **data})
            self.write_state(st)

    # ------------------------------------------------------------------ artefacts
    @property
    def brief(self) -> Brief:
        return load_brief(self.dir / "brief.yaml")

    def save_plan(self, plan: StoryPlan, source: str, note: str = "") -> int:
        with _STATE_LOCK:
            v = self.state()["current_version"] + 1
            (self.dir / "plans" / f"v{v}.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
            self.update_state(current_version=v)
        self.log.event("artefact_version", artefact="plan", version=v, source=source, note=note, content=plan.model_dump(mode="json"))
        return v

    def plan(self, version: int | None = None) -> StoryPlan | None:
        v = version or self.state()["current_version"]
        p = self.dir / "plans" / f"v{v}.json"
        if not v or not p.exists():
            return None
        return StoryPlan.model_validate_json(p.read_text(encoding="utf-8"))

    def write_json(self, rel: str, data) -> Path:
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        return p

    def read_json(self, rel: str, default=None):
        p = self.dir / rel
        if not p.exists():
            return default
        return json.loads(p.read_text(encoding="utf-8"))
