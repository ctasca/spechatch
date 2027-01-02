# 000162 — Atomic Tasks

- [x] **T1 — Register `spechatch-workspace` & `spechatch-spec-ops` and add `spechatch-core` reflexes in `src/spechatch/agents.py`:** Add both `CatalogEntry` entries, wire localized rendering, and add `resolve`/`revalidate` reflexes to `_render_rule_incubator_lifecycle`.
- [x] **T2 — Author `skill.spechatch-workspace.body` and `skill.spechatch-spec-ops.body` across all 5 locales:** Add localized bodies to `en-US`, `it-IT`, `es-ES`, `fr-FR`, and `de-DE` with 100% placeholder parity and zero hardcoded branch/path names.
- [x] **T3 — Add 5-locale regression tests and pass quality gates:** Update `tests/test_agent_catalog.py`, resync `.agents/rules/spechatch-incubator-lifecycle.md`, and pass `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
