import pytest

from TallTale.gateway import Gateway
from TallTale.logging import JsonlLogger
from TallTale.planner.pipeline import PlanningFailed, cohesion_check, diff_plans, feedback_items, plan_story, revise_plan
from TallTale.providers import get_providers


def gw(cfg, tmp_path, **mock):
    return Gateway(cfg, get_providers("mock", **mock), JsonlLogger(tmp_path / "log.jsonl"))


def test_repair_loop_fixes_bad_plan(cfg, brief, tmp_path):
    g = gw(cfg, tmp_path, bad_plans=2)
    plan = plan_story(g, brief)
    assert plan.title
    assert g.p.state.calls.count("StoryPlan") == 3
    events = [e["event"] for e in g.log.read()]
    assert events.count("graph_check") == 3


def test_repair_gives_up_after_max_attempts(cfg, brief, tmp_path):
    g = gw(cfg, tmp_path, bad_plans=99)
    with pytest.raises(PlanningFailed):
        plan_story(g, brief)
    assert g.p.state.calls.count("StoryPlan") == 1 + cfg.caps.max_repair_attempts


def test_cohesion_repair_runs_once(cfg, brief, plan, tmp_path):
    g = gw(cfg, tmp_path, contradictions=5)
    fixed, changes, found = cohesion_check(g, plan, brief)
    assert found and g.p.state.calls.count("CohesionReport") == 1
    assert g.p.state.calls.count("RevisionResult") == 1


def test_feedback_items_and_revision_diff(cfg, brief, plan, tmp_path):
    fb = {"nodes": {"keep_path": {"text": "less sad", "chips": ["too_scary"]}, "start": {"text": "", "chips": []}},
          "images": {"river": {"text": "", "chips": [], "regenerate": True}}, "general": "  nice  "}
    items = feedback_items(fb)
    assert [i["scope"] for i in items] == ["node", "image", "general"]
    g = gw(cfg, tmp_path)
    new, changes, _ = revise_plan(g, plan, brief, fb)
    d = diff_plans(plan, new, changes)
    changed = {n["node_id"] for n in d["nodes"]}
    assert "keep_path" in changed and "river" in changed
    # the revision prompt contained the whole plan and all feedback in one call
    call = next(e for e in g.log.read() if e.get("event") == "provider_call" and e["params"]["schema"] == "RevisionResult")
    assert '"start_node_id"' in call["user_text"] and "less sad" in call["user_text"] and "nice" in call["user_text"]
