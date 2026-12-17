# 000101 — Atomic Tasks

- [x] **T1 — Register `spechatch-hatch` (`tier="methodology"`) in `src/spechatch/agents.py`:** Add `CatalogEntry` to `SKILL_CATALOG` without adding it to `AgentsConfig.skills` core defaults.
- [x] **T2 — Add localized `skill.spechatch-hatch.body` across all 5 locales (`src/spechatch/locales/*.json`):** Author brownfield onboarding workflow in `en-US`, `it-IT`, `de-DE`, `es-ES`, and `fr-FR` using verified `spechatch hatch` and `spechatch clarify` flags.
- [x] **T3 — Update and add tests (`tests/test_agent_catalog.py`) and verify quality gates:** Cover `AC-1` through `AC-4` and run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
