from TallTale.assets.images import compose_scene_prompt, generate_story_images
from TallTale.gateway import Gateway
from TallTale.providers import get_providers
from TallTale.runs import Run


def test_prompt_is_composed_from_blocks_without_names(cfg, plan, brief):
    run = Run.create(cfg, brief)
    g = Gateway(cfg, get_providers("mock"), run.log, run)
    node = plan.node_map()["river"]
    p = compose_scene_prompt(g, plan, node)
    assert plan.style_guide.art_style in p.text
    assert plan.character_map()["pip"].visual_description in p.text
    assert plan.location_map()["river"].visual_description in p.text
    assert node.image_action in p.text
    assert "Pip" not in p.text and "Moss " not in p.text
    assert compose_scene_prompt(g, plan, node).hash == p.hash  # deterministic


def test_cache_and_regeneration(cfg, plan, brief):
    run = Run.create(cfg, brief)
    prov = get_providers("mock")
    g = Gateway(cfg, prov, run.log, run)
    a1 = generate_story_images(run, g, plan, 1)
    n_images = prov.state.calls.count("image")
    assert n_images == sum(1 for n in plan.nodes if n.image_action)
    a2 = generate_story_images(run, g, plan, 2, regenerate={"start"})
    assert prov.state.calls.count("image") == n_images + 1
    assert a2["river"]["file"] == a1["river"]["file"] and a2["start"]["file"] != a1["start"]["file"]


def test_cap_reached_stops_cleanly(cfg, plan, brief):
    cfg.caps.max_image_calls_per_story = 2
    run = Run.create(cfg, brief)
    g = Gateway(cfg, get_providers("mock"), run.log, run)
    assets = generate_story_images(run, g, plan, 1)
    assert sum(1 for a in assets.values() if a["status"] == "cap_reached") == len(assets) - 2
    assert "max_image_calls_per_story" in run.state()["warning"]


def test_api_error_uses_placeholder(cfg, plan, brief):
    run = Run.create(cfg, brief)
    g = Gateway(cfg, get_providers("mock", fail_images=True), run.log, run)
    assets = generate_story_images(run, g, plan, 1)
    assert all(a["status"] == "placeholder" for a in assets.values())
    assert any(e["event"] == "image_error" for e in run.log.read())


def test_text_cap(cfg, brief):
    import pytest

    from TallTale.gateway import CapReached
    from TallTale.planner.pipeline import plan_story

    cfg.caps.max_text_calls_per_story = 1
    run = Run.create(cfg, brief)
    g = Gateway(cfg, get_providers("mock", bad_plans=1), run.log, run)
    with pytest.raises(CapReached):
        plan_story(g, brief)
