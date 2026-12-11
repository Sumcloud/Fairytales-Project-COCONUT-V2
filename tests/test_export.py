import json

from TallTale import workflow as wf
from TallTale.export.pdf import export_play, safe_player_text
from TallTale.export.route import build_route, dedupe_answers
from TallTale.gateway import Gateway
from TallTale.logging import JsonlLogger
from TallTale.providers import get_providers
from TallTale.runs import Run


def test_dedupe_keeps_last_answer():
    log = [{"kind": "open_answer", "node_id": "a", "text": "1"}, {"kind": "node", "node_id": "b"}, {"kind": "open_answer", "node_id": "a", "text": "2"}]
    out = dedupe_answers(log)
    assert [e.get("text") for e in out if e["kind"] == "open_answer"] == ["2"]


def test_player_text_escaped_for_reportlab(cfg, tmp_path):
    g = Gateway(cfg, get_providers("mock"), JsonlLogger(tmp_path / "l.jsonl"))
    assert safe_player_text(g, "<b>hi</b> & bye", "x") == "&lt;b&gt;hi&lt;/b&gt; &amp; bye"
    assert "hidden" in safe_player_text(g, "unsafe", "x")


def test_export_pdfs(cfg, brief, plan):
    prov = get_providers("mock")
    run = Run.create(cfg, brief)
    wf.run_planning(cfg, run, prov)
    wf.approve(cfg, run, prov)
    play_dir = run.dir / "plays" / "p1"
    play_dir.mkdir(parents=True)
    log = [{"kind": "node", "node_id": "start", "t": 1}, {"kind": "node", "node_id": "berries", "t": 2}, {"kind": "node", "node_id": "moss_hungry", "t": 3},
           {"kind": "open_answer", "node_id": "moss_hungry", "text": "<i>share</i> & care", "branch_id": "share", "mode": "text", "confidence": 0.9},
           {"kind": "node", "node_id": "share_path", "t": 4}, {"kind": "node", "node_id": "river", "t": 5}, {"kind": "node", "node_id": "end_feast", "t": 6},
           {"kind": "ending", "node_id": "end_feast", "t": 7}]
    (play_dir / "route_end_feast.json").write_text(json.dumps({"play_id": "p1", "ending": "end_feast", "route_log": log}))
    route = build_route(plan, play_dir)
    assert route["visited"][-1] == "end_feast" and route["steps"][2]["answer"]["branch_id"] == "share"
    res = export_play(cfg, run, "p1", wf.gateway_for(cfg, run, prov))
    for k in ("storybook", "report"):
        data = open(res[k], "rb").read()
        assert data.startswith(b"%PDF") and len(data) > 2000
