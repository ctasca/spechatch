# 000139 — Atomic Tasks

- [x] **T1 — Batch SSE events in `POST /tests/ingest`:** Update `ingest_test_results()` in `src/spechatch/incubator/routes_coordination.py` to batch `spec.regressed` / `spec.recovered` events via `batch_webhook_events()` before publishing to `ProjectEventBus` (strictly after `session.commit()`).
- [x] **T2 — Debounce & coalesce Live Board refreshes:** Update `src/spechatch/incubator/static/board.js` with `scheduleBoardRefresh()`, `150ms` debouncing, in-flight coalescing, and multi-spec pulsing from `parsed.data.spec_ids`.
- [x] **T3 — Unit, UI & concurrency tests (`DEC-0001`):** Add tests in `tests/test_junit_ingest_and_webhooks.py`, `tests/test_board_ui_and_cli.py`, and `tests/test_concurrent_mcp_incubator_simulation.py`.
- [x] **T4 — Verify & ship:** Run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`; bump version to `0.127.0` and sync roadmap.
