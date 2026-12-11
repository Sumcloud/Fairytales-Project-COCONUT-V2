"""StoryPlan: the structured story the planner returns and the compiler consumes.

These models are used directly as the OpenAI structured-output schema, so every field is
required (no defaults) and optional values are expressed as `X | None`.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NodeType = Literal["narration", "choice", "open_prompt", "ending"]
EndingTag = Literal["lesson_achieved", "lesson_partial", "lesson_missed"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StyleGuide(Strict):
    art_style: str = Field(description="One paragraph describing the shared visual style")
    palette: list[str] = Field(description="3 to 5 hex colours (#rrggbb) that fit the story, pastel-leaning")
    mood: str


class Character(Strict):
    id: str = Field(description="short snake_case id")
    name: str = Field(description="Name as chosen by the parent, or invented if none given")
    role: str
    personality: str
    visual_description: str = Field(
        description="Fixed visual description, reused verbatim in every image. Never includes the name."
    )


class Location(Strict):
    id: str
    name: str
    visual_description: str = Field(description="Fixed visual description, reused verbatim in every image")


class Line(Strict):
    speaker: str = Field(description="'narrator' or a character id")
    text: str


class ChoiceOption(Strict):
    id: str
    label: str = Field(description="Short button label a 5-7 year old can read")
    target: str


class Branch(Strict):
    id: str
    description: str = Field(description="Plain-language description of what kind of answer leads here")
    button_label: str = Field(description="Button text for the button-choice equivalent")
    target: str


class OpenPrompt(Strict):
    question: str = Field(description="What the child is asked, short and concrete")
    reask_line: str = Field(description="Gentle line used when the answer was unclear, asks again")
    bridge_line: str = Field(description="Neutral line shown after an answer when AI replies are off")
    branches: list[Branch]
    fallback_branch_id: str = Field(description="Branch used when nothing matches")


class Ending(Strict):
    tag: EndingTag
    title: str
    explanation_for_parent: str = Field(description="Short gentle explanation of how this ending relates to the lesson")
    invitation: str = Field(description="Warm closing line inviting the child to try again")


class Node(Strict):
    id: str
    type: NodeType
    title: str = Field(description="2-5 word label for the pinboard")
    location_id: str
    characters_present: list[str]
    lines: list[Line]
    image_action: str | None = Field(description="Scene action for this node's image, or null if no image")
    next: str | None = Field(description="Next node id for narration nodes, otherwise null")
    options: list[ChoiceOption] = Field(description="Options for choice nodes, otherwise empty")
    open_prompt: OpenPrompt | None
    ending: Ending | None


class StoryPlan(Strict):
    title: str
    logline: str
    lesson: str
    language: str
    style_guide: StyleGuide
    characters: list[Character]
    locations: list[Location]
    start_node_id: str
    nodes: list[Node]

    # convenience -------------------------------------------------------
    def node_map(self) -> dict[str, Node]:
        return {n.id: n for n in self.nodes}

    def character_map(self) -> dict[str, Character]:
        return {c.id: c for c in self.characters}

    def location_map(self) -> dict[str, Location]:
        return {loc.id: loc for loc in self.locations}


def outgoing(node: Node) -> list[str]:
    """Every target a node can lead to."""
    if node.type == "narration":
        return [node.next] if node.next else []
    if node.type == "choice":
        return [o.target for o in node.options]
    if node.type == "open_prompt" and node.open_prompt:
        return [b.target for b in node.open_prompt.branches]
    return []


def story_order(plan: StoryPlan) -> list[Node]:
    """Breadth-first order from the start node; unreachable nodes are appended at the end."""
    nm = plan.node_map()
    seen: list[str] = []
    queue = [plan.start_node_id]
    while queue:
        nid = queue.pop(0)
        if nid in seen or nid not in nm:
            continue
        seen.append(nid)
        queue.extend(outgoing(nm[nid]))
    rest = [n.id for n in plan.nodes if n.id not in seen]
    return [nm[i] for i in seen + rest]


class Contradiction(Strict):
    node_ids: list[str]
    kind: Literal["character", "setting", "lesson", "tone", "other"]
    description: str


class CohesionReport(Strict):
    contradictions: list[Contradiction]


class NodeChange(Strict):
    node_id: str
    change_reason: str = Field(description="One line: what changed and why")
    feedback_ids: list[str] = Field(description="Ids of the feedback items this change addresses")


class RevisionResult(Strict):
    plan: StoryPlan
    changes: list[NodeChange]
