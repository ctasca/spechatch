---
id: '000127'
kind: spec
title: Multi-Developer Concurrent MCP, Incubator, and Live Board Simulation
status: done
version: 0.116.0
created: 2026-12-23 10:46
updated: '2026-12-23 11:33'
tests:
  required: true
  files:
    - tests/test_concurrent_mcp_incubator_simulation.py
---

# 000127 — Multi-Developer Concurrent MCP, Incubator, and Live Board Simulation

## 1. Intent & Problem

`spechatch` is designed for human + AI agent teams collaborating through a shared Multi-Project Incubator Server backed by SQLite (WAL), PostgreSQL/Neon, or MySQL/MariaDB. Today, concurrency is only tested for raw `POST /ids` calls via FastAPI's in-process `TestClient` against SQLite (`tests/test_incubator_ledger.py`), while MySQL is only checked via offline DDL compilation (`tests/test_mysql_support.py`) and PostgreSQL is not exercised live in CI.

Without an end-to-end multi-developer simulation hitting a live HTTP Incubator over real MCP stdio sessions, subtle production concurrency defects — SQLite `database is locked` errors under burst writes, MySQL InnoDB deadlocks or `REPEATABLE READ` visibility quirks, PostgreSQL pool exhaustion, soft-lease races, concurrent `spechatch_test_run` / `spechatch_roadmap_sync` collisions, and Live Spec Board SSE fan-out or shutdown hangs — can escape into releases.

This spec introduces an automated, deterministic **5-developer concurrent MCP, Incubator, and Live Spec Board simulation suite** parametrized across **SQLite, PostgreSQL, and MySQL**, plus a dedicated parallel CI job running all three database backends.

## 2. Scope & Non-Goals

### In Scope
- Ephemeral live HTTP Incubator (`uvicorn` on a random free `127.0.0.1` port) with `SPECHATCH_AUTH_ENABLED=true` and fresh Alembic migrations per backend.
- Automated fixture provisioning of **5 distinct developer users** (`dev-1` … `dev-5`) with personal `developer` API keys, **1 viewer user** (`board-viewer`) with a Live Spec Board session cookie, and **5 isolated temporary Git repositories** under `tmp_path` configured with `SPECHATCH_INCUBATOR_AUTO_SYNC=true` and a fast JUnit-producing test runner.
- **5 concurrent real MCP stdio sessions** (`spechatch mcp` via `mcp.client.stdio`) synchronized with `asyncio.Barrier(5)` exercising the full MCP tool surface (`spechatch_doctor`, `spechatch_context`, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_verify`, `spechatch_spec_lifecycle`, `spechatch_epic`, `spechatch_test_run`, `spechatch_roadmap_sync`, `spechatch_security`, `spechatch_version`).
- A **6th concurrent Board viewer client** consuming the Live Spec Board SSE stream (`GET /api/spechatch/v1/projects/{slug}/events`) and polling `GET /api/spechatch/v1/projects/{slug}/board/data` during and after the 5-developer burst.
- Multi-backend parametrization (`sqlite` always run in `make test`; `postgres` and `mysql` run automatically when `INCUBATOR_TEST_POSTGRES_URL` / `INCUBATOR_TEST_MYSQL_URL` are provided and skipped cleanly offline).
- Dedicated parallel Linux CI job (`incubator-concurrency`) in `.github/workflows/ci.yml` with ephemeral `postgres:16` and `mysql:8` `services:` containers.
- Fixing any Incubator, database locking, retry, or MCP concurrency defects uncovered by the simulation across SQLite, PostgreSQL, or MySQL.

### Out of Scope
- Headless browser (Playwright/Selenium) DOM rendering tests for the Board UI (already covered by `tests/test_board_ui_and_cli.py`).
- External cloud Neon/RDS provisioning or long-lived staging databases (all test DBs are ephemeral).
- Adding new MCP tools (strictly preserves the 11-tool `full` / 5-tool `core` MCP surface budget).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** an ephemeral live Incubator server started with `SPECHATCH_AUTH_ENABLED=true`, **WHEN** the simulation fixture initializes 5 developer accounts (`dev-1` … `dev-5`), 1 Board viewer account, and 5 isolated temporary Git repositories under `tmp_path`, **THEN** all 5 developers authenticate via distinct API keys and no files or state in the user's real workspace or default Incubator are modified.
- [x] **AC-2:** **GIVEN** 5 concurrent `spechatch mcp` stdio client sessions synchronized at an `asyncio.Barrier(5)` with `SPECHATCH_INCUBATOR_AUTO_SYNC=true`, **WHEN** all 5 developers simultaneously invoke `spechatch_new_spec`, **THEN** all 5 calls succeed with zero HTTP 5xx or database lock errors and allocate 5 strictly unique, monotonic spec IDs in the Incubator ledger.
- [x] **AC-3:** **GIVEN** the 5 allocated specs in their isolated repositories, **WHEN** all 5 concurrent MCP sessions execute the full SDD lifecycle (`spechatch_doctor`, `spechatch_context`, `spechatch_clarify`, `spechatch_verify`, `spechatch_spec_lifecycle`, `spechatch_epic`, `spechatch_test_run`, `spechatch_roadmap_sync`, `spechatch_security`, `spechatch_version`) in parallel, **THEN** every tool completes without unhandled server errors, and all 5 JUnit test runs are recorded and attributed to the exact matching spec IDs and developer actors in the Incubator.
- [x] **AC-4:** **GIVEN** a shared unleased spec in the project, **WHEN** all 5 concurrent developers race at a barrier to claim the lease via `spechatch_spec_lifecycle(action="claim")`, **THEN** exactly 1 developer acquires the lease and the remaining 4 receive deterministic lease-conflict responses without HTTP 5xx errors or corrupt lease state.
- [x] **AC-5:** **GIVEN** a 6th concurrent client authenticated via `POST /api/spechatch/v1/projects/{slug}/board/session` and `GET /ui/projects/{slug}/board/redeem` holding an open SSE stream (`GET /api/spechatch/v1/projects/{slug}/events`) and querying `GET /api/spechatch/v1/projects/{slug}/board/data`, **WHEN** the 5-developer concurrent burst runs and finishes, **THEN** the SSE stream receives live mutation events without dropping or deadlocking, the final Board data snapshot reflects all 5 specs and their passing test health accurately, and the Incubator shuts down cleanly with the SSE client attached.
- [x] **AC-6:** **GIVEN** the simulation test suite parametrized across `sqlite`, `postgres`, and `mysql`, **WHEN** `make test` runs offline without external DB URLs, **THEN** the `sqlite` simulation passes and `postgres`/`mysql` cases skip cleanly; **WHEN** `INCUBATOR_TEST_POSTGRES_URL` and/or `INCUBATOR_TEST_MYSQL_URL` are provided, **THEN** the full 5-developer simulation runs and passes against those live database engines as well.
- [x] **AC-7:** **GIVEN** `.github/workflows/ci.yml`, **WHEN** CI runs on pull requests or pushes to `develop`/`main`, **THEN** a dedicated parallel `incubator-concurrency` job boots ephemeral `postgres:16` and `mysql:8` service containers and executes the full 5-developer concurrent simulation across SQLite, PostgreSQL, and MySQL.
- [x] **AC-8:** **GIVEN** `docker-compose.test.yml` and the `make test-incubator-concurrency` target in `Makefile`, **WHEN** a developer runs `make test-incubator-concurrency` locally with Docker available, **THEN** ephemeral `postgres:16-alpine` (`127.0.0.1:15432`) and `mysql:8.4` (`127.0.0.1:13306`) containers start, the full 5-developer simulation passes against SQLite, PostgreSQL, and MySQL, and all containers/volumes are torn down cleanly (`down -v`) on exit.
- [x] **AC-9:** **GIVEN** `mariadb:11.4` configured in `docker-compose.test.yml` (`127.0.0.1:13307`), `Makefile`, and `.github/workflows/ci.yml` using the `mariadb://` URL scheme (`INCUBATOR_TEST_MARIADB_URL`), **WHEN** `make test-incubator-concurrency` or CI `incubator-concurrency` runs, **THEN** the full 5-developer concurrent MCP, Incubator, and Live Board simulation also passes live against MariaDB 11.4 (skipping cleanly when unset offline).
- [x] **AC-10:** **GIVEN** all 5 concurrent developers running `spechatch_roadmap_sync(remote=True)` from isolated branches containing only their own newly allocated spec, **WHEN** all 5 simultaneously invoke `spechatch_verify(mode="verify", check_roadmap=True)` (Wave 5) and one developer introduces an unsynced local spec mutation before re-syncing, **THEN** all 5 branches initially report zero roadmap drift, the unsynced mutation is deterministically flagged as `roadmap_drift` without affecting sibling developers, and the Incubator ledger preserves all 5 developers' specs, statuses, leases, and test health without cross-branch clobbering.
- [x] **AC-11:** **GIVEN** simulated developer repositories covering both strict verify flags ON (`dev-1`–`dev-3`: `verify.live_spec_drift: true`, `verify.strict_scope: true`, `verify.lint_tests: true` with declared `scope:` globs and non-vacuous tests) and OFF (`dev-4`–`dev-5`: all three flags `false`), **WHEN** all 5 developers run `spechatch_verify(mode="verify", staged=True, check_roadmap=True)` concurrently while `dev-2` (strict ON) and `dev-4` (strict OFF) each stage an out-of-scope file, **THEN** all in-scope verifications pass, `dev-2` fails strictly with `spec_scope_creep` (and recovers on unstaging), while `dev-4` passes with zero errors (confirming disabled flags do not block) across all 4 database backends.

## 4. Edge Cases, Empty States & Error Handling

- **SQLite WAL lock contention:** Under 5 simultaneous writers, SQLite may briefly contend on the single-writer lock; database configuration (`busy_timeout` / `PRAGMA journal_mode=WAL`) and retry handling must prevent `OperationalError: database is locked` failures.
- **MySQL InnoDB deadlocks / isolation:** Concurrent `SELECT ... FOR UPDATE` counter/lease updates under InnoDB `REPEATABLE READ` must not fail with uncaught deadlock (`Error 1213`) or stale snapshot reads.
- **Port & process teardown:** Every spawned `uvicorn` server and `spechatch mcp` stdio subprocess must be terminated cleanly in `try / finally` blocks even when an assertion fails, leaving no orphan processes or leaked ports.
- **Missing optional DB URLs:** Unset or empty `INCUBATOR_TEST_POSTGRES_URL` / `INCUBATOR_TEST_MYSQL_URL` must trigger a clean `pytest.skip(...)` rather than failing offline `make test`.
- **Windows / macOS / Linux compatibility:** All repo paths inside the simulation fixture use POSIX normalization and `sys.executable` for the fast dummy JUnit test runner so the SQLite simulation works cross-platform.

## 5. Clarifications / Open Questions

- None. All design choices (5 concurrent MCP stdio clients, 6th Board API + SSE viewer, ephemeral SQLite + optional Postgres/MySQL URLs, parallel CI job with `postgres:16` and `mysql:8` services) are resolved.
