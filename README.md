# Tall-Tales

Tall-Tales is a co-creative tool in which a parent and an LLM make a modern fairytale with a moral lesson, and turn it into an interactive Ren'Py visual novel for a child aged 5 to 7.

The parent writes the brief, reviews the whole story with its pictures, gives one round of feedback and approves it. The system then builds the game. During play the child can type short answers, which are mapped to branches the parent approved. Afterwards the parent evaluates the route the child took and exports a storybook and a short report.

Design decisions, and who made them, are recorded in [docs/CREATIVE_DECISIONS.md](docs/CREATIVE_DECISIONS.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Setup (Windows, Python 3.11+)

```powershell
cd "C:\Code\TallTales - Project COCONUT V2\Fairytales-Project-COCONUT-V2"
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env      # then put your OPENAI_API_KEY in .env
```

Tell Tall-Tales where the Ren'Py SDK is. Either open the settings overlay in the web app (top right), or create `settings.local.yaml` next to `config.yaml`:

```yaml
renpy:
  sdk_path: C:\Code\RenPy\renpy-8.5.3-sdk
```

`settings.local.yaml` and `.env` are git-ignored. Never commit API keys.

## Using it

Start the web app and open http://127.0.0.1:8000:

```powershell
TallTale serve
```

1. Start a new story. The story table walks you through the lesson, the world (with an art style preview), characters, the story's shape and guardrails. "Inspire me" offers ideas built on what you already wrote.
2. The story appears on a pinboard as it is written: scenes are pins, joined by a red thread.
3. Click a pin to read the scene and leave notes or quick reactions on the text and the picture. Add a general comment and send your feedback once. The whole story is revised in one go, then checked for consistency. Changed pins are highlighted with a one-line "what changed and why".
4. Approve or reject. Rejecting ends the run; you can start a new story from the same brief.
5. Build the game, then Play. The game opens in Ren'Py. The local service on 127.0.0.1:8765 interprets typed answers; the API key never goes into the game.
6. After play, open the evaluation page from the story page, rate the story, and export the storybook PDF and the parent report PDF.

Every step is also available from the command line:

```text
TallTale plan brief.yaml          plan a story and paint its pictures (then review it in the web app)
TallTale serve                    web app: story table, review, evaluation, settings
TallTale build <run_id>           compile the approved story to Ren'Py and run `renpy lint`
TallTale play <run_id>            start the local service, create a play id, launch Ren'Py
TallTale export <run_id> <play_id>  storybook and parent report PDFs
TallTale demo                     the whole pipeline offline with the mock provider
```

Global options: `--provider mock|openai`, `--tier economy|medium|premium|custom`, `--config path`.

A commented brief template is in [templates/brief.yaml](templates/brief.yaml).

## Models and cost

Model names, image size and quality, and all limits are in [config.yaml](config.yaml); nothing is hard-coded. Three presets plus Custom:

| Tier | Text | Images | Rough cost per story |
|------|------|--------|----------------------|
| Economy | gpt-5.4-mini | gpt-image-2, low | $0.15 to $0.30 |
| Medium | gpt-5.4 for planning, gpt-5.4-mini for the rest | gpt-image-2, medium | $1.00 to $1.50 |
| Premium | gpt-5.4 for planning and the consistency check | gpt-image-2, high | $3.50 to $5.00 |

These are estimates (12 images, 3 style previews, a few repainted pictures, about 30 text calls). Real usage is logged per call. Check current prices at https://openai.com/api/pricing/ .

Hard caps stop a story cleanly with a clear message: images in a story (12), generated images including repaints (20), text calls (40), style previews (3) and an optional cost cap.

## What to expect, honestly

- Visual consistency is a goal, not a guarantee. Every picture is composed from the same style block and the same fixed character and location descriptions, which helps, but the image model can still change a scarf colour or a face between scenes. Some inconsistency is normal.
- The optional reference images (`reference_images: true`) are generated and stored, but are not yet passed into scene generation by the OpenAI provider.
- If the network or the service is down during play, the game falls back to buttons. It never shows raw model output to the child.
- The mock provider always returns the same sample story, whatever the brief says. It exists for offline runs and tests.

## Where things are

```text
TallTale/
  brief/            brief schema (pydantic), readable errors
  planner/          StoryPlan schema, graph checks, planning, revision, cohesion check, diff
  prompts/          prompts.yaml: every prompt sent to a model, with versions
  providers/        TextLLM, ImageGen, Moderation interfaces; OpenAI and Mock providers
  gateway.py        all provider calls: caps, cost estimates, logging
  assets/           image prompt composition, cache, placeholder, fonts
  review_app/       web app (FastAPI, Jinja2, plain JavaScript)
  evaluation_app/   evaluation routes
  compiler/         deterministic Ren'Py compiler and runtime template
  runtime_service/  POST /interpret and the play launcher
  export/           route reconstruction, storybook and report PDFs
  logging/          JSONL logs
templates/          brief.yaml template
examples/           sample brief and a generated sample story
scripts/            export_csv.py
tests/              pytest
```

Each story lives in `runs/<run_id>/`: the brief, every plan version, feedback, diffs, images, the Ren'Py project, plays, and `log.jsonl` with every prompt, model, parameters and token counts.

## Logs and evaluation data

`python scripts/export_csv.py runs exports_csv` writes CSV files for runs, provider calls, artefact versions, feedback and changes, attribution (parent, ai, player), play events, interpretations and ratings.

## Tests

```powershell
pytest
```

The tests run fully offline with the mock provider, including deliberately broken plans, contradictions, failing images, garbled and unsafe answers, and caps.
