# 000116 — Atomic Tasks

- [x] **T1 — SQLModel `SpecLink` & Alembic migration `0012_spec_links.py`:** Add `SpecLink` model in `src/spechatch/incubator/models.py` and cross-DB migration `0012_spec_links.py`.
- [x] **T2 — FastAPI links router & roadmap reconciliation:** Create `src/spechatch/incubator/routes_links.py` (5 endpoints + RBAC + `reconcile_spec_links`), register in `app.py`, wire into `routes_ledger.py` (`roadmap` / `roadmap/bulk`) and `routes_coordination.py` (`context`).
- [x] **T3 — Client & CLI `--remote` / `--local` / auto-sync:** Add link methods to `src/spechatch/client.py`, wire `--remote`/`--local` on `spechatch link add|remove|list` in `src/spechatch/cli.py`, and include `links` in roadmap sync payloads (`cli.py` + `mcp_server.py`).
- [x] **T4 — Docs update:** Document the 5 new Incubator link endpoints in `docs/incubator-setup.md` and regenerate `docs/cli-reference.md`.
- [x] **T5 — Tests & verification:** Add `tests/test_incubator_spec_links.py`, verify migration & MySQL tests, run `spechatch_test_run(remote=True)`, `spechatch verify`, and user-confirmed `make check`.
