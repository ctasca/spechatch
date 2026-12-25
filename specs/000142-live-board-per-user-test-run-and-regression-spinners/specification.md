---
id: '000142'
kind: spec
title: Live Board Per-User Test Run and Regression Spinners
status: done
version: 0.130.0
created: 2026-12-25 10:42
updated: '2026-12-25 10:49'
tests:
  required: true
  paths:
    - tests/test_junit_ingest_and_webhooks.py
    - tests/test_board_ui_and_cli.py
    - tests/test_concurrent_mcp_incubator_simulation.py
---

# 000142 — Live Board Per-User Test Run and Regression Spinners

## 1. Intent & Problem

When developers or AI agents run `spechatch test run` or `spechatch_test_run` (often taking 60–90+ seconds for a full suite), the Live Spec Board currently gives no real-time indication that tests are in flight — updates only appear after `POST /tests/ingest` finishes at the very end. Likewise, when someone is re-running tests to clear regressed specs, teammates watching the Live Board cannot see that a regression check is already underway or who triggered it.

Adding an ephemeral, TTL-guarded active test-run registry with `tests.started` / `tests.finished` SSE events and per-user spinner pills (visually distinguishing standard test runs from regression runs, plus inline card spinners on targeted regressed specs) gives teams real-time visibility without ever leaving stuck "zombie" spinners behind.

## 2. Scope & Non-Goals

### In Scope
- **Ephemeral TTL Active Test Run Registry (`src/spechatch/incubator/active_runs.py`):**
  - Thread-safe in-memory `ActiveTestRunRegistry` (`get_active_test_run_registry()`) storing `ActiveTestRun` records (`run_id`, `project_slug`, `actor`, `runner`, `branch`, `commit_sha`, `mode: Literal["standard", "regression"]`, `target_spec_ids`, `started_at`, `expires_at`) with automatic TTL expiry (default `600s`, configurable `10..3600s`).
- **Incubator Endpoints (`src/spechatch/incubator/routes_coordination.py` & `routes_board.py`):**
  - `POST /api/spechatch/v1/projects/{slug}/tests/start`: registers an active test run for the authenticated principal (`min_role="developer"`). When `mode="auto"` (default), automatically sets `mode="regression"` and populates `target_spec_ids` with the project's currently `regressed` spec IDs if any exist; otherwise `mode="standard"`. Publishes `tests.started` on `ProjectEventBus`.
  - `POST /api/spechatch/v1/projects/{slug}/tests/finish`: clears the matching active run by `run_id` (or `(actor, runner, branch)`) and publishes `tests.finished` on `ProjectEventBus`.
  - `POST /api/spechatch/v1/projects/{slug}/tests/ingest`: accepts optional `run_id: str | None = None` on `IngestTestsRequest` and automatically clears matching active run(s) after `session.commit()`, publishing `tests.finished` when cleared.
  - `GET /api/spechatch/v1/projects/{slug}/board/data`: includes `active_test_runs: list[BoardActiveTestRunView]` in `BoardDataResponse`.
- **Client, CLI & MCP Wiring (`src/spechatch/client.py`, `src/spechatch/cli.py`, `src/spechatch/mcp_server.py`):**
  - Best-effort `IncubatorClient.start_test_run(...)` and `finish_test_run(...)` (short timeout `<= 2.0s`, fail-silent when offline so local test execution is never blocked or slowed).
  - `_cmd_test_run()` and `SpechatchMCPToolset.test_run()` emit `start_test_run()` before spawning runners, pass `run_id` into `ingest_tests()`, and call `finish_test_run()` in a `finally` block if ingest does not execute.
- **Live Board UI (`src/spechatch/incubator/static/board.js` & `board.css`):**
  - Subscribe to `tests.started` and `tests.finished` in `connectSse()`.
  - Render per-user active test-run spinner pills in the board header showing an animated CSS spinner, `@actor`, runner/branch, live elapsed seconds timer, and distinct styling for `standard` (cyan/indigo) vs `regression` (amber/red) runs.
  - Render an inline spinning indicator badge on Kanban spec cards whose ID is in an active `regression` run's `target_spec_ids` (or `health === "regressed"` during an active regression run).
- **Automated & Concurrency Tests (`DEC-0001`):**
  - Endpoint lifecycle, auto-regression detection, `tests/ingest` auto-clear, and TTL expiry tests in `tests/test_junit_ingest_and_webhooks.py`.
  - Board data schema & `board.js`/`board.css` spinner token tests in `tests/test_board_ui_and_cli.py`.
  - Multi-developer concurrent `tests/start` → `board/data` → `tests/ingest` / `tests/finish` coverage in `tests/test_concurrent_mcp_incubator_simulation.py` (`DEC-0001`).

### Out of Scope
- Persisting ephemeral in-flight test runs in SQL tables / Alembic migrations.
- Streaming live pytest stdout/logs over SSE.
- Adding new MCP tools or parameters (preserves 11 `full` / 5 `core` surface budget).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project in Incubator, **WHEN** a developer calls `POST /api/spechatch/v1/projects/{slug}/tests/start` with `mode="auto"`, **THEN** Incubator registers an active run keyed by `run_id` and `actor`, automatically classifies `mode="regression"` (with regressed `target_spec_ids`) when regressed specs exist or `mode="standard"` otherwise, publishes `tests.started` on `ProjectEventBus`, and returns the active run in `GET /api/spechatch/v1/projects/{slug}/board/data` (`active_test_runs`).
- [x] **AC-2:** **GIVEN** one or more active test runs in `ActiveTestRunRegistry`, **WHEN** `POST /tests/ingest` (with matching `run_id` or actor/branch), `POST /tests/finish`, or TTL expiry (`expires_at <= now`) occurs, **THEN** the matching active run is removed from `active_test_runs` (without removing other users' concurrent active runs), `tests.finished` is published on explicit finish/ingest clear, and expired runs never remain stuck on the board.
- [x] **AC-3:** **GIVEN** `spechatch test run` or `spechatch_test_run` executing with remote/auto-sync enabled, **WHEN** the runner starts and either completes ingest or fails/aborts before ingest, **THEN** `start_test_run` is called best-effort before running and cleared via `ingest_tests(run_id=...)` or `finish_test_run(run_id=...)` in `finally`; when Incubator is offline or unreachable, test execution still succeeds cleanly with zero error impact.
- [x] **AC-4:** **GIVEN** the Live Spec Board (`board.js` + `board.css`), **WHEN** `active_test_runs` contains active `standard` and/or `regression` runs, **THEN** the header renders a dedicated per-user spinner pill per active run (with animated spinner, `@actor`, runner/branch, live elapsed timer, and distinct `standard` vs `regression` styling), regressed spec cards targeted by an active regression run display an inline spinning badge, and `connectSse()` refreshes on `tests.started` and `tests.finished`.
- [x] **AC-5:** **GIVEN** multiple developers running concurrent `POST /tests/start`, `GET /board/data`, and `POST /tests/ingest` / `POST /tests/finish` calls under `tests/test_concurrent_mcp_incubator_simulation.py` (`DEC-0001`), **WHEN** runs overlap across actors, **THEN** each actor's active test run is tracked independently without clobbering other actors, and `active_test_runs` drains cleanly to empty once all runs finish.

## 4. Edge Cases, Empty States & Error Handling

- **Zero active runs:** `GET /board/data` returns `active_test_runs: []` and the board header renders no spinner strip (zero layout shift).
- **Orphaned / crashed client:** If a developer's machine disconnects before `tests/ingest` or `tests/finish`, `ActiveTestRunRegistry.list_active()` prunes the entry once `expires_at <= now`.
- **Offline Incubator during `spechatch test run`:** Best-effort `start_test_run` / `finish_test_run` swallow `IncubatorClientError` silently so local test runs remain 100% offline-safe.
- **Same user running two runners (e.g. `pytest` + `vitest`):** Unique `run_id` allows both runs to coexist and clear independently.

## 5. Clarifications / Open Questions

- None. All contracts align with existing `ProjectEventBus`, `BoardDataResponse`, and `IngestTestsRequest` models.
