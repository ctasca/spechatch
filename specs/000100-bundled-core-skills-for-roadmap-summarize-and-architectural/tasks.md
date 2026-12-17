# 000100 — Atomic Tasks

- [x] **T1 — Register `spechatch-roadmap-summarize` and `spechatch-decisions` as core skills (`src/spechatch/agents.py`, `src/spechatch/config.py`):** Add both `CatalogEntry` items (`tier="core"`), wire them into `render_skill()`, and add them to `AgentsConfig.skills` defaults.
- [x] **T2 — Add localized skill bodies across all 5 locales (`src/spechatch/locales/*.json`):** Author `skill.spechatch-roadmap-summarize.body` and `skill.spechatch-decisions.body` in `en-US`, `it-IT`, `de-DE`, `es-ES`, and `fr-FR`.
- [x] **T3 — Sync workspace skills (`spechatch.project.yml`, `.agents/skills/`):** Add both skills to `spechatch.project.yml` and run `uv run spechatch agents sync`.
- [x] **T4 — Update and add tests (`tests/test_agent_catalog.py`, any affected default-count tests) and verify quality gates:** Cover `AC-1` through `AC-5` and run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
