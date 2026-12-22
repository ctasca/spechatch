# 000120 — Atomic Tasks

- [x] **T1 — Register 3 core skills in `agents.py` & `config.py`:** Add `spechatch-security`, `spechatch-triage`, and `spechatch-onboard` (`tier="core"`) to `SKILL_CATALOG`, `_render_skill()`, and `AgentsConfig.skills`.
- [x] **T2 — Author 5-locale translations (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`):** Add `skill.spechatch-security.body`, `skill.spechatch-triage.body`, and `skill.spechatch-onboard.body` across all 5 locale catalogs.
- [x] **T3 — Sync repo config, `.gitignore`, and docs:** Update `spechatch.project.yml`, `.gitignore`, run `uv run spechatch agents sync`, and update `docs/` (`43 bundled packs`).
- [x] **T4 — Tests, version bump (`v0.109.0`), and full verification:** Update tests, sync `ROADMAP.md`/`CHANGELOG.md`, run single-pass verification, and pause before committing/merging into `develop`.
