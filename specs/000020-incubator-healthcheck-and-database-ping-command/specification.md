---
id: '000020'
kind: spec
title: Incubator Healthcheck and Database Ping Command
status: done
version: 0.20.0
authors:
- ctasca
created: '2026-11-30 11:47'
updated: '2026-11-30 11:54'
files:
  - src/spechatch/incubator/database.py
  - src/spechatch/incubator/schemas.py
  - src/spechatch/incubator/routes_auth.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - README.md
tests:
  required: true
  files:
    - tests/test_healthcheck_and_ping.py
    - tests/test_cli_help_and_man.py
    - tests/test_readme_docs.py
---

# 000020 — Incubator Healthcheck and Database Ping Command

## 1. Intent & Problem

When running the `spechatch` Incubator server (via `spechatch serve`, Docker, or cloud hosting) backed by a scale-to-zero database like Neon PostgreSQL, developers and operators currently have no dedicated CLI or MCP command to verify:
1. Whether the Incubator HTTP server/container at `SPECHATCH_URL` is reachable and healthy,
2. Whether the backing database is awake and responding (with latency in milliseconds), and
3. Whether `SPECHATCH_DATABASE_URL` itself is reachable directly when no server is running.

Additionally, `GET /api/spechatch/v1/health` currently returns a static `{"status": "ok"}` without executing a live database probe, so it does not wake sleeping Neon instances or detect database outages.

This specification delivers Phase 5e from `spechatch-incubator-blueprint.md`: a live DB-probing `/api/spechatch/v1/health` endpoint, `spechatch healthcheck` and `spechatch ping` CLI commands (supporting both HTTP server probes and direct `--db` pings), and a `spechatch_healthcheck` MCP tool.

## 2. Scope & Non-Goals

### In Scope
- **Live DB ping helper (`src/spechatch/incubator/database.py`):**
  - `ping_database(database_url: str | None = None) -> tuple[bool, float, str | None]`: executes `SELECT 1` via SQLAlchemy/SQLModel engine, measures round-trip latency in milliseconds, and returns `(ok, latency_ms, error_message)` without exposing credentials.
- **Upgraded `/api/spechatch/v1/health` endpoint (`src/spechatch/incubator/routes_auth.py`, `schemas.py`):**
  - Runs `ping_database(...)` on each call.
  - Extends `HealthResponse` with `status: Literal["ok", "degraded"]`, `auth_enabled: bool`, `version: str`, `db_status: Literal["ok", "error"]`, `db_latency_ms: float`, and `db_error: str | None = None`.
  - Returns HTTP `200` when DB ping succeeds (`status="ok"`) and HTTP `503 Service Unavailable` with the structured JSON body when DB ping fails (`status="degraded"`).
- **HTTP client (`src/spechatch/client.py`):**
  - `IncubatorClient.health()` measures total HTTP round-trip latency (`http_latency_ms`) and returns structured health data.
- **CLI commands `spechatch healthcheck` and `spechatch ping` (`src/spechatch/cli.py`):**
  - Both registered under `INCUBATOR_COMMANDS` (grouped under **Incubator & Team Commands (optional)** in `--help`), sharing the same handler.
  - **Default mode (HTTP probe):** calls `GET <SPECHATCH_URL>/api/spechatch/v1/health` (works for `spechatch serve`, local Docker containers, and remote deployments), reporting server status, URL, version, `auth_enabled`, HTTP latency, DB status, and DB latency. Exits `0` if healthy, `1` if degraded or unreachable.
  - **Direct DB mode (`--db`):** pings `SPECHATCH_DATABASE_URL` directly via `ping_database(...)` without requiring `spechatch serve` or a Docker container (useful for waking/verifying scale-to-zero Neon directly). If `[incubator]` extra is missing, exits `1` with an install hint.
  - **Flags:** `--db` (direct DB ping), `--timeout SECONDS` (HTTP timeout in seconds, default `15.0` to accommodate Neon cold starts), `--json` (machine-readable JSON output).
- **MCP tool (`src/spechatch/mcp_server.py`):**
  - Add `spechatch_healthcheck(db_only: bool = False, timeout: float = 15.0)` to `SpechatchMCPToolset` and `create_mcp_server`.
- **Docs & Tests:**
  - Document `spechatch healthcheck` / `spechatch ping` in `README.md`.
  - Add comprehensive `tests/test_healthcheck_and_ping.py`.

### Out of Scope
- Background keep-alive daemons or cron pingers (users can run `spechatch ping` on demand or in CI/cron).
- Authenticated `/auth/me` token verification inside `/health` (keeps `/health` safe as an unauthenticated Docker/Kubernetes readiness probe).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `GET /api/spechatch/v1/health` is called with a reachable database, THE SYSTEM SHALL execute `SELECT 1` and return HTTP `200` with `status="ok"`, `db_status="ok"`, numeric `db_latency_ms >= 0`, `auth_enabled`, and `version`.
- [x] **AC-2:** WHEN `GET /api/spechatch/v1/health` is called and the database probe fails, THE SYSTEM SHALL return HTTP `503` with `status="degraded"`, `db_status="error"`, and a sanitized `db_error` message.
- [x] **AC-3:** WHEN a user runs `spechatch healthcheck` or `spechatch ping` against a running Incubator server (or Docker container) at `SPECHATCH_URL`, THE SYSTEM SHALL display server + DB status and latency (or JSON with `--json`) and exit `0` when healthy or `1` when degraded/unreachable.
- [x] **AC-4:** WHEN a user runs `spechatch healthcheck --db` or `spechatch ping --db`, THE SYSTEM SHALL ping `SPECHATCH_DATABASE_URL` directly via `SELECT 1` without requiring a running HTTP server and exit `0` on success or `1` on failure (with an install hint if `[incubator]` is not installed).
- [x] **AC-5:** WHEN `spechatch_healthcheck` is invoked via the MCP toolset (in HTTP mode or `db_only=True` mode), THE SYSTEM SHALL return a structured JSON payload with `ok`, `mode`, status, and latency fields without crashing on unreachable servers.
- [x] **AC-6:** WHEN the automated test suite runs, THE SYSTEM SHALL verify `healthcheck` and `ping` are classified under `INCUBATOR_COMMANDS`, render cleanly via `spechatch man`, and are documented in `README.md`.

## 4. Edge Cases, Empty States & Error Handling

- **Credential redaction:** Error messages from failed DB pings must never echo raw passwords from `SPECHATCH_DATABASE_URL`.
- **Neon cold-start latency:** Default `--timeout` is `15.0` seconds (configurable via `--timeout <float>`) so scale-to-zero Neon instances have time to wake up.
- **No `spechatch.project.yml` in CWD:** `spechatch healthcheck` / `spechatch ping` still works outside a configured project directory by falling back to `load_settings(cwd=cwd)` (`SPECHATCH_URL` / `SPECHATCH_DATABASE_URL`).
- **Missing `[incubator]` extra with `--db`:** Catch `ImportError` cleanly and print `uv sync --extra incubator` / `pip install spechatch[incubator]` hint with exit code `1`.

## 5. Clarifications / Open Questions

- Resolved with user:
  - Supports checking running `spechatch serve`, Docker containers, or remote servers via HTTP (`/api/spechatch/v1/health`), AND direct database ping via `--db` when no server is running.
  - Both `spechatch healthcheck` and `spechatch ping` commands exposed.
