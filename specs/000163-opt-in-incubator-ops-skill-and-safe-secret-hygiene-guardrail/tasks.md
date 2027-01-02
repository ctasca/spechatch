# 000163 — Atomic Tasks

- [ ] **T1 — Register opt-in `spechatch-incubator-ops` in `src/spechatch/agents.py`:** Add `CatalogEntry` (`tier="core"`, opt-in) and wire localized rendering.
- [ ] **T2 — Author `skill.spechatch-incubator-ops.body` and enhance `rule.security-hygiene.body` across all 5 locales:** Add/update both keys in `en-US`, `it-IT`, `es-ES`, `fr-FR`, and `de-DE` with 100% placeholder parity.
- [ ] **T3 — Add 5-locale regression tests and pass quality gates:** Update `tests/test_agent_catalog.py` and pass `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
