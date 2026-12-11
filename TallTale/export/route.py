"""Reconstruct the route a player took from the game's route log and the service's interpret log."""
from __future__ import annotations

import json
from pathlib import Path

from ..logging import JsonlLogger
from ..planner.schema import StoryPlan


def playthroughs(play_dir: Path) -> list[dict]:
    """One entry per ending reached in this play session (newest last). The service copy (route_*.json)
    and the game's local backup (route_backup_*.json) are both read; duplicates are merged."""
    found: dict[str, dict] = {}
    for f in sorted(play_dir.glob("route_*.json"), key=lambda p: p.stat().st_mtime):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        log = data.get("route_log") or []
        key = f"{data.get('ending')}-{log[0]['t'] if log else f.name}"
        data["_file"] = f.name
        data["_key"] = key
        found[key] = data
    return list(found.values())


def dedupe_answers(log: list[dict]) -> list[dict]:
    last: dict[str, int] = {}
    for i, e in enumerate(log):
        if e.get("kind") == "open_answer":
            last[e["node_id"]] = i
    return [e for i, e in enumerate(log) if e.get("kind") != "open_answer" or last.get(e["node_id"]) == i]


def build_route(plan: StoryPlan, play_dir: Path, which: str | None = None) -> dict | None:
    pts = playthroughs(play_dir)
    if not pts:
        return None
    pt = next((p for p in pts if p["_key"] == which), pts[-1])
    log = dedupe_answers(pt.get("route_log") or [])
    nm = plan.node_map()
    interp = [e for e in JsonlLogger(play_dir / "play.jsonl").read() if e.get("event") == "interpret"]

    steps: list[dict] = []
    for e in log:
        kind = e.get("kind")
        nid = e.get("node_id")
        if kind == "node" and nid in nm:
            steps.append({"node_id": nid, "node": nm[nid], "seconds": e.get("seconds_on_node"), "choice": None, "answer": None, "reasks": []})
        elif kind == "choice" and steps:
            steps[-1]["choice"] = {"option_id": e.get("option_id"), "label": e.get("label")}
        elif kind == "reask" and steps:
            steps[-1]["reasks"].append(e.get("text"))
        elif kind == "open_answer" and steps:
            node = nm.get(nid)
            branch = None
            if node and node.open_prompt:
                branch = next((b for b in node.open_prompt.branches if b.id == e.get("branch_id")), None)
            match = next((i for i in reversed(interp) if i.get("node_id") == nid and e.get("text") and i.get("raw_text", "").strip() == e.get("text")), None)
            steps[-1]["answer"] = {
                "text": e.get("text"),
                "mode": e.get("mode"),
                "branch_id": e.get("branch_id"),
                "branch_label": branch.button_label if branch else e.get("branch_id"),
                "branch_description": branch.description if branch else "",
                "confidence": e.get("confidence", (match or {}).get("result", {}).get("confidence")),
                "fallback_used": e.get("fallback_used", False),
                "reply": (match or {}).get("result", {}).get("reply", ""),
            }
    visited = [s["node_id"] for s in steps]
    edges = list(zip(visited, visited[1:]))
    ending_id = pt.get("ending")
    ending = nm[ending_id].ending if ending_id in nm else None
    return {
        "playthrough": pt["_key"],
        "playthroughs": [{"key": p["_key"], "ending": p.get("ending")} for p in pts],
        "steps": steps,
        "visited": visited,
        "edges": edges,
        "ending_id": ending_id,
        "ending": ending,
        "total_seconds": round(sum(s["seconds"] or 0 for s in steps), 1),
    }
