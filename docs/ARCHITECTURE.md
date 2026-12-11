# Tall-Tales: Architectural Decisions

Technical decisions and their rationale. Updated whenever something is settled.
Same attribution key as CREATIVE_DECISIONS.md (Juliën, Claude, Together, Open).

## 1. Stack (Juliën, 2026-12-11)

- Python 3.11+, pydantic v2, FastAPI with Jinja2 and plain HTML forms (no JS framework), official OpenAI Python SDK, reportlab for PDF, pytest.
- Ren'Py 8.x SDK as a standalone tool; path in config. The LLM never writes .rpy. A deterministic compiler turns approved JSON into a Ren'Py project.
- Provider abstraction: TextLLM, ImageGen, Moderation. OpenAIProvider default, MockProvider for offline runs and tests (including deliberately bad outputs).
- Config: config.yaml plus environment variables for secrets; .env.example committed, keys never committed.
- Language kept in brief and config; no hard-coded English strings in logic; story content stays out of code.

## 2. Components (Juliën, 2026-12-11)

brief, planner, review_app, evaluation_app, assets, compiler, runtime_service, export, providers, logging. Plus templates/, tests/, scripts/, examples/, README.md, AGENTS.md.
Every CLI action (plan, serve, build, play, export, demo) must also be possible from the web UI.

## 3. Hard rules (Juliën, 2026-12-11)

- Endings: 2 to 5, enforced in schema and graph checks.
- Graph checks in code: no unreachable nodes, no dead ends, every path ends, every target exists, avoid loops. Repair loop max 3 attempts.
- Image prompts composed deterministically: style block + character blocks + location block + scene action.
- Caps: max_images_per_story (default 12), max_text_calls_per_story, optional cost estimates. Stop cleanly at a cap.
- Runtime: POST /interpret on 127.0.0.1 (default port 8765), renpy.fetch from script flow only, 8 s default timeout, any failure falls back to buttons. API key never in the game.
- Answers saved in three places (route_log in store, JSONL service log, JSON backup at ending). Rollback must not duplicate entries.
- Moderation on player text and all generated text and images. PDF escapes player text for reportlab markup.
- Structured JSONL instrumentation with source tags (parent, ai, player); scripts/export_csv.py.

## 4. Model tiers

Model names and prices are config values, never hard-coded. The tiers below are a starting proposal (Claude, 2026-12-11), based on the OpenAI pricing page as read on 2026-12-11: https://developers.openai.com/api/docs/pricing . Prices must be re-checked before implementation; the pricing page gives image costs as tokens only, so per-image cost needs the calculator in the image generation guide.

Text prices are per 1M tokens (input / output), standard tier.

| Role | Economy | Medium | Premium |
|------|---------|--------|---------|
| Story planner and revision | gpt-6.1-terra ($0.50 / $2.50) | gpt-6.1-sol ($1.00 / $5.00) | gpt-6.2-sol ($1.00 / $5.00, newer) |
| Cohesion check | gpt-6-luna ($0.05 / $0.25) | gpt-6.1-terra | gpt-6.1-sol |
| Runtime interpretation (latency matters) | gpt-6-luna | gpt-6-luna | gpt-6.1-terra |
| Brief suggestions (if adopted) | gpt-6-luna | gpt-6-luna | gpt-6.1-terra |
| Images | gpt-image-2.5-flare, low quality | gpt-image-2.6-flare, medium quality | gpt-image-2.6-sunburst, high quality |
| Moderation | OpenAI moderation endpoint (verify current model name and price) | same | same |

Notes:
- The large "astra" models ($4-10 input) are deliberately excluded because of the small budget.
- Which image variant (flare vs sunburst) is cheaper is not stated on the pricing page; to be verified in the image guide before building.
- Images will dominate cost. 12 images per story is the default cap.

## 5. Open architectural questions

- Whether light vanilla JavaScript is allowed (for the node graph and interactive brief builder) while keeping "no JS framework".
- Whether the brief builder writes YAML as its output (YAML stays the canonical format) or replaces it.

## Change log

- 2026-12-11: File created from Juliën's initial build description; model tiers proposed by Claude.
