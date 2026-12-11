"""Loads TallTale/prompts/prompts.yaml: the single home of every prompt and prompt fragment.

Python code refers to prompts by id only. Each render returns the text plus id, version and a
hash, which are written to the run log so every output can be traced to its exact prompt.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml
from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel

PROMPTS_FILE = Path(__file__).with_name("prompts.yaml")


class PromptEntry(BaseModel):
    version: int
    purpose: str
    role: str
    template: str


@dataclass(frozen=True)
class RenderedPrompt:
    id: str
    version: int
    text: str

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()[:16]

    def meta(self) -> dict:
        return {"prompt_id": self.id, "prompt_version": self.version, "prompt_hash": self.hash}


class PromptRegistry:
    def __init__(self, path: Path = PROMPTS_FILE, language: str = "en"):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.language = language
        self.entries = {k: PromptEntry.model_validate(v) for k, v in raw["prompts"].items()}
        self.env = Environment(undefined=StrictUndefined, autoescape=False, trim_blocks=True, lstrip_blocks=True)
        self._compiled = {k: self.env.from_string(e.template) for k, e in self.entries.items()}

    def _resolve(self, pid: str) -> str:
        # per-language variants: "<id>.<lang>" wins over "<id>" when present
        localized = f"{pid}.{self.language}"
        if localized in self.entries:
            return localized
        if pid not in self.entries:
            raise KeyError(f"Unknown prompt id '{pid}' (not in {PROMPTS_FILE.name})")
        return pid

    def render(self, pid: str, **variables) -> RenderedPrompt:
        key = self._resolve(pid)
        text = self._compiled[key].render(**variables).strip()
        return RenderedPrompt(id=key, version=self.entries[key].version, text=text)


@lru_cache(maxsize=4)
def get_registry(language: str = "en") -> PromptRegistry:
    return PromptRegistry(language=language)
