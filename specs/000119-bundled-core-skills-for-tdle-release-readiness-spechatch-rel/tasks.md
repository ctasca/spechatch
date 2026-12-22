# 000119 — Atomic Tasks

- [x] **T1 — Register core skills in `agents.py` & `config.py`:** Add `spechatch-release` and `spechatch-review` (`tier="core"`) to `SKILL_CATALOG`, `_render_skill()`, and `AgentsConfig.skills`.
- [x] **T2 — Author 5-locale translations (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`):** Add `skill.spechatch-release.body` and `skill.spechatch-review.body` to all 5 locale JSON files.
- [x] **T3 — Sync repo config, `.gitignore`, and docs:** Update `spechatch.project.yml`, `.gitignore`, run `uv run spechatch agents sync`, and update `docs/ai-agents-and-mcp.md`, `docs/truth-driven-lifecycle-engineering.md`, and `README.md`.
- [x] **T4 — Tests & full verification:** Update `tests/test_agents_sync.py`, `tests/test_agent_catalog.py`, `tests/test_i18n.py`, and `tests/test_readme_docs.py`; run single-pass lint, typecheck, strict verify, and `spechatch_test_run`.
