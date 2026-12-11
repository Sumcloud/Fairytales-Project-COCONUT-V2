"""The parent's brief. Stored as brief.yaml; shared by the web brief builder and the CLI."""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator


class BriefError(ValueError):
    """Readable error for an incomplete or invalid brief."""


class BriefCharacter(BaseModel):
    name: str = Field(min_length=1, max_length=40, description="Chosen by the parent")
    description: str = Field(min_length=1, description="Who they are and what they look like")
    role: str = Field(default="companion", description="hero, companion, mentor, troublemaker ...")


class Brief(BaseModel):
    language: str = "en"
    child_age_range: str = "5-7"
    lesson: str = Field(min_length=3, description="One sentence: what should the child take away?")
    lesson_nuance: str = Field(min_length=3, description="What getting it wrong and getting it right look like")
    universe: str = Field(min_length=3, description="The setting / world")
    tone: str = Field(min_length=2)
    characters: list[BriefCharacter] = Field(default_factory=list)
    art_style: str = Field(min_length=2)
    length: int = Field(default=10, ge=4, le=30, description="Number of scenes")
    number_of_endings: int = Field(default=3, ge=2, le=5)
    allow_sad_endings: bool = False
    open_prompt_share: float = Field(default=0.3, ge=0.0, le=1.0)
    max_free_text_length: int = Field(default=60, ge=10, le=200)
    forbidden_themes: list[str] = Field(default_factory=list)
    parent_notes: str = ""
    chosen_style_preview: str | None = Field(default=None, description="Art style interpretation the parent picked")

    @field_validator("lesson")
    @classmethod
    def one_sentence(cls, v: str) -> str:
        v = v.strip()
        if v.count(".") + v.count("!") + v.count("?") > 2:
            raise ValueError("keep the lesson to one sentence")
        return v

    @model_validator(mode="after")
    def endings_fit_length(self) -> "Brief":
        if self.number_of_endings * 2 > self.length + 2:
            raise ValueError(
                f"{self.number_of_endings} endings need a longer story: use at least "
                f"{self.number_of_endings * 2 - 2} scenes"
            )
        return self


FIELD_HINTS = {
    "lesson": "the lesson, in one sentence",
    "lesson_nuance": "what wrong and right behaviour look like",
    "universe": "the world the story takes place in",
    "tone": "the tone (for example: warm and silly)",
    "art_style": "the art style",
}


def _readable(err: ValidationError) -> str:
    lines = ["The brief is not complete yet:"]
    for e in err.errors():
        field = ".".join(str(x) for x in e["loc"]) or "brief"
        hint = FIELD_HINTS.get(field, field.replace("_", " "))
        if e["type"] == "missing":
            lines.append(f"- Missing: {hint} ({field}).")
        else:
            lines.append(f"- {hint} ({field}): {e['msg']}.")
    return "\n".join(lines)


def parse_brief(data: dict) -> Brief:
    try:
        return Brief.model_validate(data or {})
    except ValidationError as e:
        raise BriefError(_readable(e)) from None


def load_brief(path: str | Path) -> Brief:
    p = Path(path)
    if not p.exists():
        raise BriefError(f"Brief file not found: {p}")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise BriefError(f"The brief file is not valid YAML: {e}") from None
    if not isinstance(data, dict):
        raise BriefError("The brief file must contain fields such as lesson, universe and tone.")
    return parse_brief(data)


def dump_brief(brief: Brief, path: str | Path) -> None:
    Path(path).write_text(
        yaml.safe_dump(brief.model_dump(mode="json"), sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
