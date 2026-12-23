# 000127 — Technical Plan

## 1. Architecture & Modules

### 1.1. Simulation Test Suite (`tests/test_concurrent_mcp_incubator_simulation.py`)
A self-contained, deterministic async integration suite structured into clean helpers:
1. **Ephemeral Live Incubator Server Fixture:**
   - Binds an ephemeral free port on `127.0.0.1` and launches `uvicorn.Server` in a background thread serving `create_app(run_startup=True)` against the parametrized database backend (`sqlite`, `postgres`, `mysql`).
   - Runs Alembic migrations (`run_migrations("head", database_url=...)`) on a fresh isolated database/schema per test run, with `SPECHATCH_AUTH_ENABLED=true` and a bootstrap admin key.
   - Polls `/health` until ready and guarantees clean `server.should_exit = True` + thread join + `clear_engine_cache()` on teardown.
2. **Multi-Developer & Temp Repo Provisioning Fixture:**
   - Calls the live Incubator admin REST API to create project `simproj`, 5 users (`dev-1` … `dev-5`) as `developer` members with personal `human` API keys, and 1 user (`board-viewer`) as a `viewer` member with a Board session cookie (`POST /api/spechatch/v1/projects/simproj/board/session` → `GET /ui/projects/simproj/board/redeem`).
   - Scaffolds 5 isolated Git repositories under `tmp_path / f"dev-{i}"` containing `spechatch.project.yml` (pointing to `simproj` with a fast `sys.executable`-based JUnit writer runner), `specs/constitution.md`, `pyproject.toml`, `README.md`, and an initial git commit on `feature/dev-{i}` so every MCP tool operates cleanly in isolation.
3. **Concurrent MCP Stdio Client Orchestrator:**
   - Spawns 5 concurrent `mcp.client.stdio.stdio_client` + `ClientSession` instances running `sys.executable -m spechatch.cli mcp` (avoiding nested `uv` lock contention while executing in the active venv) with per-developer `cwd`, `SPECHATCH_URL`, `SPECHATCH_API_KEY`, `SPECHATCH_AUTHOR=dev-{i}`, and `SPECHATCH_INCUBATOR_AUTO_SYNC=true`.
   - Coordinates all 5 workers using `asyncio.Barrier(5)` across distinct contention waves:
     - **Wave 1 (Readiness & Context):** `spechatch_doctor` + `spechatch_context(remote=True)`.
     - **Wave 2 (Atomic Spec Creation Burst):** Simultaneous `spechatch_new_spec` → asserts 5 unique, monotonic IDs.
     - **Wave 3 (Lease Race):** Simultaneous `spechatch_spec_lifecycle(action="claim")` on a pre-seeded shared spec → asserts exactly 1 winner and 4 clean conflicts.
     - **Wave 4 (Full SDD Toolset & Concurrent Test Ingestion):** Simultaneous `spechatch_clarify`, `spechatch_verify`, `spechatch_spec_lifecycle(action="transition", status="in_progress")`, `spechatch_epic(action="next")`, `spechatch_test_run`, `spechatch_roadmap_sync`, `spechatch_security`, and `spechatch_version`.
4. **6th Concurrent Client — Live Spec Board API & SSE Watcher:**
   - Runs concurrently alongside Waves 1–4 using `httpx.AsyncClient` with the redeemed `BoardSession` cookie.
   - Keeps an open SSE stream on `GET /api/spechatch/v1/projects/simproj/events`, collects incoming event types/payloads, and periodically polls `GET /api/spechatch/v1/projects/simproj/board/data`.
   - After Wave 4 completes, asserts that SSE received live events (`spec.created` / `roadmap.updated` / `test.recorded` / `lease.claimed`), Board snapshot totals match all 5 specs + passing test health, and server shutdown completes promptly even while the SSE stream is open.

### 1.2. Database Concurrency Hardening (if uncovered during testing)
- Inspect and, if needed, harden `src/spechatch/incubator/database.py` (e.g., SQLite `PRAGMA busy_timeout=30000`, `PRAGMA synchronous=NORMAL`, connection pool settings for Postgres/MySQL) and `src/spechatch/incubator/routes_ledger.py` / `routes_coordination.py` (bounded retry on transient SQLite lock or MySQL deadlock `1213`).
- Any changes remain strictly backward-compatible and preserve the read-only SQLite health ping guardrail in `specs/constitution.md`.

### 1.3. CI Pipeline Integration (`.github/workflows/ci.yml`)
- Add a parallel Linux job `incubator-concurrency` (`ubuntu-latest`, Python `3.12`) with:
  - `services.postgres` (`postgres:16-alpine`) with healthcheck.
  - `services.mysql` (`mysql:8.4` or `mysql:8.0`) with healthcheck.
  - Runs `uv run --all-extras pytest tests/test_concurrent_mcp_incubator_simulation.py -v` with `INCUBATOR_TEST_POSTGRES_URL` and `INCUBATOR_TEST_MYSQL_URL` set so all 3 backends (`sqlite`, `postgres`, `mysql`) execute in CI without slowing down the 6-way OS × Python matrix.

## 2. Data Contracts & Dependencies

- **Zero new runtime dependencies:** Uses already-installed `mcp`, `uvicorn`, `httpx`, `pytest`, `psycopg`, and `pymysql` (via `--all-extras`).
- **Test-only environment variables (non-`SPECHATCH_` prefix, zero impact on `SpechatchSettings`):**
  - `INCUBATOR_TEST_POSTGRES_URL` (optional): Disposable PostgreSQL URL for live concurrency testing.
  - `INCUBATOR_TEST_MYSQL_URL` (optional): Disposable MySQL URL for live concurrency testing.
- **MCP surface budget:** Unchanged (`11` tools `full` / `5` tools `core`).

## 3. Test Strategy

- `tests/test_concurrent_mcp_incubator_simulation.py`:
  - `test_five_concurrent_developers_mcp_and_live_board[sqlite]` (always runs in `make test`).
  - `test_five_concurrent_developers_mcp_and_live_board[postgres]` (runs when `INCUBATOR_TEST_POSTGRES_URL` is set; exercised in CI `incubator-concurrency` job).
  - `test_five_concurrent_developers_mcp_and_live_board[mysql]` (runs when `INCUBATOR_TEST_MYSQL_URL` is set; exercised in CI `incubator-concurrency` job).
- Full regression verification via `make lint`, `make typecheck`, and `spechatch_test_run` / `make test`.
