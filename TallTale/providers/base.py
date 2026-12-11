"""Provider interfaces. OpenAIProvider is the default; MockProvider runs everything offline."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class ProviderError(RuntimeError):
    pass


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def as_dict(self) -> dict:
        return {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens}


@dataclass
class ModerationResult:
    flagged: bool
    categories: list[str] = field(default_factory=list)


class TextLLM(Protocol):
    def structured(self, *, model: str, system: str, user: str, schema: type[T], timeout: float | None = None) -> tuple[T, Usage]:
        ...


class ImageGen(Protocol):
    def generate(self, *, model: str, prompt: str, size: str, quality: str) -> bytes:
        """Return PNG bytes."""
        ...


class Moderation(Protocol):
    def check_texts(self, texts: list[str], *, model: str) -> list[ModerationResult]:
        ...

    def check_image(self, png: bytes, *, model: str) -> ModerationResult:
        ...


@dataclass
class ProviderBundle:
    name: str
    text: TextLLM
    image: ImageGen
    moderation: Moderation
