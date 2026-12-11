from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class InterpretResult(BaseModel):
    """Structured output of the runtime interpretation call."""

    model_config = ConfigDict(extra="forbid")
    branch_id: str
    confidence: float
    flagged_unsafe: bool
    input_quality: Literal["ok", "garbled", "off_topic"]
    child_facing_reply: str


class InterpretRequest(BaseModel):
    play_id: str
    node_id: str
    text: str = Field(max_length=500)
    attempt: int = 1


class InterpretResponse(BaseModel):
    """What the game receives. `action` tells the game what to do next."""

    action: Literal["branch", "reask", "buttons"]
    branch_id: str | None = None
    reply: str = ""
    confidence: float = 0.0
    fallback_used: bool = False
    reason: str = ""


class PlayEvent(BaseModel):
    play_id: str
    event: Literal["start", "node", "choice", "open_answer", "ending", "switch_to_buttons"]
    node_id: str | None = None
    data: dict = Field(default_factory=dict)
