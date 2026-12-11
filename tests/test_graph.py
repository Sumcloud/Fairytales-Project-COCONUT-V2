from TallTale.planner.graph import check_plan, graph_layout
from TallTale.planner.schema import StoryPlan


def errs(d, brief=None, max_images=12):
    return check_plan(StoryPlan.model_validate(d), brief, max_images)


def test_fixture_is_valid(plan, brief):
    assert check_plan(plan, brief, 12) == []


def test_dangling_target(plan_dict):
    plan_dict["nodes"][1]["next"] = "nowhere"
    assert any("does not exist" in e for e in errs(plan_dict))


def test_unreachable_node(plan_dict):
    extra = dict(plan_dict["nodes"][-1], id="orphan_end")
    plan_dict["nodes"].append(extra)
    assert any("Unreachable" in e for e in errs(plan_dict))


def test_loop_detected(plan_dict):
    for n in plan_dict["nodes"]:
        if n["id"] == "share_path":
            n["next"] = "start"
    assert any("Loop" in e for e in errs(plan_dict))


def test_dead_end(plan_dict):
    for n in plan_dict["nodes"]:
        if n["id"] == "share_path":
            n["next"] = None
    assert any("dead end" in e for e in errs(plan_dict))


def test_endings_count_and_brief_match(plan_dict, brief):
    plan_dict["nodes"] = [n for n in plan_dict["nodes"] if n["id"] != "end_partial"]
    for n in plan_dict["nodes"]:
        if n["id"] == "find_moss":
            for b in n["open_prompt"]["branches"]:
                b["target"] = "end_alone"
    e = errs(plan_dict, brief)
    assert any("brief asks for 3 endings" in x for x in e)


def test_too_many_endings(plan_dict):
    ending = next(n for n in plan_dict["nodes"] if n["id"] == "end_alone")
    for i in range(4):
        plan_dict["nodes"].append(dict(ending, id=f"extra_end{i}"))
    opts = next(n for n in plan_dict["nodes"] if n["id"] == "river_alone")["options"]
    for i in range(4):
        opts.append({"id": f"x{i}", "label": "x", "target": f"extra_end{i}"})
    assert any("between 2 and 5" in x for x in errs(plan_dict))


def test_open_prompt_needs_valid_fallback(plan_dict):
    n = next(n for n in plan_dict["nodes"] if n["id"] == "moss_hungry")
    n["open_prompt"]["fallback_branch_id"] = "nope"
    assert any("fallback_branch_id" in e for e in errs(plan_dict))


def test_forbidden_theme_found(plan_dict, brief):
    plan_dict["nodes"][0]["lines"][0]["text"] = "There were weapons everywhere."
    assert any("Forbidden theme 'weapons'" in e for e in errs(plan_dict, brief))


def test_image_cap(plan_dict):
    assert any("maximum is 3" in e for e in errs(plan_dict, max_images=3))


def test_name_not_in_visual_description(plan_dict):
    plan_dict["characters"][0]["visual_description"] = "Pip, a hedgehog"
    assert any("must not contain the name" in e for e in errs(plan_dict))


def test_layout_covers_all_nodes(plan):
    lay = graph_layout(plan)
    assert set(lay["positions"]) == {n.id for n in plan.nodes}
    assert lay["positions"]["start"]["col"] == 0
