"""Graph checks done in code, never trusted to the LLM."""
from __future__ import annotations

import re

from ..brief.schema import Brief
from .schema import StoryPlan, outgoing

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def check_plan(plan: StoryPlan, brief: Brief | None = None, max_images: int | None = None) -> list[str]:
    """Return a list of readable errors. Empty list means the plan is valid."""
    errors: list[str] = []
    ids = [n.id for n in plan.nodes]
    nm = plan.node_map()
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errors.append(f"Duplicate node ids: {sorted(dup)}.")
    if plan.start_node_id not in nm:
        errors.append(f"start_node_id '{plan.start_node_id}' does not exist.")
        return errors

    chars = plan.character_map()
    locs = plan.location_map()
    for c in plan.characters:
        if c.name and re.search(r"\b" + re.escape(c.name) + r"\b", c.visual_description, re.IGNORECASE):
            errors.append(f"Character '{c.id}': visual_description must not contain the name.")

    for n in plan.nodes:
        where = f"Node '{n.id}' ({n.type})"
        if n.location_id not in locs:
            errors.append(f"{where}: location '{n.location_id}' does not exist.")
        for cid in n.characters_present:
            if cid not in chars:
                errors.append(f"{where}: character '{cid}' does not exist.")
        for line in n.lines:
            if line.speaker != "narrator" and line.speaker not in chars:
                errors.append(f"{where}: speaker '{line.speaker}' is not 'narrator' or a character id.")
        if not n.lines:
            errors.append(f"{where}: has no lines of text.")
        if n.type == "narration":
            if not n.next:
                errors.append(f"{where}: dead end, narration needs 'next'.")
        elif n.type == "choice":
            if len(n.options) < 2:
                errors.append(f"{where}: needs at least 2 options.")
            if n.next:
                errors.append(f"{where}: choice nodes must not use 'next'.")
        elif n.type == "open_prompt":
            op = n.open_prompt
            if op is None:
                errors.append(f"{where}: missing open_prompt block.")
            else:
                bids = [b.id for b in op.branches]
                if len(op.branches) < 2:
                    errors.append(f"{where}: needs at least 2 branches.")
                if op.fallback_branch_id not in bids:
                    errors.append(f"{where}: fallback_branch_id '{op.fallback_branch_id}' is not one of its branches.")
                if len(set(bids)) != len(bids):
                    errors.append(f"{where}: duplicate branch ids.")
        elif n.type == "ending":
            if n.ending is None:
                errors.append(f"{where}: missing ending block (tag and explanation).")
            if outgoing(n) or n.next:
                errors.append(f"{where}: endings must not lead anywhere.")
        if n.type != "ending" and n.ending is not None:
            errors.append(f"{where}: only ending nodes may have an ending block.")
        if n.type != "open_prompt" and n.open_prompt is not None:
            errors.append(f"{where}: only open_prompt nodes may have an open_prompt block.")
        if n.type != "choice" and n.options:
            errors.append(f"{where}: only choice nodes may have options.")
        for t in outgoing(n):
            if t not in nm:
                errors.append(f"{where}: target '{t}' does not exist.")

    if errors:
        return errors

    # reachability
    reach: set[str] = set()
    stack = [plan.start_node_id]
    while stack:
        cur = stack.pop()
        if cur in reach:
            continue
        reach.add(cur)
        stack.extend(outgoing(nm[cur]))
    unreachable = [i for i in ids if i not in reach]
    if unreachable:
        errors.append(f"Unreachable nodes: {unreachable}.")

    # cycles (prevent looping): DFS colouring
    colour: dict[str, int] = {}

    def dfs(u: str, path: list[str]) -> list[str] | None:
        colour[u] = 1
        for v in outgoing(nm[u]):
            if colour.get(v) == 1:
                return path + [u, v]
            if colour.get(v) is None:
                found = dfs(v, path + [u])
                if found:
                    return found
        colour[u] = 2
        return None

    for i in ids:
        if colour.get(i) is None:
            cyc = dfs(i, [])
            if cyc:
                errors.append(f"Loop found: {' -> '.join(cyc)}. The story must always move forward.")
                break

    # every path terminates in an ending
    endings = {n.id for n in plan.nodes if n.type == "ending"}
    can_end: set[str] = set(endings)
    changed = True
    while changed:
        changed = False
        for n in plan.nodes:
            if n.id not in can_end and outgoing(n) and all(t in can_end for t in outgoing(n)):
                can_end.add(n.id)
                changed = True
    stuck = [i for i in ids if i not in can_end]
    if stuck and not any("Loop found" in e for e in errors):
        errors.append(f"These nodes do not always reach an ending: {stuck}.")

    if not 2 <= len(endings) <= 5:
        errors.append(f"The story has {len(endings)} endings; it must have between 2 and 5.")
    if brief and len(endings) != brief.number_of_endings:
        errors.append(f"The brief asks for {brief.number_of_endings} endings, the plan has {len(endings)}.")

    tags = {nm[e].ending.tag for e in endings if nm[e].ending}
    if "lesson_achieved" not in tags:
        errors.append("At least one ending must be tagged lesson_achieved.")

    n_images = sum(1 for n in plan.nodes if n.image_action)
    if max_images is not None and n_images > max_images:
        errors.append(f"{n_images} nodes ask for an image; the maximum is {max_images}. Remove some image_action values.")
    if not plan.nodes[0:1] or nm[plan.start_node_id].image_action is None:
        errors.append(f"The start node '{plan.start_node_id}' must have an image_action.")

    if not (3 <= len(plan.style_guide.palette) <= 5) or not all(HEX.match(c) for c in plan.style_guide.palette):
        errors.append("style_guide.palette must be 3 to 5 colours written as #rrggbb.")

    if brief:
        errors.extend(check_forbidden(plan, brief.forbidden_themes))
    return errors


def plan_text(plan: StoryPlan) -> list[tuple[str, str]]:
    """All story text with a location label, used for moderation and theme checks."""
    out: list[tuple[str, str]] = [("title", plan.title), ("logline", plan.logline)]
    for n in plan.nodes:
        for i, line in enumerate(n.lines):
            out.append((f"{n.id}.line{i}", line.text))
        if n.image_action:
            out.append((f"{n.id}.image_action", n.image_action))
        for o in n.options:
            out.append((f"{n.id}.option.{o.id}", o.label))
        if n.open_prompt:
            op = n.open_prompt
            out += [(f"{n.id}.question", op.question), (f"{n.id}.reask", op.reask_line), (f"{n.id}.bridge", op.bridge_line)]
            out += [(f"{n.id}.branch.{b.id}", b.button_label) for b in op.branches]
        if n.ending:
            out += [(f"{n.id}.ending", n.ending.title + " " + n.ending.invitation)]
    return out


def check_forbidden(plan: StoryPlan, themes: list[str]) -> list[str]:
    errs = []
    for theme in themes:
        t = theme.strip().lower()
        if not t:
            continue
        pat = re.compile(r"\b" + re.escape(t) + r"\w*\b", re.IGNORECASE)
        hits = [where for where, text in plan_text(plan) if pat.search(text)]
        if hits:
            errs.append(f"Forbidden theme '{theme}' appears in: {hits[:5]}. Remove it.")
    return errs


def graph_layout(plan: StoryPlan) -> dict:
    """Layered layout for the pinboard: depth = longest distance from start (DAG)."""
    nm = plan.node_map()
    depth: dict[str, int] = {plan.start_node_id: 0}
    order = [plan.start_node_id]
    # longest-path layering via repeated relaxation (graph is small)
    for _ in range(len(plan.nodes)):
        changed = False
        for nid in list(depth):
            for t in outgoing(nm[nid]):
                if t in nm and depth.get(t, -1) < depth[nid] + 1 and depth[nid] + 1 <= len(plan.nodes):
                    depth[t] = depth[nid] + 1
                    changed = True
                    if t not in order:
                        order.append(t)
        if not changed:
            break
    for n in plan.nodes:
        depth.setdefault(n.id, max(depth.values(), default=0) + 1)
    layers: dict[int, list[str]] = {}
    for nid in [n.id for n in plan.nodes]:
        layers.setdefault(depth[nid], []).append(nid)
    pos = {}
    for d, members in layers.items():
        for i, nid in enumerate(members):
            pos[nid] = {"col": d, "row": i, "rows": len(members)}
    edges = []
    for n in plan.nodes:
        if n.type == "choice":
            edges += [{"from": n.id, "to": o.target, "label": o.label} for o in n.options]
        elif n.type == "open_prompt" and n.open_prompt:
            edges += [{"from": n.id, "to": b.target, "label": b.button_label} for b in n.open_prompt.branches]
        elif n.next:
            edges.append({"from": n.id, "to": n.next, "label": ""})
    return {"positions": pos, "edges": edges, "columns": max(layers) + 1 if layers else 1}
