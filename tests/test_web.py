import time

import yaml
from fastapi.testclient import TestClient

from TallTale.config import ROOT
from TallTale.review_app import create_app


def wait(c, rid, states, n=60):
    for _ in range(n):
        s = c.get(f"/api/runs/{rid}/state").json()
        if s["state"]["status"] in states:
            return s
        time.sleep(0.1)
    raise AssertionError(s["state"])


def test_full_flow_in_web_app(cfg, mock, monkeypatch, tmp_path):
    monkeypatch.setattr("TallTale.config.local_settings_path", lambda: tmp_path / "settings.local.yaml")
    c = TestClient(create_app(cfg, mock))
    assert c.get("/").status_code == 200 and c.get("/new").status_code == 200
    assert c.post("/api/brief/suggest", json={"phase": "world", "brief": {}}).json()["cards"]
    assert len(c.post("/api/brief/style-preview", json={"art_style": "watercolour", "universe": "forest"}).json()["options"]) == 3
    bad = c.post("/api/brief/create", json={"brief": {"lesson": "x"}})
    assert bad.status_code == 400 and bad.json()["errors"]
    b = yaml.safe_load(open(ROOT / "examples" / "brief.yaml"))
    rid = c.post("/api/brief/create", json={"brief": b}).json()["run_id"]
    s = wait(c, rid, {"review", "failed"})
    assert s["state"]["status"] == "review" and s["assets"] and s["layout"]["edges"]
    assert c.get(f"/runs/{rid}").status_code == 200
    r = c.post(f"/api/runs/{rid}/feedback", data={"general": "nice", "node__keep_path__text": "softer", "node__keep_path__chips": "too_scary", "image__start__regenerate": "1"})
    assert r.json()["ok"]
    s = wait(c, rid, {"revised", "failed"})
    assert s["state"]["status"] == "revised" and s["changes"]["changed_count"] >= 1
    # only one feedback round
    assert c.post(f"/api/runs/{rid}/feedback", data={"general": "again"}).status_code == 409
    assert c.post(f"/api/runs/{rid}/approve").json()["ok"]
    assert c.post(f"/api/runs/{rid}/build").json()["ok"]
    s = c.get(f"/api/runs/{rid}/state").json()
    assert s["built"]


def test_reject_and_new_from_brief(cfg, mock):
    c = TestClient(create_app(cfg, mock))
    b = yaml.safe_load(open(ROOT / "examples" / "brief.yaml"))
    rid = c.post("/api/brief/create", json={"brief": b}).json()["run_id"]
    wait(c, rid, {"review"})
    assert c.post(f"/api/runs/{rid}/reject").json()["ok"]
    assert c.get(f"/new?from_run={rid}").status_code == 200
    assert c.post(f"/api/runs/{rid}/approve").status_code == 409  # nothing downstream after reject
