# Notes for coding agents

- Read docs/CREATIVE_DECISIONS.md and docs/ARCHITECTURE.md first. Update them whenever a decision is made with the project owner, with who decided what.
- Never put prompt text in Python. Add or change prompts in TallTale/prompts/prompts.yaml and bump the entry's version.
- Never let a model write .rpy or a complete image prompt. The compiler and assets/images.py build those deterministically.
- Every provider call goes through gateway.Gateway (caps, cost, logging). Do not call providers directly.
- Model names, prices, limits and ports are config values (config.yaml). Do not hard-code them.
- No hard-coded user-facing English in logic: web strings are in review_app/ui_strings.json, game strings in compiler/ui_strings.json.
- Run `pytest` (offline, mock provider) before committing. `TallTale demo` runs the whole pipeline offline.
- The repository is private and work is committed straight to main.
