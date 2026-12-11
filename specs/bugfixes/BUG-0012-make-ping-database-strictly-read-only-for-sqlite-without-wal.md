---
id: BUG-0012
kind: bugfix
title: Make ping_database strictly read-only for SQLite without WAL mutation or file
  creation
status: done
version: 0.72.3
created: 2026-12-11 17:46
updated: '2026-12-11 17:49'
completed: '2026-12-11 17:49'
files:
  - src/spechatch/incubator/database.py
  - tests/test_healthcheck_and_ping.py
tests:
  required: true
  targets:
    - tests/test_healthcheck_and_ping.py
---

# BUG-0012 — Make ping_database strictly read-only for SQLite without WAL mutation or file creation

## 1. Bug Summary & Reproduction Steps

1. Point `SPECHATCH_DATABASE_URL` to an existing SQLite database configured with `PRAGMA journal_mode=DELETE` (or to a non-existent `.db` file path).
2. Run `spechatch healthcheck --db` or call MCP `spechatch_healthcheck(db_only=true)`.
3. Observe that `ping_database()` calls `get_db_engine()`, whose SQLite `connect` event listener executes `PRAGMA journal_mode=WAL` — persistently mutating the SQLite file's journal mode on disk (and creating an empty `.db` file if it did not exist), violating the tool's `readOnlyHint: true` contract.

## 2. Root Cause

In `src/spechatch/incubator/database.py`, `ping_database()` reuses `get_db_engine(database_url)`, which registers an `@event.listens_for(engine, "connect")` listener that runs `PRAGMA journal_mode=WAL` for every SQLite connection. While WAL mode is desirable for active Incubator read/write traffic, executing it inside a read-only `SELECT 1` health probe causes persistent on-disk side effects.

## 3. Proposed Fix

1. In `ping_database()` (`src/spechatch/incubator/database.py`), resolve the effective database URL with `normalize_database_url(...)` and parse it via `sqlalchemy.engine.url.make_url(...)`.
2. When `parsed.drivername.startswith("sqlite")`:
   - If `parsed.database in (None, "", ":memory:")`, open an in-memory `sqlite3.connect(":memory:")` connection, execute `SELECT 1`, and close it.
   - Otherwise, open the file in strict read-only URI mode (`sqlite3.connect(f"{Path(parsed.database).resolve().as_uri()}?mode=ro", uri=True)`), execute `SELECT 1`, and close it — never executing `PRAGMA journal_mode=WAL` and never creating a missing file on disk.
3. For non-SQLite URLs (PostgreSQL, MySQL, MariaDB), preserve the existing `get_db_engine(database_url)` + `SELECT 1` probe unchanged.
4. Update `tests/test_healthcheck_and_ping.py` so direct-DB SQLite tests initialize their test `.db` file before probing, and add explicit regression tests verifying journal-mode preservation, non-creation of missing files, and `:memory:` support.

### Out of Scope
- Changing WAL mode enablement on the main read/write Incubator engine (`get_db_engine()`).
- Altering PostgreSQL or MySQL healthcheck behavior.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** an existing SQLite database file whose journal mode is `delete`, **WHEN** `ping_database()` (or `spechatch_healthcheck(db_only=True)`) probes it, **THEN** it returns `(True, latency_ms, None)` AND the database's `PRAGMA journal_mode` remains `delete` (not mutated to `wal`).
- [x] **AC-2:** **GIVEN** a SQLite URL pointing to a non-existent `.db` file path, **WHEN** `ping_database()` probes it, **THEN** it returns `(False, latency_ms, error)` AND does NOT create the `.db` file on disk.
- [x] **AC-3:** **GIVEN** an in-memory SQLite URL (`sqlite:///:memory:`), **WHEN** `ping_database()` probes it, **THEN** it returns `(True, latency_ms, None)` without error.
- [x] **AC-4:** **GIVEN** existing healthcheck and ping test suites (`tests/test_healthcheck_and_ping.py`), **WHEN** `make test` runs, **THEN** all tests pass with zero regressions.
