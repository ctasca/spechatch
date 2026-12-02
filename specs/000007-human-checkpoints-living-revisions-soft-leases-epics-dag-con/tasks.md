# 000007 — Atomic Tasks

- [x] **T1 — Migration `0003` & SQLModel/Pydantic Models:** Add `migrations/versions/0003_coordination_and_events.py` and update `src/spechatch/incubator/models.py` with `SpecApproval`, `SpecRevision`, lease/DAG/revision columns on `SpecLedgerRow`, and HTTP schemas.
- [x] **T2 — Event Bus & Coordination Routes:** Implement `src/spechatch/incubator/events.py`, `src/spechatch/incubator/routes_coordination.py`, DAG cycle validation in `routes_ledger.py`, and mount routes in `app.py`.
- [x] **T3 — HTTP Client, Offline Draft Sync & CLI Commands:** Add coordination methods to `src/spechatch/client.py`, offline `DRAFT-*` reconciliation in `src/spechatch/specs.py`, and `approve`, `revise`, `claim`, `epic`, `context`, `sync` subcommands in `src/spechatch/cli.py`.
- [x] **T4 — Tests & Verification:** Add migration, API/SSE coordination, and CLI/sync tests; verify `make check`, `spechatch test`, and `spechatch roadmap sync` (and close out `E-0001`).
