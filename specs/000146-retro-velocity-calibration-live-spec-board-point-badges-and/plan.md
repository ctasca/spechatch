# 000146 — Technical Plan

## 1. Architecture & Modules

- `src/spechatch/retro.py`: Add `VelocitySummary` and `PointTierCalibration` Pydantic models to `RetroReport` and render them in Markdown/text/JSON.
- `src/spechatch/board_local.py` & `src/spechatch/incubator/static/board.js` / `board.css`: Pass `estimate` and `epic_points_total` into board card payloads and render compact badges.
- `src/spechatch/incubator/models.py`, `src/spechatch/incubator/routes.py`, `src/spechatch/incubator/migrations/`: Add nullable `estimate` column, Alembic migration, and upsert/board serialization.
- `src/spechatch/client.py`: Include `estimate` in spec upsert payloads.

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies; zero new MCP tools.
- DB column: `estimate INTEGER NULL` on `spechatch_specs` table (dialect-safe across SQLite, PostgreSQL, MySQL, MariaDB).

## 3. Test Strategy

- `tests/test_retro.py`: Add velocity and point-tier calibration tests (`AC-1`).
- `tests/test_board_ui_and_cli.py`: Verify local board payload & badge rendering (`AC-2`).
- `tests/test_incubator_migrations.py` & `tests/test_incubator_ledger.py`: Verify migration upgrade/downgrade and estimate persistence (`AC-3`).
- `tests/test_concurrent_mcp_incubator_simulation.py`: Extend 5-dev concurrency simulation for estimate sync (`AC-4`, `DEC-0001`).
