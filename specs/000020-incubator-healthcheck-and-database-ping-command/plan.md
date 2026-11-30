# 000020 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/incubator/database.py`**:
  - Add `ping_database(database_url: str | None = None) -> tuple[bool, float, str | None]`:
    - Uses `time.perf_counter()` around `with engine.connect() as conn: conn.execute(text("SELECT 1"))`.
    - Returns `(True, round(elapsed_ms, 2), None)` on success, or `(False, round(elapsed_ms, 2), sanitized_error)` on exception (stripping credentials if URL appears in exception text).
- **`src/spechatch/incubator/schemas.py`**:
  - Extend `HealthResponse`:
    - `status: Literal["ok", "degraded"] = "ok"`
    - `auth_enabled: bool`
    - `version: str = "0.1.0"`
    - `db_status: Literal["ok", "error"] = "ok"`
    - `db_latency_ms: float = 0.0`
    - `db_error: str | None = None`
- **`src/spechatch/incubator/routes_auth.py`**:
  - Update `GET /health` to call `ping_database(get_settings().effective_database_url)`, populate `HealthResponse` with package version (`importlib.metadata.version("spechatch")`), and return `JSONResponse(status_code=503, content=payload.model_dump())` when `not ok`.
- **`src/spechatch/client.py`**:
  - Add `health_check()` (or enhance `health()`) to return server payload plus `http_latency_ms` and `url`, handling HTTP `503` JSON responses gracefully so CLI/MCP can still report `db_status="error"` and `db_error` from degraded servers.
- **`src/spechatch/cli.py`**:
  - Add `"healthcheck"` and `"ping"` to `INCUBATOR_COMMANDS`.
  - Register `healthcheck` and `ping` subparsers with `--db`, `--timeout` (float, default `15.0`), and `--json`.
  - Implement `_cmd_healthcheck(args, cwd, global_env=...)` working both inside and outside a `spechatch.project.yml` directory.
- **`src/spechatch/mcp_server.py`**:
  - Add `healthcheck(db_only: bool = False, timeout: float = 15.0) -> dict[str, Any]` on `SpechatchMCPToolset` and register `@mcp.tool() def spechatch_healthcheck(...)`.
- **`README.md`**:
  - Document `spechatch healthcheck` and `spechatch ping` under Incubator Server & Coordination.

## 2. Data Contracts & Dependencies

- Zero new dependencies.
- Backward-compatible `GET /api/spechatch/v1/health` JSON response (retains `status` and `auth_enabled`, adds `version`, `db_status`, `db_latency_ms`, `db_error`).

## 3. Test Strategy

- `tests/test_healthcheck_and_ping.py`:
  - `GET /api/spechatch/v1/health` returns `200` with `status="ok"`, `db_status="ok"`, `db_latency_ms >= 0`.
  - `GET /api/spechatch/v1/health` returns `503` with `status="degraded"`, `db_status="error"` when `ping_database` fails.
  - `spechatch healthcheck` and `spechatch ping` (with and without `--json`) against TestClient bridge: healthy (`exit 0`), degraded (`exit 1`), and unreachable (`exit 1`).
  - `spechatch healthcheck --db` and `spechatch ping --db` directly against SQLite DB (no server running) + missing `[incubator]` extra error hint.
  - `SpechatchMCPToolset.healthcheck()` in both HTTP and `db_only=True` modes.
- `tests/test_cli_help_and_man.py` & `tests/test_readme_docs.py`:
  - Automatically verify grouping, man page rendering, and README documentation.
