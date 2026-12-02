# 000020 — Atomic Tasks

- [x] **T1 — Live DB ping & upgraded `/api/spechatch/v1/health`:** Add `ping_database()` in `src/spechatch/incubator/database.py`, extend `HealthResponse` in `schemas.py`, and wire `SELECT 1` + `200`/`503` response in `routes_auth.py`.
- [x] **T2 — Client, CLI (`healthcheck` / `ping`), and MCP tool:** Enhance `client.py`, add `spechatch healthcheck` and `spechatch ping` (`--db`, `--timeout`, `--json`) to `cli.py` under `INCUBATOR_COMMANDS`, and add `spechatch_healthcheck` to `mcp_server.py`.
- [x] **T3 — Tests & docs:** Add `tests/test_healthcheck_and_ping.py`, update `README.md`, and verify with `spechatch verify`.
