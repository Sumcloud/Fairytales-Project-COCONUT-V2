"""All provider calls go through the Gateway: it renders prompts from the central prompt file,
enforces hard caps, estimates cost and logs every call (prompt id/version/hash, model, parameters,
token or call counts) for reproducibility."""
from __future__ import annotations

import threading
import time
from typing import TypeVar

from pydantic import BaseModel

from .config import AppConfig
from .logging import JsonlLogger
from .prompts import RenderedPrompt, get_registry
from .providers import ModerationResult, ProviderBundle, ProviderError

T = TypeVar("T", bound=BaseModel)


class CapReached(RuntimeError):
    """A hard cap was hit. The message is shown to the parent as is."""


class Gateway:
    def __init__(self, cfg: AppConfig, providers: ProviderBundle, log: JsonlLogger, budget_store=None):
        self.cfg = cfg
        self.p = providers
        self.log = log
        self.prompts = get_registry(cfg.language)
        self._store = budget_store  # object with read_json/write_json (a Run) or None
        self._lock = threading.Lock()
        self.budget = (budget_store.read_json("budget.json") if budget_store else None) or {
            "text_calls": 0, "images": 0, "style_previews": 0, "est_cost_usd": 0.0,
        }

    # ------------------------------------------------------------------ budget
    def _save_budget(self):
        if self._store is not None:
            self._store.write_json("budget.json", self.budget)

    def _charge(self, kind: str, cost: float):
        caps = self.cfg.caps
        with self._lock:
            if kind == "text" and self.budget["text_calls"] >= caps.max_text_calls_per_story:
                raise CapReached(f"The story reached its limit of {caps.max_text_calls_per_story} text calls (max_text_calls_per_story). Raise it in settings to continue.")
            if kind == "image" and self.budget["images"] >= caps.max_image_calls_per_story:
                raise CapReached(f"The story reached its limit of {caps.max_image_calls_per_story} generated images (max_image_calls_per_story), including regenerations. Raise it in settings to continue.")
            if kind == "preview" and self.budget["style_previews"] >= caps.max_style_previews:
                raise CapReached(f"The art style preview limit of {caps.max_style_previews} images was reached.")
            cap = caps.max_cost_per_story_usd
            if cap is not None and self.budget["est_cost_usd"] + cost > cap:
                raise CapReached(f"The estimated cost would pass the story limit of ${cap:.2f} (max_cost_per_story_usd).")
            key = {"text": "text_calls", "image": "images", "preview": "style_previews"}[kind]
            self.budget[key] += 1
            self.budget["est_cost_usd"] = round(self.budget["est_cost_usd"] + cost, 4)
            self._save_budget()

    # ------------------------------------------------------------------ text
    def structured(
        self,
        role: str,
        system_id: str,
        user_id: str,
        schema: type[T],
        *,
        system_vars: dict | None = None,
        user_vars: dict | None = None,
        extra_user: RenderedPrompt | None = None,
        timeout: float | None = None,
        count_towards_cap: bool = True,
    ) -> T:
        model = getattr(self.cfg.models, role)
        sys_p = self.prompts.render(system_id, **(system_vars or {}))
        usr_p = extra_user or self.prompts.render(user_id, **(user_vars or {}))
        if count_towards_cap:
            self._charge("text", self.cfg.text_cost(model))
        t0 = time.monotonic()
        try:
            result, usage = self.p.text.structured(model=model, system=sys_p.text, user=usr_p.text, schema=schema, timeout=timeout)
            ok, err = True, None
        except ProviderError as e:
            ok, err, result, usage = False, str(e), None, None
        self.log.event(
            "provider_call",
            kind="text",
            provider=self.p.name,
            role=role,
            model=model,
            params={"schema": schema.__name__, "timeout": timeout},
            system=sys_p.meta(),
            user=usr_p.meta(),
            system_text=sys_p.text,
            user_text=usr_p.text,
            usage=usage.as_dict() if usage else None,
            est_cost_usd=self.cfg.text_cost(model),
            duration_s=round(time.monotonic() - t0, 3),
            ok=ok,
            error=err,
        )
        if not ok:
            raise ProviderError(err)
        return result  # type: ignore[return-value]

    def render(self, pid: str, **vars) -> RenderedPrompt:
        return self.prompts.render(pid, **vars)

    # ------------------------------------------------------------------ images
    def image(self, prompt: RenderedPrompt, *, quality: str | None = None, kind: str = "image", node_id: str | None = None) -> bytes:
        model = self.cfg.models.image
        q = quality or self.cfg.models.image_quality
        self._charge(kind, self.cfg.image_cost(q))
        t0 = time.monotonic()
        try:
            png = self.p.image.generate(model=model, prompt=prompt.text, size=self.cfg.image_size, quality=q)
            ok, err = True, None
        except ProviderError as e:
            png, ok, err = None, False, str(e)
        self.log.event(
            "provider_call", kind=kind, provider=self.p.name, role="image", model=model,
            params={"size": self.cfg.image_size, "quality": q}, prompt=prompt.meta(), prompt_text=prompt.text,
            node_id=node_id, usage={"images": 1}, est_cost_usd=self.cfg.image_cost(q),
            duration_s=round(time.monotonic() - t0, 3), ok=ok, error=err,
        )
        if not ok:
            raise ProviderError(err)
        return png  # type: ignore[return-value]

    # ------------------------------------------------------------------ moderation
    def moderate_texts(self, items: list[tuple[str, str]], source: str) -> list[dict]:
        """items: (where, text). Returns flagged entries. Moderation failure is logged and treated as not flagged
        for generated text, but callers handling player text must treat errors as flagged."""
        if not items:
            return []
        try:
            results = self.p.moderation.check_texts([t for _, t in items], model=self.cfg.moderation_model)
        except ProviderError as e:
            self.log.event("moderation", source=source, ok=False, error=str(e), count=len(items))
            raise
        flagged = [{"where": w, "text": t, "categories": r.categories} for (w, t), r in zip(items, results) if r.flagged]
        self.log.event("moderation", source=source, ok=True, count=len(items), flagged=flagged, model=self.cfg.moderation_model)
        return flagged

    def moderate_image(self, png: bytes, where: str) -> ModerationResult:
        try:
            r = self.p.moderation.check_image(png, model=self.cfg.moderation_model)
        except ProviderError as e:
            self.log.event("moderation", source="ai_image", where=where, ok=False, error=str(e))
            return ModerationResult(False, ["moderation_unavailable"])
        self.log.event("moderation", source="ai_image", where=where, ok=True, flagged=r.flagged, categories=r.categories)
        return r
