# 000142 — Atomic Tasks

- [x] **T1 — Active test run registry & Incubator endpoints:** Create `src/spechatch/incubator/active_runs.py`, add request/view models in `models.py`, wire `POST /tests/start`, `POST /tests/finish`, and `POST /tests/ingest` auto-clear in `routes_coordination.py`, and expose `active_test_runs` in `routes_board.py`.
- [x] **T2 — Client, CLI & MCP lifecycle hooks:** Add best-effort `start_test_run()` / `finish_test_run()` in `src/spechatch/client.py` and wrap `_cmd_test_run()` (`cli.py`) and `test_run()` (`mcp_server.py`).
- [x] **T3 — Live Board spinner UI:** Update `src/spechatch/incubator/static/board.js` and `board.css` with per-user header spinner pills (`standard` & `regression`), live elapsed timer, inline card regression spinner badge, and `tests.started`/`tests.finished` SSE listeners.
- [x] **T4 — Unit, UI & concurrency tests (`DEC-0001`):** Add tests in `tests/test_junit_ingest_and_webhooks.py`, `tests/test_board_ui_and_cli.py`, and `tests/test_concurrent_mcp_incubator_simulation.py`; verify all quality gates.
