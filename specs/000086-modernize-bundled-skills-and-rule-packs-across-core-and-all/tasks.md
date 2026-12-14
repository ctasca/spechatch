# 000086 — Atomic Tasks

- [x] **T1 — Update core renderers in `src/spechatch/agents.py`:** Modernize `_render_skill_sync_cursor`, `_render_rule_release`, and `_render_rule_spec_first` (compiler awareness, no `uv run`, language-agnostic manifests + `spechatch_version`, decisions reference, and `specs/` path normalization).
- [x] **T2 — Update 5 methodology skills across all 5 locales:** Update `spechatch-architecture-design`, `spechatch-security-review`, `spechatch-code-review`, `spechatch-bug-triage`, and `spechatch-semver` in `en-US.json`, `de-DE.json`, `es-ES.json`, `fr-FR.json`, and `it-IT.json`.
- [x] **T3 — Sync managed agent packs in this repo:** Run `spechatch skills sync` and `spechatch rules sync` to update local `.agents/` files.
- [x] **T4 — Add & update regression tests:** Update `tests/test_agents_sync.py`, `tests/test_agent_catalog.py`, and `tests/test_i18n.py` to cover all 8 upgrades across all 5 locales.
- [x] **T5 — Finalize, verify & sync Incubator:** Mark `000086` `done`, bump version `0.77.3` → `0.78.0`, run MCP `spechatch_roadmap_sync` & `spechatch_test_run`, run `make check` and `spechatch verify`, and merge into local `develop`.
