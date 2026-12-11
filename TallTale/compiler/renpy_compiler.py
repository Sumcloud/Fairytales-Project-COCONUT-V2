"""Deterministic compiler: approved StoryPlan JSON -> Ren'Py project.

The LLM never writes .rpy. Every line below is produced from templates and the validated plan.
Output: <run>/renpy/game/{script.rpy, tt_data.rpy, tt_runtime.rpy, tt_strings.rpy, options.rpy,
gui.rpy, screens.rpy, guisupport.rpy, images/}
"""
from __future__ import annotations

import colorsys
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..planner.graph import check_plan
from ..planner.schema import Node, StoryPlan, story_order

TEMPLATES = Path(__file__).with_name("templates")
UI_STRINGS = Path(__file__).with_name("ui_strings.json")


class CompileError(RuntimeError):
    pass


# ---------------------------------------------------------------------- escaping

def rpy_str(text: str) -> str:
    """A Ren'Py string literal that shows `text` exactly: no text tags, no interpolation."""
    t = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    t = t.replace("[", "[[").replace("{", "{{")
    return f'"{t}"'


def py_literal(value) -> str:
    """Python literal for data blocks (repr of plain JSON data is valid Python)."""
    return repr(json.loads(json.dumps(value)))


def ident(prefix: str, raw: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z_]", "_", raw)
    return f"{prefix}{s}"


# ---------------------------------------------------------------------- colours

def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c * 255)))) for c in rgb)


def _rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))


def palette_colors(palette: list[str]) -> dict:
    """Derive game UI colours from the story palette (the game matches the story somewhat)."""
    cols = [_rgb(c) for c in palette] or [_rgb("#a9c7ec")]
    # accent: the most saturated palette colour, darkened enough for white-ish backgrounds
    def sat(c):
        return colorsys.rgb_to_hsv(*c)[1]

    base = max(cols, key=sat)
    h, s, v = colorsys.rgb_to_hsv(*base)
    accent = colorsys.hsv_to_rgb(h, max(0.35, min(0.6, s + 0.15)), 0.78)
    accent_soft = colorsys.hsv_to_rgb(h, 0.18, 0.97)
    panel = colorsys.hsv_to_rgb(h, 0.06, 0.99)
    return {
        "accent": _hex(accent),
        "accent_soft": _hex(accent_soft),
        "panel": _hex(panel) + "f0",
        "input": "#ffffff",
        "text": "#3d3a46",
        "muted_text": "#6b6778",
        "plain": _hex(colorsys.hsv_to_rgb(h, 0.12, 0.96)),
    }


# ---------------------------------------------------------------------- template project from SDK

def _sdk_template(sdk: Path | None) -> Path | None:
    if not sdk:
        return None
    t = Path(sdk) / "gui" / "game"
    return t if (t / "screens.rpy").exists() and (t / "gui.rpy").exists() else None


def _patch_gui(text: str, colors: dict) -> str:
    repl = {
        "gui.accent_color": colors["accent"],
        "gui.idle_color": "#707070",
        "gui.idle_small_color": "#606060",
        "gui.selected_color": "#555555",
        "gui.text_color": colors["text"],
        "gui.interface_text_color": colors["text"],
        "gui.choice_button_text_idle_color": "#555555",
        "gui.choice_button_text_hover_color": colors["text"],
    }
    for key, val in repl.items():
        text = re.sub(rf'^define {re.escape(key)} = .*$', f'define {key} = "{val}"', text, flags=re.M)
    for key in ("gui.text_font", "gui.name_text_font", "gui.interface_text_font"):
        text = re.sub(rf'^define {re.escape(key)} = .*$', f'define {key} = "fonts/Nunito-Regular.ttf"', text, flags=re.M)
    return text


def _patch_guisupport(text: str, colors: dict) -> str:
    # light theme: boring colour white, light=True (GuiParameters(prefix, template, w, h, accent, boring, light, ...))
    return text.replace('accent_color, "#000000", False,', f'accent_color, "#ffffff", True,')


def _patch_screens(text: str) -> str:
    anchor = '        textbutton _("Load") action ShowMenu("load")\n'
    if anchor in text and "tt_endings" not in text:
        text = text.replace(anchor, anchor + '\n        textbutton TT_TEXT["endings"] action ShowMenu("tt_endings")\n')
    return text


def _patch_options(text: str, title: str, slug: str) -> str:
    text = re.sub(r"^define config.name = .*$", f"define config.name = {rpy_str(title)}", text, flags=re.M)
    text = re.sub(r'^define build.name = .*$', f'define build.name = "{slug}"', text, flags=re.M)
    text = re.sub(r'^define config.save_directory = .*$', f'define config.save_directory = "talltale-{slug}"', text, flags=re.M)
    text = re.sub(r'^define config.window_icon = .*$', "", text, flags=re.M)
    return text


# ---------------------------------------------------------------------- script generation

def _image_plan(plan: StoryPlan, assets: dict) -> dict[str, tuple[str, str] | None]:
    """For each node: (image_name, mode) where mode is 'own' or 'blur', or None for a plain colour.
    Nodes without their own image reuse the latest image of the same location (blurred)."""
    order = story_order(plan)
    have = {nid for nid, a in assets.items() if a.get("file")}
    by_loc_order: dict[str, list[str]] = {}
    for n in order:
        if n.id in have:
            by_loc_order.setdefault(n.location_id, []).append(n.id)
    out: dict[str, tuple[str, str] | None] = {}
    for idx, n in enumerate(order):
        if n.id in have:
            out[n.id] = (ident("tt_img_", n.id), "own")
            continue
        cands = by_loc_order.get(n.location_id, [])
        before = [c for c in cands if [o.id for o in order].index(c) < idx]
        pick = (before[-1] if before else (cands[0] if cands else None))
        out[n.id] = (ident("tt_img_", pick), "blur") if pick else None
    return out


def _say(plan: StoryPlan, line) -> str:
    if line.speaker == "narrator" or line.speaker not in plan.character_map():
        return f"    {rpy_str(line.text)}"
    return f"    {ident('ch_', line.speaker)} {rpy_str(line.text)}"


def _scene(img) -> list[str]:
    if img is None:
        return ["    scene tt_plain", "    with dissolve"]
    name, mode = img
    if mode == "own":
        return [f"    scene {name} at tt_bg_blur", f"    show {name} as tt_fg_img at tt_fg", "    with dissolve"]
    return [f"    scene {name} at tt_bg_blur", "    with dissolve"]


def build_script(plan: StoryPlan, assets: dict) -> str:
    imgs = _image_plan(plan, assets)
    out: list[str] = ["## Generated by the Tall-Tales compiler from the approved story. Do not edit by hand.", ""]
    for c in plan.characters:
        out.append(f"define {ident('ch_', c.id)} = Character({rpy_str(c.name)}, who_color=TT_COLORS[\"accent\"])")
    out.append("")
    for nid in sorted(n.id for n in plan.nodes if imgs.get(n.id) and imgs[n.id][1] == "own"):
        out.append(f'image {ident("tt_img_", nid)} = "images/{nid}.png"')
    out.append('image tt_plain = Solid(TT_COLORS["plain"])')
    out += ["", "label start:", "    $ route_log = []", "    $ tt_node_entered = 0.0", f"    jump {ident('n_', plan.start_node_id)}", ""]
    for n in story_order(plan):
        out += _node(plan, n, imgs.get(n.id))
    return "\n".join(out) + "\n"


def _node(plan: StoryPlan, n: Node, img) -> list[str]:
    nm = plan.node_map()
    L = [f"label {ident('n_', n.id)}:"]
    if n.type == "ending":
        L += _scene(img)
        L += [_say(plan, line) for line in n.lines]
        L += [f'    $ tt_finish("{n.id}")', f'    call screen tt_ending_card("{n.id}")', "    return", ""]
        return L
    L.append(f'    $ tt_visit("{n.id}")')
    L += _scene(img)
    if n.type == "narration":
        L += [_say(plan, line) for line in n.lines]
        L += [f"    jump {ident('n_', n.next)}", ""]
    elif n.type == "choice":
        L += [_say(plan, line) for line in n.lines[:-1]]
        L.append("    menu:")
        last = n.lines[-1] if n.lines else None
        if last:
            L.append("    " + _say(plan, last))
        for o in n.options:
            L += [f"        {rpy_str(o.label)}:", f'            $ tt_choice("{n.id}", "{o.id}", {rpy_str(o.label)})', f"            jump {ident('n_', o.target)}"]
        L.append("")
    elif n.type == "open_prompt":
        op = n.open_prompt
        L += [_say(plan, line) for line in n.lines]
        L.append(f'    call tt_open_prompt("{n.id}")')
        first = True
        for b in op.branches:
            kw = "if" if first else "elif"
            first = False
            L += [f'    {kw} _return == "{b.id}":', f"        jump {ident('n_', b.target)}"]
        fb = next(b for b in op.branches if b.id == op.fallback_branch_id)
        L += [f"    jump {ident('n_', fb.target)}", ""]
    assert all(t in nm for t in ([n.next] if n.next else []))
    return L


def build_data(plan: StoryPlan, assets: dict, run_id: str, max_len: int, max_reasks: int, colors: dict) -> str:
    prompts = {}
    for n in plan.nodes:
        if n.type == "open_prompt" and n.open_prompt:
            op = n.open_prompt
            prompts[n.id] = {
                "question": op.question,
                "context": n.lines[-1].text if n.lines else "",
                "reask_line": op.reask_line,
                "bridge_line": op.bridge_line,
                "branches": [{"id": b.id, "button_label": b.button_label} for b in op.branches],
                "branch_ids": [b.id for b in op.branches],
                "fallback": op.fallback_branch_id,
            }
    endings = {}
    order = []
    for n in story_order(plan):
        if n.type == "ending" and n.ending:
            order.append(n.id)
            endings[n.id] = {
                "title": n.ending.title,
                "invitation": n.ending.invitation,
                "tag": n.ending.tag,
                "image": f"images/{n.id}.png" if n.id in assets and assets[n.id].get("file") else None,
            }
    lines = [
        "## Generated by the Tall-Tales compiler. Story data only; no logic.",
        "init -10 python:",
        f"    TT_RUN_ID = {py_literal(run_id)}",
        f"    TT_MAX_LEN = {int(max_len)}",
        f"    TT_MAX_REASKS = {int(max_reasks)}",
        f"    TT_COLORS = {py_literal(colors)}",
        f"    TT_PROMPTS = {py_literal(prompts)}",
        f"    TT_ENDINGS = {py_literal(endings)}",
        f"    TT_ENDING_ORDER = {py_literal(order)}",
    ]
    return "\n".join(lines) + "\n"


def build_strings(language: str) -> str:
    strings = json.loads(UI_STRINGS.read_text(encoding="utf-8"))
    table = strings.get(language) or strings["en"]
    return "## UI strings for the game, from TallTale/compiler/ui_strings.json.\ninit -10 python:\n" + f"    TT_TEXT = {py_literal(table)}\n"


# ---------------------------------------------------------------------- main entry

def compile_story(final: dict, run_dir: Path, sdk_path: str | None, max_reasks: int = 2) -> dict:
    plan = StoryPlan.model_validate(final["plan"])
    errors = check_plan(plan)
    if errors:
        raise CompileError("The approved story does not pass the graph checks:\n- " + "\n- ".join(errors))
    assets = final.get("assets", {})
    brief = final.get("brief", {})
    out = run_dir / "renpy"
    game = out / "game"
    if out.exists():
        shutil.rmtree(out)
    (game / "images").mkdir(parents=True)
    colors = palette_colors(plan.style_guide.palette)
    slug = re.sub(r"[^a-z0-9]+", "-", plan.title.lower()).strip("-")[:40] or "story"
    warnings = []

    tpl = _sdk_template(Path(sdk_path) if sdk_path else None)
    if tpl:
        for name in ("gui.rpy", "screens.rpy", "guisupport.rpy", "options.rpy"):
            src = tpl / name
            if not src.exists():
                continue
            text = src.read_text(encoding="utf-8-sig")
            text = {"gui.rpy": lambda t: _patch_gui(t, colors), "screens.rpy": _patch_screens,
                    "guisupport.rpy": lambda t: _patch_guisupport(t, colors),
                    "options.rpy": lambda t: _patch_options(t, plan.title, slug)}[name](text)
            (game / name).write_text(text, encoding="utf-8")
        # gui/ images are generated by guisupport.rpy from the accent colour at first start
        fonts = Path(__file__).resolve().parent.parent / "assets" / "fonts"
        (game / "fonts").mkdir(exist_ok=True)
        for f in ("Nunito-Regular.ttf", "Nunito-Bold.ttf", "OFL.txt"):
            if (fonts / f).exists():
                shutil.copyfile(fonts / f, game / "fonts" / f)
    else:
        warnings.append("Ren'Py SDK template not found (set renpy.sdk_path): the project has no gui.rpy/screens.rpy and will not run until it is compiled with the SDK path set.")

    for nid, a in assets.items():
        src = run_dir / a["file"]
        if src.exists():
            shutil.copyfile(src, game / "images" / f"{nid}.png")
    shutil.copyfile(TEMPLATES / "tt_runtime.rpy", game / "tt_runtime.rpy")
    (game / "tt_data.rpy").write_text(
        build_data(plan, assets, final.get("run_id", ""), brief.get("max_free_text_length", 60), max_reasks, colors), encoding="utf-8")
    (game / "tt_strings.rpy").write_text(build_strings(plan.language), encoding="utf-8")
    (game / "script.rpy").write_text(build_script(plan, assets), encoding="utf-8")
    return {"project_dir": str(out), "warnings": warnings, "used_sdk_template": bool(tpl)}


def renpy_launcher(sdk_path: str) -> list[str]:
    sdk = Path(sdk_path)
    if sys.platform.startswith("win"):
        exe = sdk / "renpy.exe"
        if exe.exists():
            return [str(exe)]
    sh = sdk / "renpy.sh"
    if sh.exists():
        return ["sh", str(sh)]
    raise CompileError(f"No Ren'Py launcher found in {sdk}")


def run_lint(project_dir: str, sdk_path: str | None, timeout: int = 180) -> dict:
    if not sdk_path or not Path(sdk_path).exists():
        return {"ran": False, "ok": None, "output": "Ren'Py SDK not configured; lint skipped."}
    try:
        cmd = renpy_launcher(sdk_path) + [str(project_dir), "lint"]
    except CompileError as e:
        return {"ran": False, "ok": None, "output": str(e)}
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        return {"ran": False, "ok": None, "output": f"Could not run lint: {e}"}
    out = (p.stdout or "") + (p.stderr or "")
    lint_file = Path(project_dir) / "lint.txt"
    if lint_file.exists():
        out += lint_file.read_text(encoding="utf-8", errors="replace")
    ok = p.returncode == 0 and "error" not in out.lower().split("statistics")[0]
    return {"ran": True, "ok": ok, "returncode": p.returncode, "output": out[-6000:]}
