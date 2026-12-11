"""Export run logs, play logs and parent ratings to CSV for the evaluation.

Usage: python scripts/export_csv.py [runs_dir] [out_dir]
Writes: runs.csv, provider_calls.csv, artefacts.csv, feedback.csv, attributions.csv,
        play_events.csv, interpret.csv, ratings.csv
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path


def read_jsonl(p: Path) -> list[dict]:
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def write(path: Path, rows: list[dict]):
    keys: list[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys or ["empty"])
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in r.items()})


def main(runs_dir="runs", out_dir="exports_csv"):
    runs_dir, out = Path(runs_dir), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    runs, calls, artefacts, feedback, attrib, play_events, interp, ratings = [], [], [], [], [], [], [], []
    for d in sorted(p for p in runs_dir.iterdir() if p.is_dir() and not p.name.startswith("_")):
        st = json.loads((d / "state.json").read_text(encoding="utf-8")) if (d / "state.json").exists() else {}
        budget = json.loads((d / "budget.json").read_text(encoding="utf-8")) if (d / "budget.json").exists() else {}
        runs.append({"run_id": d.name, "status": st.get("status"), "created": st.get("created"), "tier": st.get("tier"), "provider": st.get("provider"),
                     "plan_versions": st.get("current_version"), "review_rounds": st.get("review_rounds"), **{f"budget_{k}": v for k, v in budget.items()}})
        for e in read_jsonl(d / "log.jsonl"):
            ev = e.get("event")
            if ev == "provider_call":
                calls.append({k: e.get(k) for k in ("ts", "run_id", "play_id", "kind", "provider", "role", "model", "params", "usage", "est_cost_usd", "duration_s", "ok", "error")}
                             | {"prompt": e.get("user") or e.get("prompt"), "system_prompt": e.get("system")})
            elif ev == "artefact_version":
                artefacts.append({"ts": e["ts"], "run_id": e["run_id"], "artefact": e.get("artefact"), "version": e.get("version"), "source": e.get("source"), "note": e.get("note")})
            elif ev == "feedback":
                for it in e.get("items", []):
                    feedback.append({"ts": e["ts"], "run_id": e["run_id"], "round": e.get("round"), "source": "parent", **it})
            elif ev == "revision_diff":
                for n in e.get("diff", {}).get("nodes", []):
                    feedback.append({"ts": e["ts"], "run_id": e["run_id"], "round": e.get("round"), "source": "ai", "id": "change", "scope": "node", "target": n["node_id"],
                                     "text": " | ".join(n.get("reasons", [])), "chips": n.get("fields"), "regenerate": None, "addresses": n.get("feedback_ids")})
            elif ev == "attribution":
                for item, src in e.get("sources", {}).items():
                    attrib.append({"ts": e["ts"], "run_id": e["run_id"], "version": e.get("version"), "item": item, "source": src})
            elif ev == "evaluation":
                r = e.get("ratings", {})
                ratings.append({"ts": e["ts"], "run_id": e["run_id"], "play_id": e.get("play_id"), **r, "understood": e.get("understood"), "reflection": e.get("reflection")})
        for pd in sorted((d / "plays").glob("*")) if (d / "plays").exists() else []:
            for e in read_jsonl(pd / "play.jsonl"):
                if e.get("event") == "interpret":
                    res = e.get("result", {})
                    interp.append({"ts": e["ts"], "run_id": d.name, "play_id": pd.name, "node_id": e.get("node_id"), "raw_text": e.get("raw_text"), "source": "player",
                                   "action": res.get("action"), "branch_id": res.get("branch_id"), "confidence": res.get("confidence"),
                                   "fallback_used": res.get("fallback_used"), "reason": res.get("reason")})
            for f in sorted(pd.glob("route_*.json")):
                data = json.loads(f.read_text(encoding="utf-8"))
                for i, e in enumerate(data.get("route_log", [])):
                    play_events.append({"run_id": d.name, "play_id": pd.name, "file": f.name, "seq": i, "kind": e.get("kind"), "node_id": e.get("node_id"),
                                        "t": e.get("t"), "seconds_on_node": e.get("seconds_on_node"), "option": e.get("label"), "text": e.get("text"),
                                        "branch_id": e.get("branch_id"), "mode": e.get("mode"), "confidence": e.get("confidence"), "fallback_used": e.get("fallback_used"),
                                        "source": "player" if e.get("kind") in ("choice", "open_answer") else "system"})
    for name, rows in [("runs", runs), ("provider_calls", calls), ("artefacts", artefacts), ("feedback", feedback), ("attributions", attrib),
                       ("play_events", play_events), ("interpret", interp), ("ratings", ratings)]:
        write(out / f"{name}.csv", rows)
    print(f"Wrote CSV files to {out}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
