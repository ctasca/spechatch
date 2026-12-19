---
trigger: always_on
---

Always use `pydantic-settings` (`SpechatchSettings` via `get_settings()` in `spechatch.settings`) to read and manage environment variables.

## Rules:
- Never read `SPECHATCH_*` environment variables directly using `os.environ` or `os.getenv`.
- Define any new environment variables as typed fields in `SpechatchSettings` (`src/spechatch/settings.py`).
- Access configuration values using `get_settings()` throughout the codebase.
- Keep `.env.example` and `docs/project-config-reference.md` in sync whenever introducing new environment variables.

