"""Append-only structured JSONL logs (one per run, one per play)."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

_LOCK = threading.Lock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class JsonlLogger:
    def __init__(self, path: Path, **base):
        self.path = Path(path)
        self.base = base
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, event: str, **data) -> dict:
        rec = {"ts": now_iso(), "event": event, **self.base, **data}
        line = json.dumps(rec, ensure_ascii=False, default=str)
        with _LOCK:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        return rec

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return out
