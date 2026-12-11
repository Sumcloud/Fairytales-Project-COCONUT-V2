"""Deterministic image prompt composition, caching by prompt hash, caps and placeholders."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..gateway import CapReached, Gateway
from ..planner.schema import Node, StoryPlan
from ..prompts import RenderedPrompt
from ..providers import ProviderError
from .png import placeholder_png


def style_block(gw: Gateway, plan: StoryPlan) -> str:
    sg = plan.style_guide
    return gw.render("image.style_block", art_style=sg.art_style, palette=sg.palette, mood=sg.mood).text


def compose_scene_prompt(gw: Gateway, plan: StoryPlan, node: Node) -> RenderedPrompt:
    """style block + fixed blocks of the characters present + fixed block of the location + scene action.
    Character names are never included: only their fixed visual descriptions."""
    cm, lm = plan.character_map(), plan.location_map()
    chars = [cm[c].visual_description for c in node.characters_present if c in cm]
    loc = lm[node.location_id].visual_description if node.location_id in lm else ""
    return gw.render("image.scene", style_block=style_block(gw, plan), characters=chars, location=loc, action=node.image_action or "")


def _key(prompt: RenderedPrompt, salt: str = "") -> str:
    return hashlib.sha256((prompt.text + "|" + salt).encode("utf-8")).hexdigest()[:20]


def generate_story_images(run, gw: Gateway, plan: StoryPlan, version: int, regenerate: set[str] | None = None, on_image=None) -> dict:
    """Generate (or reuse from cache) one image per node with an image_action.

    Unchanged prompts hit the cache, so after a revision only changed or flagged images are generated.
    `regenerate` forces a new image for those node ids even when the prompt is unchanged.
    Returns the asset map for this plan version and stores it as assets/v<version>.json.
    """
    regenerate = regenerate or set()
    previous = run.read_json(f"assets/v{version - 1}.json", {}) if version > 1 else {}
    img_dir: Path = run.dir / "images"
    img_dir.mkdir(exist_ok=True)
    assets: dict = {}
    stop_message = None
    for node in plan.nodes:
        if not node.image_action:
            continue
        prompt = compose_scene_prompt(gw, plan, node)
        salt = ""
        if node.id in regenerate:
            salt = f"regen-v{version}"
        elif previous.get(node.id, {}).get("prompt_hash") == prompt.hash:
            salt = previous[node.id].get("salt", "")  # keep the image the parent already saw
        key = _key(prompt, salt)
        path = img_dir / f"{key}.png"
        entry = {"file": f"images/{key}.png", "prompt_hash": prompt.hash, "salt": salt, "source": "ai", "status": "ok"}
        if path.exists():
            entry["cached"] = True
            if node.id in previous and previous[node.id].get("file") == entry["file"]:
                entry["status"] = previous[node.id].get("status", "ok")
        elif stop_message:
            path = img_dir / "placeholder.png"
            path.write_bytes(placeholder_png())
            entry.update(file="images/placeholder.png", status="cap_reached")
        else:
            try:
                png = gw.image(prompt, node_id=node.id)
                mod = gw.moderate_image(png, where=node.id)
                if mod.flagged:
                    entry["status"] = "flagged"
                    png = placeholder_png()
                path.write_bytes(png)
            except CapReached as e:
                stop_message = str(e)
                run.log.event("cap_reached", message=stop_message)
                ph = img_dir / "placeholder.png"
                ph.write_bytes(placeholder_png())
                entry.update(file="images/placeholder.png", status="cap_reached")
            except ProviderError as e:
                run.log.event("image_error", node_id=node.id, error=str(e))
                path.write_bytes(placeholder_png())
                entry["status"] = "placeholder"
        assets[node.id] = entry
        if on_image:
            on_image(node.id, entry)
    run.write_json(f"assets/v{version}.json", assets)
    if stop_message:
        run.update_state(warning=stop_message)
    return assets


def generate_reference_images(run, gw: Gateway, plan: StoryPlan) -> dict:
    """Optional (config.reference_images): one reference sheet per main character.
    The current OpenAI provider path does not pass references into scene generation; the sheets are
    stored for the parent and for future providers that support references."""
    out = {}
    sb = style_block(gw, plan)
    for c in plan.characters[:2]:
        prompt = gw.render("image.character_reference", style_block=sb, character=c.visual_description)
        try:
            png = gw.image(prompt, node_id=f"ref:{c.id}")
        except (ProviderError, CapReached) as e:
            run.log.event("image_error", node_id=f"ref:{c.id}", error=str(e))
            continue
        p = run.dir / "images" / f"ref_{c.id}.png"
        p.write_bytes(png)
        out[c.id] = f"images/ref_{c.id}.png"
    run.write_json("assets/references.json", out)
    return out
