# 000158 — Atomic Tasks

- [x] **T1 — Add `spechatch-setup-wizard` to `SKILL_CATALOG` & locales:** Register `spechatch-setup-wizard` in `src/spechatch/agents.py` (`SKILL_CATALOG` + `render_skill`) and add `"skill.spechatch-setup-wizard.body"` to all 5 locale files (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`).
- [x] **T2 — Implement global user skill installation (`--global`):** Add `GLOBAL_SKILL_TARGETS`, `resolve_global_skill_roots()`, and `install_global_skills()` in `src/spechatch/agents.py`, and wire `--global`, `--ide`, `--target-dir`, `--force`, `--dry-run` in `src/spechatch/cli/_common.py` and `src/spechatch/cli/agents.py`.
- [x] **T3 — Tests, docs & verification:** Regenerate `docs/cli-reference.md`, write `tests/test_setup_wizard_skill.py`, and pass `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
