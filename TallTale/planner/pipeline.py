"""Planning, repair, revision, cohesion check and diff."""
from __future__ import annotations

import json

from ..brief.schema import Brief
from ..gateway import Gateway
from ..providers import ProviderError
from .graph import check_plan, plan_text
from .schema import CohesionReport, NodeChange, RevisionResult, StoryPlan


class PlanningFailed(RuntimeError):
    pass


def _brief_vars(brief: Brief) -> dict:
    return {"brief": brief.model_dump(mode="json")}


def _validate(gw: Gateway, plan: StoryPlan, brief: Brief) -> list[str]:
    errors = check_plan(plan, brief, gw.cfg.caps.max_images_per_story)
    if errors:
        return errors
    try:
        flagged = gw.moderate_texts(plan_text(plan), source="ai")
    except ProviderError as e:
        gw.log.event("warning", message=f"Moderation unavailable, generated text not checked: {e}")
        flagged = []
    return [f"Moderation flagged the text at {f['where']}: \"{f['text']}\". Rewrite it gently." for f in flagged]


def _repair_loop(gw: Gateway, plan: StoryPlan, brief: Brief, system_id: str, system_vars: dict, progress=None) -> StoryPlan:
    errors = _validate(gw, plan, brief)
    attempt = 0
    while errors:
        gw.log.event("graph_check", ok=False, errors=errors, attempt=attempt)
        if attempt >= gw.cfg.caps.max_repair_attempts:
            raise PlanningFailed("The story plan still has problems after " f"{attempt} repair attempts:\n- " + "\n- ".join(errors))
        attempt += 1
        if progress:
            progress("repairing", attempt=attempt, errors=errors)
        repair = gw.render("planner.repair", errors=errors, plan_json=plan.model_dump_json())
        plan = gw.structured("planner", system_id, "planner.repair", StoryPlan, system_vars=system_vars, extra_user=repair)
        errors = _validate(gw, plan, brief)
    gw.log.event("graph_check", ok=True, attempt=attempt)
    return plan


def plan_story(gw: Gateway, brief: Brief, progress=None) -> StoryPlan:
    sv = {**_brief_vars(brief), "max_images": gw.cfg.caps.max_images_per_story}
    if progress:
        progress("planning")
    plan = gw.structured("planner", "planner.system", "planner.user", StoryPlan, system_vars=sv, user_vars=_brief_vars(brief))
    return _repair_loop(gw, plan, brief, "planner.system", sv, progress)


# ---------------------------------------------------------------------- feedback


def feedback_items(feedback: dict) -> list[dict]:
    """Flatten the review form into numbered items: per node, per image, general."""
    items: list[dict] = []
    n = 0
    for nid, f in (feedback.get("nodes") or {}).items():
        if (f.get("text") or "").strip() or f.get("chips"):
            n += 1
            items.append({"id": f"fb{n}", "scope": "node", "target": nid, "text": (f.get("text") or "").strip(), "chips": f.get("chips", []), "regenerate": False})
    for nid, f in (feedback.get("images") or {}).items():
        if (f.get("text") or "").strip() or f.get("chips") or f.get("regenerate"):
            n += 1
            items.append({"id": f"fb{n}", "scope": "image", "target": nid, "text": (f.get("text") or "").strip(), "chips": f.get("chips", []), "regenerate": bool(f.get("regenerate"))})
    if (feedback.get("general") or "").strip():
        n += 1
        items.append({"id": f"fb{n}", "scope": "general", "target": "", "text": feedback["general"].strip(), "chips": [], "regenerate": False})
    return items


CHIP_LABELS = {
    "love_it": "love this, keep it",
    "too_scary": "too scary, make it gentler",
    "too_long": "too long, make it shorter",
    "simpler_words": "use simpler words",
    "change_image": "change the image",
}


def revise_plan(gw: Gateway, plan: StoryPlan, brief: Brief, feedback: dict, progress=None) -> tuple[StoryPlan, list[NodeChange], list[dict]]:
    """One revision call with the complete current plan and all feedback combined, then graph checks,
    then a cohesion check with one automatic repair attempt."""
    items = feedback_items(feedback)
    for it in items:
        it["chips"] = [CHIP_LABELS.get(c, c) for c in it["chips"]]
    planner_rules = gw.render("planner.system", **_brief_vars(brief), max_images=gw.cfg.caps.max_images_per_story).text
    sv = {"planner_rules": planner_rules}
    if progress:
        progress("revising", feedback_items=len(items))
    res = gw.structured(
        "planner", "revision.system", "revision.user", RevisionResult, system_vars=sv,
        user_vars={"plan_json": plan.model_dump_json(), "feedback": items},
    )
    new_plan = _repair_loop(gw, res.plan, brief, "planner.system", {**_brief_vars(brief), "max_images": gw.cfg.caps.max_images_per_story}, progress)
    changes = list(res.changes)
    new_plan, extra, report = cohesion_check(gw, new_plan, brief, progress)
    changes += extra
    return new_plan, changes, report


def cohesion_check(gw: Gateway, plan: StoryPlan, brief: Brief, progress=None) -> tuple[StoryPlan, list[NodeChange], list[dict]]:
    if progress:
        progress("cohesion_check")
    rep = gw.structured("cohesion", "cohesion.system", "cohesion.user", CohesionReport, user_vars={"plan_json": plan.model_dump_json()})
    found = [c.model_dump() for c in rep.contradictions]
    gw.log.event("cohesion_report", contradictions=found)
    if not found:
        return plan, [], []
    if progress:
        progress("cohesion_repair", contradictions=len(found))
    prompt = gw.render("cohesion.repair", contradictions=found, plan_json=plan.model_dump_json())
    sv = {"planner_rules": gw.render("planner.system", **_brief_vars(brief), max_images=gw.cfg.caps.max_images_per_story).text}
    try:
        res = gw.structured("planner", "revision.system", "cohesion.repair", RevisionResult, system_vars=sv, extra_user=prompt)
    except ProviderError as e:
        gw.log.event("warning", message=f"Cohesion repair failed, keeping the plan: {e}")
        return plan, [], found
    fixed = res.plan
    if check_plan(fixed, brief, gw.cfg.caps.max_images_per_story):
        gw.log.event("warning", message="Cohesion repair broke graph checks; keeping the unrepaired plan.")
        return plan, [], found
    return fixed, list(res.changes), found


# ---------------------------------------------------------------------- diff


def _node_signature(n) -> dict:
    d = n.model_dump()
    return {
        "type": d["type"],
        "text": [f"{line['speaker']}: {line['text']}" for line in d["lines"]],
        "image_action": d["image_action"],
        "targets": sorted([d["next"]] if d["next"] else [o["target"] for o in d["options"]] + ([b["target"] for b in d["open_prompt"]["branches"]] if d["open_prompt"] else [])),
        "options": [o["label"] for o in d["options"]] + ([b["button_label"] + " = " + b["description"] for b in d["open_prompt"]["branches"]] if d["open_prompt"] else []),
        "ending": d["ending"],
        "title": d["title"],
    }


def diff_plans(old: StoryPlan, new: StoryPlan, changes: list[NodeChange] | None = None) -> dict:
    om, nm = old.node_map(), new.node_map()
    reasons: dict[str, list[str]] = {}
    fb: dict[str, list[str]] = {}
    for c in changes or []:
        reasons.setdefault(c.node_id, []).append(c.change_reason)
        fb.setdefault(c.node_id, []).extend(c.feedback_ids)
    nodes = []
    for nid in list(dict.fromkeys(list(om) + list(nm))):
        if nid not in nm:
            nodes.append({"node_id": nid, "status": "removed", "fields": [], "reasons": reasons.get(nid, [])})
            continue
        if nid not in om:
            nodes.append({"node_id": nid, "status": "added", "fields": [], "reasons": reasons.get(nid, []), "feedback_ids": fb.get(nid, [])})
            continue
        a, b = _node_signature(om[nid]), _node_signature(nm[nid])
        fields = [k for k in a if a[k] != b[k]]
        if fields:
            nodes.append({"node_id": nid, "status": "changed", "fields": fields, "reasons": reasons.get(nid, []) or ["Changed to keep the story consistent."], "feedback_ids": fb.get(nid, []), "before": a, "after": b})
    story = []
    for f in ("title", "logline", "lesson"):
        if getattr(old, f) != getattr(new, f):
            story.append({"field": f, "before": getattr(old, f), "after": getattr(new, f)})
    if json.dumps(old.model_dump()["characters"]) != json.dumps(new.model_dump()["characters"]):
        story.append({"field": "characters", "before": [c.name for c in old.characters], "after": [c.name for c in new.characters]})
    if old.style_guide != new.style_guide:
        story.append({"field": "style_guide", "before": old.style_guide.art_style, "after": new.style_guide.art_style})
    return {"nodes": nodes, "story": story, "changed_count": len(nodes)}


def attribution(plan: StoryPlan, brief: Brief, changed_by_feedback: set[str] | None = None, base_sources: dict | None = None) -> dict:
    """Source tag per piece of text/image: parent (brief or feedback), ai, or both."""
    changed_by_feedback = changed_by_feedback or set()
    base_sources = base_sources or {}
    parent_names = {c.name.lower() for c in brief.characters}
    out = {"lesson": "parent", "brief": "parent"}
    for c in plan.characters:
        out[f"character:{c.id}.name"] = "parent" if c.name.lower() in parent_names else "ai"
        out[f"character:{c.id}.visual"] = "ai"
    for n in plan.nodes:
        src = "ai+parent_feedback" if n.id in changed_by_feedback else base_sources.get(f"node:{n.id}", "ai")
        out[f"node:{n.id}"] = src
        if n.image_action:
            out[f"image:{n.id}"] = src
    return out
