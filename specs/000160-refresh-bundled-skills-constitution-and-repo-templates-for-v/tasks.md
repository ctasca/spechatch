# 000160 — Atomic Tasks

- [x] **T1 — Update repo-local Markdown & env files (P1/P3):** Fix `.env.example` (`11 tools`), update `specs/constitution.md`, `AGENTS.md`, and `.agents/rules/always-bump-version-before-commit.md`.
- [x] **T2 — Update `src/spechatch/agents.py` & all 5 locale bundles (P1/P2):** Refresh `_render_skill_sdd`, `_render_rule_incubator_lifecycle`, `constitution.header`, `blueprint.body`, and the 6 localized skills (`review`, `release`, `onboard`, `triage`, `pull-request`, `setup-wizard`) across `en-US`, `it-IT`, `es-ES`, `fr-FR`, and `de-DE`.
- [x] **T3 — Resync `.agents/`, add regression assertions & verify gates:** Run `uv run spechatch agents sync`, add assertions to `tests/test_agent_catalog.py`, and pass `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
