# Tasks — 000074: Incubator Decision Ledger, Atomic Counters, Auto-Sync & Webhooks

- [x] **T-1:** Add `DecisionLedgerRow` to `src/spechatch/incubator/models.py` and create reversible Alembic migration `0010_decisions_ledger.py`.
- [x] **T-2:** Add `decision.created`, `decision.superseded`, `decision.deprecated` webhook formatting to `src/spechatch/incubator/notifier.py`.
- [x] **T-3:** Implement `POST /decisions/allocate`, `POST /decisions/sync`, `GET /decisions` in `routes_ledger.py` and enrich `GET /context` in `routes_coordination.py`.
- [x] **T-4:** Add `IncubatorClient` methods (`allocate_decision_id`, `sync_decisions`, `list_decisions`) and wire piggybacked auto-sync into `cli.py` (`decisions`, `sync`, `roadmap sync`) and `mcp_server.py` (`spechatch_context`, 0 new MCP tools).
- [x] **T-5:** Add comprehensive tests in `tests/test_incubator_decisions.py` covering `AC-1`–`AC-5` and regenerate `docs/cli-reference.md`.
- [x] **T-6:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
