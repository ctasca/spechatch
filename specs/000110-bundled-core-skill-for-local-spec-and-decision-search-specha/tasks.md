# 000110 — Atomic Tasks

- [x] **T1 — Register Core Skill & Locales (`agents.py`, `config.py`, `locales/*.json`):** Add `spechatch-search` to `SKILL_CATALOG`, `render_skill`, `AgentsConfig.skills`, and all 5 locale JSON files (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`).
- [x] **T2 — Sync Repo Skill & Docs (`spechatch.project.yml`, `.agents/skills/spechatch-search/SKILL.md`, `README.md`, `docs/ai-agents-and-mcp.md`):** Enable and sync `spechatch-search` in this repo and update core skill docs.
- [x] **T3 — Add Tests (`tests/test_agent_catalog.py`):** Verify core registration, default inclusion, all 5 locales, and skill sync (AC-1..AC-4).
- [x] **T4 — Verify & Sync:** Run `spechatch_verify`, sync `specs/ROADMAP.md`, bump minor version via `spechatch_version`, and run `make check` (after confirmation).
