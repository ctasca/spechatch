# 000138 — Atomic Tasks

- [x] **T1 — Register `spechatch-checkpoint` in catalog and default config:** Update `SKILL_CATALOG` and `render_skill()` in `src/spechatch/agents.py` (including path placeholders) and add `"spechatch-checkpoint"` to `AgentsConfig.skills` in `src/spechatch/config.py`.
- [x] **T2 — Add 5-locale templates:** Add `skill.spechatch-checkpoint.body` to `en-US.json`, `es-ES.json`, `it-IT.json`, `fr-FR.json`, and `de-DE.json` under `src/spechatch/locales/`.
- [x] **T3 — Dogfood and document:** Add `spechatch-checkpoint` to `spechatch.project.yml`, run `uv run spechatch agents sync` to generate `.agents/skills/spechatch-checkpoint/SKILL.md`, and update `docs/ai-agents-and-mcp.md`.
- [x] **T4 — Tests & verification:** Update `tests/test_agent_catalog.py` with full AC-1..AC-4 coverage; run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
