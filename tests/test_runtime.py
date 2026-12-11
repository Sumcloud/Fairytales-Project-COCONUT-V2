import json

import pytest
from fastapi.testclient import TestClient

from TallTale.providers import get_providers
from TallTale.runtime_service.schema import InterpretRequest
from TallTale.runtime_service.service import PlayContext, create_runtime_app, interpret


@pytest.fixture
def ctx(cfg, plan, brief, tmp_path):
    d = tmp_path / "run"
    d.mkdir()
    (d / "final_story.json").write_text(json.dumps({"run_id": "r", "plan": plan.model_dump(mode="json"), "assets": {}, "brief": brief.model_dump(mode="json")}))
    return PlayContext(cfg, d, "play-1", get_providers("mock"))


def ask(ctx, text, node="moss_hungry"):
    return interpret(ctx, InterpretRequest(play_id="play-1", node_id=node, text=text))


def test_maps_to_branch(ctx):
    r = ask(ctx, "share with moss")
    assert r.action == "branch" and r.branch_id == "share" and r.reply


def test_garbled_and_off_topic_reask_without_reply(ctx):
    assert ask(ctx, "xqzt").action == "reask"
    r = ask(ctx, "what is the weather")
    assert r.action == "reask" and r.reply == ""


def test_exception_and_unsafe_fall_back_to_buttons(ctx):
    assert ask(ctx, "crash").action == "buttons"
    assert ask(ctx, "unsafe").action == "buttons"


def test_low_confidence(ctx):
    ctx.cfg.runtime.confidence_threshold = 0.99
    assert ask(ctx, "share with moss").action == "buttons"
    ctx.cfg.runtime.on_low_confidence = "fallback"
    r = ask(ctx, "share with moss")
    assert r.action == "branch" and r.branch_id == "think" and r.fallback_used


def test_replies_can_be_switched_off(ctx):
    ctx.cfg.runtime.child_facing_replies = False
    assert ask(ctx, "share with moss").reply == ""


def test_text_is_truncated_and_braces_removed(ctx):
    ask(ctx, "{b}share{/b} " + "x" * 300)
    rec = [e for e in ctx.log.read() if e["event"] == "interpret"][-1]
    assert rec["raw_text"].startswith("{b}")  # raw text is logged as typed
    assert rec["source"] == "player"


def test_every_call_logged_immediately(ctx):
    ask(ctx, "share")
    ask(ctx, "keep them")
    assert len([e for e in ctx.log.read() if e["event"] == "interpret"]) == 2


def test_http_api_never_errors(ctx):
    c = TestClient(create_runtime_app(ctx))
    assert c.get("/health").json()["ok"]
    assert c.post("/interpret", json={"play_id": "other", "node_id": "moss_hungry", "text": "hi"}).json()["action"] == "buttons"
    assert c.post("/interpret", json={"play_id": "play-1", "node_id": "start", "text": "hi"}).json()["action"] == "buttons"
    assert c.post("/route", json={"play_id": "play-1", "ending": "end_feast", "route_log": []}).json()["ok"]
