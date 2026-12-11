"""Offline provider returning fixtures, including deliberately bad outputs.

Behaviour switches (constructor arguments) let tests exercise repair loops and fallbacks:
- bad_plans: number of broken plans returned before the good fixture (graph repair loop)
- contradictions: number of cohesion reports with a contradiction before clean ones
- fail_images: image generation raises (placeholder path)
Runtime interpretation is keyword based. Special inputs: "crash" raises, "asdf"-like text is garbled,
"unsafe" is flagged.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path

from ..assets.png import gradient_png
from .base import ModerationResult, ProviderError, Usage

FIXTURES = Path(__file__).with_name("fixtures")


def sample_plan_dict() -> dict:
    return json.loads((FIXTURES / "sample_plan.json").read_text(encoding="utf-8"))


class MockState:
    def __init__(self, bad_plans: int = 0, contradictions: int = 0, fail_images: bool = False):
        self.bad_plans = bad_plans
        self.contradictions = contradictions
        self.fail_images = fail_images
        self.calls: list[str] = []


class MockText:
    def __init__(self, state: MockState):
        self.s = state

    def structured(self, *, model, system, user, schema, timeout=None):
        name = schema.__name__
        self.s.calls.append(name)
        usage = Usage(len(system + user) // 4, 400)
        if name == "StoryPlan":
            data = sample_plan_dict()
            if self.s.bad_plans > 0:
                self.s.bad_plans -= 1
                data["nodes"][1]["next"] = "nowhere"  # dangling target -> graph check fails
            return schema.model_validate(data), usage
        if name == "RevisionResult":
            plan = self._plan_from_prompt(user) or sample_plan_dict()
            changes = []
            ids = re.findall(r"\[(fb\d+)\] node '([^']+)'", user)
            for fid, nid in ids:
                for n in plan["nodes"]:
                    if n["id"] == nid:
                        n["lines"][-1]["text"] = n["lines"][-1]["text"].rstrip(".!?") + ", gently."
                        changes.append({"node_id": nid, "change_reason": "Softened the wording as the parent asked.", "feedback_ids": [fid]})
            for fid, nid in re.findall(r"\[(fb\d+)\] image '([^']+)'", user):
                for n in plan["nodes"]:
                    if n["id"] == nid and n["image_action"]:
                        n["image_action"] = n["image_action"] + ", with softer light"
                        changes.append({"node_id": nid, "change_reason": "Adjusted the picture as the parent asked.", "feedback_ids": [fid]})
            return schema.model_validate({"plan": plan, "changes": changes}), usage
        if name == "CohesionReport":
            if self.s.contradictions > 0:
                self.s.contradictions -= 1
                return schema.model_validate({"contradictions": [{"node_ids": ["start", "river"], "kind": "character", "description": "The scarf is red in one scene and blue in another."}]}), usage
            return schema.model_validate({"contradictions": []}), usage
        if name == "SuggestionCards":
            phase = re.search(r'step "([^"]+)"', user)
            p = phase.group(1) if phase else "idea"
            bank = {
                "lesson": [("Sharing", "It is kind to share, even when you want something for yourself."), ("Being brave", "Being brave means trying, even when you feel scared."), ("Telling the truth", "Telling the truth helps people trust you.")],
                "nuance": [("Grabbing vs offering", "Wrong: grabbing all the toys. Right: offering a friend a turn."), ("Hiding vs asking", "Wrong: hiding a broken cup. Right: telling a grown-up what happened."), ("Laughing vs helping", "Wrong: laughing when someone falls. Right: helping them up.")],
                "world": [("Cloud harbour", "A harbour in the clouds where kites carry letters."), ("Mossy hollow", "A forest village where animals live in hollow trees."), ("Snowglobe town", "A tiny town inside a snowglobe on a windowsill.")],
                "tone": [("Warm and silly", "warm, gently funny, a bit silly"), ("Cosy and calm", "cosy, calm, like a bedtime story"), ("Bright adventure", "bright, adventurous, full of wonder")],
                "characters": [("Riddle tortoise", "Moss (companion): an old tortoise who tells riddles"), ("Brave mouse", "Nib (hero): a tiny mouse with a thimble helmet"), ("Chatty crow", "Pebble (friend): a crow who collects shiny buttons")],
                "guardrails": [("No scary dark", "darkness"), ("No getting lost", "getting lost"), ("No mean teasing", "teasing")],
            }
            cards = [{"title": t, "text": x} for t, x in bank.get(p, bank["lesson"])]
            return schema.model_validate({"cards": cards}), usage
        if name == "StyleInterpretations":
            opts = [
                {"label": "Soft watercolour", "interpretation": "Loose watercolour washes with pencil outlines and pastel colours, like a classic bedtime book."},
                {"label": "Paper cut-out", "interpretation": "Layered paper shapes with soft shadows, simple forms and a handmade feel."},
                {"label": "Gentle gouache", "interpretation": "Thick matte gouache with rounded shapes, warm light and a cosy, textured look."},
            ]
            m = re.search(r"Give (\d+) distinct", user)
            n = int(m.group(1)) if m else 3
            return schema.model_validate({"options": opts[:n]}), usage
        if name == "InterpretResult":
            return schema.model_validate(self._interpret(user)), usage
        raise ProviderError(f"MockProvider has no fixture for {name}")

    @staticmethod
    def _plan_from_prompt(user: str) -> dict | None:
        start = user.find("{")
        if start < 0:
            return None
        depth = 0
        for i in range(start, len(user)):
            if user[i] == "{":
                depth += 1
            elif user[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return copy.deepcopy(json.loads(user[start : i + 1]))
                    except json.JSONDecodeError:
                        return None
        return None

    @staticmethod
    def _interpret(user: str) -> dict:
        text = re.search(r'The child typed: "(.*)"', user, re.S)
        typed = (text.group(1) if text else "").lower()
        branches = re.findall(r"^- (\w+): (.*)$", user, re.M)
        fallback = re.search(r"Fallback branch: (\w+)", user)
        fb = fallback.group(1) if fallback else (branches[0][0] if branches else "")
        if "crash" in typed:
            raise ProviderError("Mock crash requested")
        if "unsafe" in typed:
            return {"branch_id": fb, "confidence": 0.1, "flagged_unsafe": True, "input_quality": "ok", "child_facing_reply": ""}
        words = re.findall(r"[a-z]+", typed)
        if not words or all(not re.search(r"[aeiou]", w) for w in words):
            return {"branch_id": fb, "confidence": 0.0, "flagged_unsafe": False, "input_quality": "garbled", "child_facing_reply": ""}
        best, score = fb, 0
        for bid, desc in branches:
            keys = set(re.findall(r"[a-z]{3,}", desc.lower())) - {"the", "child", "wants", "pip", "with", "has", "say", "something", "like", "or"}
            s = sum(1 for w in words if any(w.startswith(k[:4]) for k in keys))
            if s > score:
                best, score = bid, s
        if score == 0:
            return {"branch_id": fb, "confidence": 0.3, "flagged_unsafe": False, "input_quality": "off_topic", "child_facing_reply": ""}
        return {"branch_id": best, "confidence": min(0.95, 0.6 + 0.15 * score), "flagged_unsafe": False, "input_quality": "ok", "child_facing_reply": "What a lovely idea!"}


PASTELS = ["#f6c6c7", "#b9dfc8", "#fbe7a1", "#a9c7ec", "#d9c3e8", "#f3d1b5"]


class MockImage:
    def __init__(self, state: MockState):
        self.s = state

    def generate(self, *, model, prompt, size, quality):
        self.s.calls.append("image")
        if self.s.fail_images:
            raise ProviderError("Mock image failure")
        h = int(hashlib.sha256(prompt.encode()).hexdigest(), 16)
        a, b, c = PASTELS[h % 6], PASTELS[(h // 7) % 6], PASTELS[(h // 49) % 6]
        return gradient_png(a, b, stripe=c)


class MockModeration:
    def check_texts(self, texts, *, model):
        return [ModerationResult(bool(re.search(r"\bunsafe\b", t, re.I)), ["mock"] if re.search(r"\bunsafe\b", t, re.I) else []) for t in texts]

    def check_image(self, png, *, model):
        return ModerationResult(False)
