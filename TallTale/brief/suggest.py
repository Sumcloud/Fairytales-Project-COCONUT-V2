"""Structured outputs used by the story table (brief builder)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Card(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    text: str


class SuggestionCards(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cards: list[Card]


class StyleInterpretation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    interpretation: str


class StyleInterpretations(BaseModel):
    model_config = ConfigDict(extra="forbid")
    options: list[StyleInterpretation]


PHASES = ["lesson", "nuance", "world", "tone", "characters", "guardrails"]
