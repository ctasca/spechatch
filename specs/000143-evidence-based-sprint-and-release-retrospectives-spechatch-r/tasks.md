# 000143 — Atomic Tasks

- [x] **T1 — Implement retrospective engine (`src/spechatch/retro.py`):** Build typed Pydantic models, `build_retro_report()`, `render_retro_markdown()`, and `render_retro_text()`.
- [x] **T2 — Wire `spechatch retro` CLI command:** Register parser flags and implement `_cmd_retro()` in `src/spechatch/cli.py`.
- [x] **T3 — Bundle localized `spechatch-retro` core skill:** Register in `src/spechatch/agents.py`, add 5-locale bodies, dogfood in `spechatch.project.yml` & `.gitignore`, and sync `.agents/skills/spechatch-retro/SKILL.md`.
- [x] **T4 — Tests & verification:** Add `tests/test_retro.py` and update `tests/test_agent_catalog.py`; run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
