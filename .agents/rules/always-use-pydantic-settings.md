---
trigger: model_decision
description: "When reading or adding SPECHATCH_* environment variables, use SpechatchSettings (get_settings() in src/spechatch/settings.py) and keep .env.example and docs/project-config-reference.md in sync."
---

Repo-specific typed configuration rules for `spechatch` (extends `spechatch-typed-config.md`):

## Rules:
- Never read `SPECHATCH_*` environment variables directly using `os.environ` or `os.getenv`.
- Define any new environment variables as typed fields in `SpechatchSettings` (`src/spechatch/settings.py`) and read them via `get_settings()`.
- Keep `.env.example` and `docs/project-config-reference.md` in sync whenever introducing or renaming `SPECHATCH_*` environment variables.
