import re

from TallTale.compiler.renpy_compiler import build_data, build_script, compile_story, palette_colors, rpy_str


def final_from(plan, brief, assets=None):
    assets = assets if assets is not None else {n.id: {"file": f"images/{n.id}.png"} for n in plan.nodes if n.image_action}
    return {"run_id": "run-test", "plan": plan.model_dump(mode="json"), "assets": assets, "brief": brief.model_dump(mode="json")}


def test_rpy_str_escapes_everything():
    s = rpy_str('He said "hi" [x] {b}bold{/b} \\ end')
    assert s == '"He said \\"hi\\" [[x] {{b}bold{{/b} \\\\ end"'


def test_script_structure(plan):
    script = build_script(plan, {n.id: {"file": "x"} for n in plan.nodes if n.image_action})
    labels = set(re.findall(r"^label (\w+):", script, re.M))
    for n in plan.nodes:
        assert f"n_{n.id}" in labels
    assert "start" in labels
    # every jump target is a defined label
    for target in re.findall(r"jump (\w+)", script):
        assert target in labels
    # open prompts go through the shared flow; endings record and return
    assert script.count('call tt_open_prompt("') == sum(1 for n in plan.nodes if n.type == "open_prompt")
    assert script.count("$ tt_finish(") == sum(1 for n in plan.nodes if n.type == "ending")
    assert script.count("menu:") == sum(1 for n in plan.nodes if n.type == "choice")
    assert "define ch_pip = Character(\"Pip\"" in script
    # no raw model text outside string literals: every say line is a quoted string
    for line in script.splitlines():
        if line.startswith("    ch_") or line.startswith('    "'):
            assert line.rstrip().endswith('"')


def test_nodes_without_image_reuse_location_blurred(plan):
    assets = {n.id: {"file": "x"} for n in plan.nodes if n.image_action}
    script = build_script(plan, assets)
    block = script.split("label n_share_path:")[1].split("label ")[0]
    assert "at tt_bg_blur" in block and "tt_fg" not in block


def test_compile_is_deterministic(tmp_path, plan, brief):
    run_dir = tmp_path / "run"
    (run_dir / "images").mkdir(parents=True)
    final = final_from(plan, brief)
    compile_story(final, run_dir, None)
    first = {p.name: p.read_text() for p in (run_dir / "renpy" / "game").glob("*.rpy")}
    compile_story(final, run_dir, None)
    second = {p.name: p.read_text() for p in (run_dir / "renpy" / "game").glob("*.rpy")}
    assert first == second
    assert {"script.rpy", "tt_data.rpy", "tt_runtime.rpy", "tt_strings.rpy"} <= set(first)


def test_runtime_uses_fetch_from_script_flow():
    from TallTale.compiler.renpy_compiler import TEMPLATES

    rt = (TEMPLATES / "tt_runtime.rpy").read_text()
    assert "renpy.fetch(" in rt and 'result="json"' in rt
    assert "urllib" not in rt and "import requests" not in rt
    assert "show screen tt_thinking" in rt  # thinking screen while waiting
    assert "renpy.block_rollback()" in rt
    assert 'exclude "{}[]"' in rt
    # the fetch is never inside a screen action
    screens = re.findall(r"^screen .*?(?=^\S)", rt, re.S | re.M)
    assert all("tt_interpret" not in s for s in screens)


def test_data_and_colours(plan):
    colors = palette_colors(plan.style_guide.palette)
    data = build_data(plan, {}, "run-x", 60, 2, colors)
    assert "TT_PROMPTS" in data and "moss_hungry" in data and "TT_MAX_LEN = 60" in data
    assert re.match(r"#[0-9a-f]{6}", colors["accent"])
