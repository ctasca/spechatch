# 000058 — Tasks

- [x] **T1:** Fix `allocate_id()` prefix/pad sync and add `POST /projects/{slug}/reconcile` in `src/spechatch/incubator/routes_ledger.py`.
- [x] **T2:** Add `IncubatorClient.reconcile()` in `src/spechatch/client.py` and wire `--prune` into `src/spechatch/cli.py`, `src/spechatch/mcp_server.py`, and `src/spechatch/manpage.py`.
- [x] **T3:** Update `README.md`, regenerate `docs/cli-reference.md`, and add tests in `tests/test_incubator_ledger.py` + `tests/test_cli_coordination_and_sync.py`.
