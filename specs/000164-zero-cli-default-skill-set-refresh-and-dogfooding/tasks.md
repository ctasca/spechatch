# 000164 — Atomic Tasks

- [x] **T1 — Update `AgentsConfig.skills` defaults and refresh `spechatch-setup-wizard` across all 5 locales:** Add `spechatch-workspace`, `spechatch-spec-ops`, `spechatch-pull-request`, and `spechatch-lessons` to defaults (demoting `spechatch-sync-cursor` to optional) and update wizard optional skill suggestions.
- [x] **T2 — Dogfood in `spechatch.project.yml`, whitelist in `.gitignore` (`LL-0002`), and sync `.agents/`:** Enable new skills, update `.gitignore`, run `uv run spechatch agents sync`, and refresh global `spechatch-setup-wizard`.
- [x] **T3 — Update tests and verify token budget & quality gates:** Update default-skill test assertions and pass `make lint`, `make typecheck`, `spechatch_test_run`, `spechatch_verify`, and `spechatch doctor --tokens --skip-remote`.
