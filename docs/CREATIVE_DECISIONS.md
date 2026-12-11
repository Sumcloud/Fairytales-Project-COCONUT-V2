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
| V4 | Target parent: millennials and older gen-z, reasonably tech-proficient. The process must not feel arduous. | Juliën | 2026-12-11 |
| V5 | Time budget: about 15 minutes for a parent who wants to really make the story their own (shorter is fine for a quick story). | Juliën | 2026-12-11 |

## 2. Creative flow (as given at the start)

1. Parent writes a brief: lesson, universe, interaction rules.
2. LLM plans a branching story (arc and nodes) and generates key visuals.
3. Parent reviews everything in one web form, gives combined feedback in one round, LLM revises the whole story coherently, parent approves or rejects.
4. System generates final scene texts and remaining assets.
5. System compiles the approved story to Ren'Py.
6. Player plays; open prompts take short free text that an LLM maps to a pre-approved branch. Endings carry the moral arc.
7. Parent evaluates the route taken, exports it as a PDF, and the story can be replayed.

Who: Juliën, 2026-12-11. Details below refine or change this flow as we decide things.

## 2b. Look and feel

| # | Decision | Who | Date |
|---|----------|-----|------|
| L1 | Calm, modern app shell inspired by Notion, easy on the eyes, with pastel colours. The story content (text, images, graph) is the colourful part where attention naturally settles. | Together (Claude proposed calm shell, Juliën added pastels and Notion) | 2026-12-11 |
| L2 | Typography: no cheesy storybook fonts, but not corporate Helvetica either. A friendly, readable humanist typeface. | Juliën | 2026-12-11 |

| L3 | The Ren'Py game should match the story somewhat: its interface colours are derived from the story's own palette (light theme), and it uses the same friendly typeface. | Juliën (match the story), Claude (how) | 2026-12-11 |
| L4 | Typefaces: Nunito Sans for the web app interface, Nunito (slightly rounder) for story text in the app, the game and the storybook PDF. Both are open source (OFL). | Claude | 2026-12-11 |

## 3. Brief builder

| # | Decision | Who | Date |
|---|----------|-----|------|
| B1 | Not a bland form. Must be interactive and visual, helping the parent visualise and ideate on scenes and storyline. | Juliën | 2026-12-11 |
| B2 | Brief fields: child_age_range, lesson, lesson_nuance, universe, tone, characters (optional), art_style, length, number_of_endings (2-5), allow_sad_endings, open_prompt_share, max_free_text_length, forbidden_themes, parent_notes. | Juliën | 2026-12-11 |
| B3 | Phased, guided "story table": one step at a time, not a single canvas (too overwhelming) and not a chat with the LLM (removes parent agency, too many calls). | Together (Claude proposed, Juliën chose) | 2026-12-11 |
| B4 | Each step offers inspiration cards that are generated dynamically from what the parent has already entered, not a fixed list. | Juliën | 2026-12-11 |
| B6 | Phase order: (1) Lesson, with "getting it wrong" and "getting it right" as two columns; (2) World: setting and tone; (3) Characters, optional, with suggested companions; (4) Story shape: length, endings, sad endings, open-prompt share, with a live mini diagram of the branching shape; (5) Guardrails: forbidden themes, notes; (6) Summary story card to confirm. | Claude | 2026-12-11 |
| B7 | An informal progress indicator shows the narrative taking shape as the parent moves through the phases (not a plain "step 3 of 6" bar). | Juliën | 2026-12-11 |
| B8 | Art style preview: 2 to 3 small sample images so the parent picks a style they can see, each with a short text describing how the system interpreted the parent's art-style description. | Together (Claude proposed images, Juliën added the interpretation text) | 2026-12-11 |
| B9 | Character names are chosen by the parent (the story writer), not generated. Names are story text only and are never put into image prompts. | Juliën | 2026-12-11 |
| B10 | The web brief builder is the main path. It saves brief.yaml as the stored format, so the CLI and the UI share the same brief. | Together (Claude proposed, Juliën agreed) | 2026-12-11 |
| B5 | The LLM may suggest content during the brief (lesson ideas, character sketches, etc.). The parent picks, edits or ignores. No special acceptance tracking is needed for brief suggestions. | Juliën | 2026-12-11 |

## 4. Story generation before review

| # | Decision | Who | Date |
|---|----------|-----|------|
| G2 | While generating, the story appears as it arrives on a pinboard: logline first, then characters, then each scene appears as a pin, connected by a red thread that traces the story tree, then images fill in. | Together (Claude proposed progressive reveal, Juliën proposed the pinboard and thread) | 2026-12-11 |
| G1 | No cheap text-only go/no-go checkpoint before images. Images are generated up front so the parent judges text and images together; a fair judgement needs both. Cost is not the main concern here. | Juliën (rejected Claude's checkpoint proposal) | 2026-12-11 |

## 4b. Review and feedback

| # | Decision | Who | Date |
|---|----------|-----|------|
| R1 | Exactly one feedback round. Feedback per node, per image, plus a general comment, submitted once. Revision is a whole-story rewrite in one call. Approve or reject afterwards; reject ends the run. | Juliën | 2026-12-11 |
| R2 | After building, scenes are shown as a node graph. | Juliën | 2026-12-11 |
| R3 | Review layout: the graph (pinboard) is the main view. Clicking a node opens a side panel with its text, options, branches, image and feedback boxes. Nodes with feedback get a visible mark; endings are coloured by lesson outcome. A "read it like a book" toggle walks one path in story order with the graph as a mini-map. | Together (Claude proposed, Juliën chose graph-first) | 2026-12-11 |

| R4 | Quick reaction chips per node and per image ("love this", "too scary", "too long", "simpler words", "change the image") next to the free-text boxes. They feed into the same single revision prompt. | Together (Claude proposed, Juliën agreed) | 2026-12-11 |
| R5 | After revision, the pinboard is shown again: changed pins get a soft highlight and a one-line "what changed and why", linked to the feedback that caused it, so the parent sees their input was heard. Updates happen in place, without reloading the page. Then Approve or Reject. | Together (Claude proposed, Juliën added no full reload) | 2026-12-11 |
| R6 | Reject ends the run as specified, but offers an extra button "start a new story from this brief" so the parent does not redo the brief. | Together (Claude proposed, Juliën agreed) | 2026-12-11 |
| R7 | Settings overlay (top right) contains: model tier (economy, medium, premium), image quality, budget caps, child-facing replies on or off, interpretation confidence threshold, Ren'Py SDK path. | Together (Claude proposed, Juliën agreed) | 2026-12-11 |

| R8 | The parent may approve the first version without using the feedback round. Nothing downstream runs without an explicit approval. | Claude | 2026-12-11 |
| R9 | "Final scene texts": the planner already writes the full scene text, because the parent must review real text, not outlines. Finalising after approval freezes the approved story and retries any image that fell back to a placeholder. | Claude (interpretation of step 4 of the flow) | 2026-12-11 |

## 5. Play experience

| # | Decision | Who | Date |
|---|----------|-----|------|
| P1 | Open prompts accept short typed text, with a "show me choices" button always available, because typing is hard at this age. | Juliën | 2026-12-11 |
| P2 | The player never sees raw model output: only pre-approved text or a validated child-facing reply. | Juliën | 2026-12-11 |
| P4 | Child-facing reply: the LLM may return one short, moderated sentence acknowledging the child's answer. Can be switched off in settings, in which case a pre-approved bridging line from planning is shown. | Together (Claude proposed, Juliën agreed) | 2026-12-11 |
| P5 | Garbled or unrelated input gets no reply. The game gently re-asks the question (pre-approved line). After repeated failures it falls back to the buttons. | Juliën | 2026-12-11 |
| P6 | The "show me choices" button is large and always visible, with no penalty or "wrong" feeling for using it. | Claude | 2026-12-11 |
| P7 | An open prompt shows the last line of story text again, plus extra context when needed, so the child knows what is being asked. | Juliën | 2026-12-11 |
| P8 | Scenes without their own image show the most recent image of the same location, blurred behind the text. | Together (Claude proposed, Juliën agreed) | 2026-12-11 |
| P9 | Every ending, including lesson_missed, closes warmly and invites another try. | Claude | 2026-12-11 |
| P10 | Unlocked-endings gallery across playthroughs (pinboard style, undiscovered endings as empty pins). Juliën doubted Ren'Py could do this; Claude confirmed it can (persistent data plus a custom screen), so it stays in the game. The parent report covers a single playthrough with the decisions highlighted. | Together | 2026-12-11 |
| P3 | Endings are tagged lesson_achieved, lesson_partial or lesson_missed, with a gentle explanation for the parent. | Juliën | 2026-12-11 |

## 6. Parent evaluation and export

| # | Decision | Who | Date |
|---|----------|-----|------|
| E1 | Parent evaluates the route taken in a local web app; PDF of that route with the child's own typed answers and selected images. | Juliën | 2026-12-11 |
| E2 | Evaluation page shows the pinboard with the child's route lit up along the red thread. Per open prompt: the child's words, where the story sent them, and a "did the story understand them?" yes/no. | Together (Claude proposed, Juliën agreed) | 2026-12-11 |
| E3 | Ratings from 1 to 5: did the lesson land; did the child enjoy it; does this feel like my story (authorship and empowerment); were the images consistent. Plus a free-text reflection. | Together | 2026-12-11 |
| E4 | Two separate exports: (a) a storybook keepsake PDF of the route, nice enough to stand on its own; (b) a concise, somewhat formal parent report (ending type, gentle explanation, the child's answers and interpretation, ratings). | Together (Claude proposed keepsake plus appendix, Juliën split it into two) | 2026-12-11 |
| E5 | Keep costs down for exports: the PDFs reuse images already generated; no new image or text generation for the export, apart from moderation of the player's text. | Juliën (cost), Claude (how) | 2026-12-11 |

| E6 | Storybook layout: landscape picture-book pages, cover with title, logline and first picture, then each visited scene with its picture beside the text, the child's typed words as "You said: ...", and the ending with its invitation. | Claude | 2026-12-11 |

## 7. Out of scope (v1)

Text-to-speech, voice input, accounts, hosting, mobile or web builds, languages other than English, exporting all paths, more than one review round, real children. (Juliën, 2026-12-11)

## Change log

- 2026-12-11: File created from Juliën's initial build description. Open questions listed.
- 2026-12-11: Planning closed by Juliën ("we can get to building"). Build decisions added: L3, L4, R8, R9, E6.
- 2026-12-11: Round 4 settled: feedback chips, in-place revision view, reject with "new story from this brief", settings overlay contents, brief.yaml as stored format.
- 2026-12-11: Round 3 settled: child-facing reply, garbled input, open prompt layout, blurred backgrounds, endings gallery, evaluation page and ratings, two PDF exports.
- 2026-12-11: Round 2 settled: look and feel, brief phase order, art style preview, pinboard generation view, graph-first review, parent-chosen names.
- 2026-12-11: Round 1 settled: parent persona, 15-minute budget, phased brief with dynamic inspiration cards, LLM suggestions allowed, no pre-image checkpoint.
