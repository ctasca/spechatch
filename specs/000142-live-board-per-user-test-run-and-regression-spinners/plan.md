# 000142 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/incubator/active_runs.py`** (new module):
  - `ActiveTestRun` Pydantic model and thread-safe `ActiveTestRunRegistry` with `start()`, `finish()`, `list_active()`, `clear()`, and singleton `get_active_test_run_registry()`.
- **`src/spechatch/incubator/models.py`**:
  - Add `StartTestRunRequest`, `FinishTestRunRequest`, `ActiveTestRunView`, and optional `run_id: str | None = None` on `IngestTestsRequest`.
- **`src/spechatch/incubator/routes_coordination.py`**:
  - Add `POST /tests/start` and `POST /tests/finish`.
  - Update `POST /tests/ingest` to clear matching active run(s) after `session.commit()` and emit `tests.finished` if any run was cleared.
- **`src/spechatch/incubator/routes_board.py`**:
  - Add `active_test_runs: list[ActiveTestRunView]` to `BoardDataResponse` populated from `get_active_test_run_registry().list_active(project.slug)`.
- **`src/spechatch/client.py`, `src/spechatch/cli.py`, `src/spechatch/mcp_server.py`**:
  - Add best-effort `start_test_run()` and `finish_test_run()` methods on `IncubatorClient` (and pass optional `run_id` in `ingest_tests()`).
  - Wrap test execution in `_cmd_test_run()` and `SpechatchMCPToolset.test_run()` with best-effort start/finish lifecycle.
- **`src/spechatch/incubator/static/board.js` & `board.css`**:
  - Subscribe to `tests.started` and `tests.finished` in `connectSse()`.
  - Render per-user active run spinner pills in the header with live 1-second elapsed timer, distinct `.sh-run-pill--standard` and `.sh-run-pill--regression` classes, `@keyframes sh-spin`, and inline `.sh-card-testing` spinning badge on regressed cards targeted by an active regression run.

## 2. Data Contracts & Dependencies

- Zero new external dependencies, env vars, DB tables, or MCP tools.
- Additive-only fields on `IngestTestsRequest` (`run_id: str | None = None`) and `BoardDataResponse` (`active_test_runs: list[ActiveTestRunView] = []`).

## 3. Test Strategy

- **`tests/test_junit_ingest_and_webhooks.py`**: Test `POST /tests/start` (`standard` & auto `regression`), `GET /board/data` `active_test_runs`, auto-clear on `POST /tests/ingest`, explicit `POST /tests/finish`, multi-user isolation, and TTL auto-expiry.
- **`tests/test_board_ui_and_cli.py`**: Verify `board.js` and `board.css` contain `tests.started`, `tests.finished`, `active_test_runs`, `sh-run-pill`, `sh-run-pill--regression`, `sh-card-testing`, and `sh-spin`.
- **`tests/test_concurrent_mcp_incubator_simulation.py` (`DEC-0001`)**: Verify concurrent multi-developer `tests/start` → `board/data` → `tests/ingest` / `tests/finish` lifecycle without actor clobbering across all 4 CI databases.
