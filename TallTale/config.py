"""Configuration: config.yaml, optional settings.local.yaml overrides, secrets from the environment."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent


class TierModels(BaseModel):
    planner: str
    cohesion: str
    brief: str
    interpret: str
    image: str
    image_quality: str = "low"


class Caps(BaseModel):
    max_images_per_story: int = 12
    max_style_previews: int = 3
    max_image_calls_per_story: int = 20
    max_text_calls_per_story: int = 40
    max_cost_per_story_usd: float | None = None
    max_repair_attempts: int = 3
    max_review_rounds: int = 1


class RuntimeCfg(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8765
    timeout_seconds: float = 8
    confidence_threshold: float = 0.6
    child_facing_replies: bool = True
    max_reasks: int = 2
    on_low_confidence: Literal["buttons", "fallback"] = "buttons"


class WebCfg(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8000


class RenpyCfg(BaseModel):
    sdk_path: str | None = None
    screen_width: int = 1920
    screen_height: int = 1080


class ExportCfg(BaseModel):
    max_images_in_pdf: int = 6


class AppConfig(BaseModel):
    language: str = "en"
    provider: Literal["openai", "mock"] = "openai"
    runs_dir: str = "runs"
    active_tier: str = "economy"
    tiers: dict[str, TierModels]
    moderation_model: str = "omni-moderation-latest"
    image_size: str = "1024x1024"
    cost_estimates: dict = Field(default_factory=dict)
    caps: Caps = Field(default_factory=Caps)
    reference_images: bool = False
    runtime: RuntimeCfg = Field(default_factory=RuntimeCfg)
    web: WebCfg = Field(default_factory=WebCfg)
    renpy: RenpyCfg = Field(default_factory=RenpyCfg)
    export: ExportCfg = Field(default_factory=ExportCfg)

    @property
    def models(self) -> TierModels:
        return self.tiers[self.active_tier]

    @property
    def runs_path(self) -> Path:
        p = Path(self.runs_dir)
        return p if p.is_absolute() else ROOT / p

    def text_cost(self, model: str) -> float:
        return float(self.cost_estimates.get("text_call", {}).get(model, 0.0))

    def image_cost(self, quality: str) -> float:
        return float(self.cost_estimates.get("image", {}).get(quality, 0.0))


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def config_path() -> Path:
    return Path(os.environ.get("TALLTALE_CONFIG", ROOT / "config.yaml"))


def local_settings_path() -> Path:
    return config_path().parent / "settings.local.yaml"


def load_config(path: str | Path | None = None, overrides: dict | None = None) -> AppConfig:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:  # pragma: no cover
        pass
    p = Path(path) if path else config_path()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    local = p.parent / "settings.local.yaml"
    if local.exists():
        data = _deep_merge(data, yaml.safe_load(local.read_text(encoding="utf-8")) or {})
    if os.environ.get("TALLTALE_PROVIDER"):
        data["provider"] = os.environ["TALLTALE_PROVIDER"]
    if overrides:
        data = _deep_merge(data, overrides)
    return AppConfig.model_validate(data)


def save_local_settings(changes: dict, path: Path | None = None) -> None:
    """Persist settings chosen in the web overlay. Secrets are never written."""
    p = path or local_settings_path()
    current = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
    merged = _deep_merge(current or {}, changes)
    p.write_text(yaml.safe_dump(merged, sort_keys=False, allow_unicode=True), encoding="utf-8")
