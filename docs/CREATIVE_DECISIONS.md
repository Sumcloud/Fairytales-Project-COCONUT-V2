# Tall-Tales: Creative Decisions

This file records how the co-creative process should feel and work, and who made each decision.
It is updated every time something is settled in a planning conversation.

Attribution key:
- Juliën: decided by Juliën (the project owner).
- Claude: proposed by Claude and accepted by Juliën.
- Together: shaped jointly in discussion.
- Open: not decided yet.

## 1. Vision

| # | Decision | Who | Date |
|---|----------|-----|------|
| V1 | The app is called Tall-Tales. It is a co-creative system where a parent and an LLM build a modern fairytale with a moral lesson, delivered as an interactive Ren'Py visual novel. | Juliën | 2026-12-11 |
| V2 | The parent must feel supported and creatively empowered throughout, not like they are filling in a form for a machine. | Juliën | 2026-12-11 |
| V3 | Target player: a child aged 5 to 7 (in v1, played by an adult tester in that role). | Juliën | 2026-12-11 |

## 2. Creative flow (as given at the start)

1. Parent writes a brief: lesson, universe, interaction rules.
2. LLM plans a branching story (arc and nodes) and generates key visuals.
3. Parent reviews everything in one web form, gives combined feedback in one round, LLM revises the whole story coherently, parent approves or rejects.
4. System generates final scene texts and remaining assets.
5. System compiles the approved story to Ren'Py.
6. Player plays; open prompts take short free text that an LLM maps to a pre-approved branch. Endings carry the moral arc.
7. Parent evaluates the route taken, exports it as a PDF, and the story can be replayed.

Who: Juliën, 2026-12-11. Details below refine or change this flow as we decide things.

## 3. Brief builder

| # | Decision | Who | Date |
|---|----------|-----|------|
| B1 | Not a bland form. Must be interactive and visual, helping the parent visualise and ideate on scenes and storyline. | Juliën | 2026-12-11 |
| B2 | Brief fields: child_age_range, lesson, lesson_nuance, universe, tone, characters (optional), art_style, length, number_of_endings (2-5), allow_sad_endings, open_prompt_share, max_free_text_length, forbidden_themes, parent_notes. | Juliën | 2026-12-11 |
| B3 | Open: how the parent starts (blank page, inspiration cards, conversation with the LLM). | Open | |
| B4 | Open: whether the LLM may suggest content during the brief, and how suggestions are accepted and attributed. | Open | |

## 4. Review and feedback

| # | Decision | Who | Date |
|---|----------|-----|------|
| R1 | Exactly one feedback round. Feedback per node, per image, plus a general comment, submitted once. Revision is a whole-story rewrite in one call. Approve or reject afterwards; reject ends the run. | Juliën | 2026-12-11 |
| R2 | After building, scenes are shown as a node graph. | Juliën | 2026-12-11 |
| R3 | Open: how the graph and the per-node feedback relate visually (graph as navigation, graph as the editor itself, side by side). | Open | |

## 5. Play experience

| # | Decision | Who | Date |
|---|----------|-----|------|
| P1 | Open prompts accept short typed text, with a "show me choices" button always available, because typing is hard at this age. | Juliën | 2026-12-11 |
| P2 | The player never sees raw model output: only pre-approved text or a validated child-facing reply. | Juliën | 2026-12-11 |
| P3 | Endings are tagged lesson_achieved, lesson_partial or lesson_missed, with a gentle explanation for the parent. | Juliën | 2026-12-11 |

## 6. Parent evaluation and export

| # | Decision | Who | Date |
|---|----------|-----|------|
| E1 | Parent evaluates the route taken in a local web app; PDF of that route with the child's own typed answers and selected images. | Juliën | 2026-12-11 |
| E2 | Open: what the parent rates and why (story quality, lesson landing, their own sense of authorship). | Open | |

## 7. Out of scope (v1)

Text-to-speech, voice input, accounts, hosting, mobile or web builds, languages other than English, exporting all paths, more than one review round, real children. (Juliën, 2026-12-11)

## Change log

- 2026-12-11: File created from Juliën's initial build description. Open questions listed.
