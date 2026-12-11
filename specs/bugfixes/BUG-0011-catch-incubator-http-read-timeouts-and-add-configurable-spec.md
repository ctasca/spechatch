---
id: BUG-0011
kind: bugfix
title: Catch Incubator HTTP read timeouts and add configurable SPECHATCH_TIMEOUT and
  --timeout CLI override
status: done
version: 0.72.2
created: 2026-12-11 16:50
updated: '2026-12-11 16:58'
completed: '2026-12-11 16:58'
files:
  - src/spechatch/settings.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - .env.example
  - README.md
  - docs/cli-reference.md
  - tests/test_client_and_cli_incubator.py
  - tests/test_settings.py
tests:
  required: true
  targets:
    - tests/test_client_and_cli_incubator.py
    - tests/test_settings.py
    - tests/test_readme_docs.py
---

# BUG-0011 — Catch Incubator HTTP read timeouts and add configurable SPECHATCH_TIMEOUT and --timeout CLI override

## 1. Bug Summary & Reproduction Steps

1. Configure `SPECHATCH_URL` pointing to a remote Incubator server (e.g. Cloud Run + Neon PostgreSQL).
2. Run `spechatch test --remote` when the Incubator takes more than 10 seconds to respond (e.g. Neon scale-to-zero cold start or large multi-spec `POST /tests/ingest` write).
3. Observe an uncaught Python `TimeoutError: timed out` traceback crashing the CLI from `src/spechatch/client.py:89` (`urllib.request.urlopen`) instead of a clean `IncubatorClientError` message or auto-sync warning.

## 2. Root Cause

1. **Uncaught `TimeoutError` / `http.client.HTTPException` / `OSError` in `IncubatorClient._request()`:** `urllib.request.urlopen()` wraps *connection* timeouts in `urllib.error.URLError`, but when a TCP connection succeeds and the server exceeds the timeout while sending the HTTP response (`http.client.HTTPResponse.begin()` -> `socket.recv_into()`), Python raises a raw `TimeoutError` (and dropped mid-flight connections can raise `http.client.HTTPException` / `OSError`). Because `IncubatorClient._request()` only catches `urllib.error.HTTPError` and `urllib.error.URLError`, those exceptions escape unhandled.
2. **Short, non-configurable default timeout:** `IncubatorClient` hardcodes `timeout: float = 10.0` with no `SPECHATCH_TIMEOUT` setting or CLI `--timeout` override, which is too tight for scale-to-zero Postgres wakeups and large test-ingestion payloads.

## 3. Proposed Fix

1. **Settings (`src/spechatch/settings.py`):** Add `timeout: float = Field(default=30.0, gt=0)` (`SPECHATCH_TIMEOUT`, default `30.0` seconds) to `SpechatchSettings` and mirror `timeout: float | None = Field(default=None, gt=0)` in `_OptionalSettingsFields`.
2. **Client (`src/spechatch/client.py`):**
   - Catch `TimeoutError` in `IncubatorClient._request()` and raise `IncubatorClientError` with a clear actionable message including timeout duration, method, path, base URL, and hint (`SPECHATCH_TIMEOUT` / `--timeout`).
   - Catch `(http.client.HTTPException, OSError)` in `IncubatorClient._request()` and raise `IncubatorClientError` cleanly.
   - Add a `ContextVar`-backed `override_client_timeout(timeout: float | None)` context manager so CLI `--timeout` overrides apply automatically to every `IncubatorClient.from_project(...)` call.
   - Resolve `timeout` with strict precedence: explicit `timeout` arg > CLI `--timeout` override > `SPECHATCH_TIMEOUT` (`settings.timeout`, default `30.0`).
3. **CLI (`src/spechatch/cli.py`):**
   - Add global `--timeout SECONDS` (`type=float`, `default=None`, `dest="global_timeout"`) to the root parser (`spechatch --timeout 60 <command>`) without colliding with existing `doctor --timeout` / `healthcheck --timeout`.
   - Add `--timeout SECONDS` (`type=float`, `default=None`, `dest="test_timeout"`) to `spechatch test`, `spechatch test run`, and `spechatch test ingest` so users can pass `--timeout` either before or after `test` (e.g. `spechatch test --remote --timeout 60`).
   - Validate that any provided `--timeout` is strictly positive (`> 0`), printing a clean error to `stderr` and returning exit code `1` otherwise.
   - Wrap CLI command dispatch in `override_client_timeout(...)`.
4. **Docs:** Keep `.env.example`, `README.md`, and `docs/cli-reference.md` in sync with `SPECHATCH_TIMEOUT` and `--timeout`.

### Out of Scope
- Automatic HTTP retry loops for non-idempotent POST requests.
- Changing the existing command-specific default timeouts on `spechatch doctor` (`5.0s`) or `spechatch healthcheck` (`15.0s`) when `--timeout` is explicitly passed to them.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** an `IncubatorClient` whose underlying `urllib.request.urlopen()` raises `TimeoutError("timed out")` during response read, **WHEN** `_request()` or `ingest_tests()` is called, **THEN** it raises `IncubatorClientError` (never raw `TimeoutError`) with a message including the timeout duration and a hint to tune `SPECHATCH_TIMEOUT` or `--timeout`.
- [x] **AC-2:** **GIVEN** an `IncubatorClient` whose underlying `urllib.request.urlopen()` raises `http.client.RemoteDisconnected` or `OSError`, **WHEN** `_request()` is called, **THEN** it raises `IncubatorClientError` cleanly without an unhandled traceback.
- [x] **AC-3:** **GIVEN** `SPECHATCH_TIMEOUT` is unset, **WHEN** `load_settings()` and `IncubatorClient.from_project()` run, **THEN** `settings.timeout` and `client.timeout` default to `30.0`; **WHEN** `SPECHATCH_TIMEOUT=45` is set, **THEN** `client.timeout` resolves to `45.0`.
- [x] **AC-4:** **GIVEN** `SPECHATCH_TIMEOUT=45` is set, **WHEN** a CLI command runs with `--timeout 60` (either globally `spechatch --timeout 60 test --remote` or on the subcommand `spechatch test --remote --timeout 60`), **THEN** `IncubatorClient.from_project()` uses `60.0`; **WHEN** `--timeout 0` or `--timeout -5` is passed, **THEN** the CLI prints a clear error to `stderr` and exits with code `1`.
- [x] **AC-5:** **GIVEN** `SPECHATCH_TIMEOUT` is added to `SpechatchSettings`, **WHEN** `tests/test_readme_docs.py` and `tests/test_settings.py` run, **THEN** `SPECHATCH_TIMEOUT` is documented in `.env.example` and `README.md` and all tests pass.
