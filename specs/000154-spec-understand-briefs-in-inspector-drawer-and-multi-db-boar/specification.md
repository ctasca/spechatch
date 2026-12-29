---
id: '000154'
kind: spec
title: Spec Understand Briefs in Inspector Drawer and Multi-DB Board Reports Concurrency
status: done
epic_id: E-0014
depends_on:
- '000153'
version: 0.138.0
estimate: 3
created: 2026-12-29 13:45
updated: '2026-12-29 15:46'
scope:
- src/spechatch/board_reports.py
- src/spechatch/incubator/static/board.js
- src/spechatch/incubator/static/board.css
- tests/test_board_reports.py
- tests/test_board_ui_and_cli.py
- tests/test_concurrent_mcp_incubator_simulation.py
tests:
  required: true
  paths:
  - tests/test_board_reports.py
  - tests/test_board_ui_and_cli.py
  - tests/test_concurrent_mcp_incubator_simulation.py
upstream_hashes:
  '000153': 481637017cd406d1
---
# 000154 — Spec `understand` Briefs in Inspector Drawer and Multi-DB Board Reports Concurrency

## 1. Intent & Problem

Final slice (3/3) of Epic `E-0014` (depends on `000153`, `3 pts`). Completes the Live Spec Board Reports Hub by:
1. Adding the 5th report type — **`understand`** (*Spec Brief*, `non-technical` / `technical`) — to `src/spechatch/board_reports.py` for both Local mode (full local Markdown & Git evidence via `understand_spec`) and Incubator mode (synthesized `UnderstandingReport` from synced `SpecLedgerRow`, child rows, `DecisionLedgerRow`, and `SpecLink` metadata with zero Alembic migrations).
2. Exposing `understand` both in the **Reports** tab and as an on-demand **`Brief` (`Non-Technical` / `Technical`)** toggle inside the **Inspector Drawer** (`board.js` / `board.css`, zero `innerHTML`).
3. Proving multi-DB concurrency safety (`DEC-0001`) by exercising concurrent `POST /api/spechatch/v1/projects/{slug}/board/reports` reads alongside live 5-developer MCP/Incubator write bursts in `tests/test_concurrent_mcp_incubator_simulation.py` (SQLite, PostgreSQL, MySQL, MariaDB).

## 2. Scope & Non-Goals

### In Scope
- **Backend (`src/spechatch/board_reports.py`):**
  - Extend `BoardReportType` with `"understand"`.
  - Add `spec_id: str | None = None` and `brief_audience: Literal["technical", "non-technical"] = "non-technical"` to `BoardReportRequest` (enforcing `spec_id` is non-empty whenever `report_type == "understand"`, returning `422` otherwise).
  - Local mode: call `understand_spec(config, cwd, spec_id)` + `render_understanding_report(report, audience=req.brief_audience, fmt="markdown")`, mapping `UnderstandError` → `BoardReportError` (`422`).
  - Incubator mode: synthesize `UnderstandingReport` from `SpecLedgerRow`, child rows (for epics), linked `DecisionLedgerRow`s, and `SpecLink`s, then render via `render_understanding_report(report, audience=req.brief_audience, fmt="markdown")`. Return `BoardReportError` (`422`) when `spec_id` does not exist in the project ledger.
- **Frontend (`src/spechatch/incubator/static/board.js`, `src/spechatch/incubator/static/board.css`):**
  - Add `Spec Brief (understand)` option to the `Reports` tab with Spec ID selector and `Non-Technical` / `Technical` audience selector, plus structured brief view & Markdown preview/exports.
  - Add an on-demand **Spec Brief** panel inside `renderDrawer()` with **`Non-Technical` / `Technical`** toggle buttons and a **Copy Brief** action (pure DOM APIs, zero `innerHTML`).
- **Tests (`tests/test_board_reports.py`, `tests/test_board_ui_and_cli.py`, `tests/test_concurrent_mcp_incubator_simulation.py`):**
  - Unit & HTTP API tests for `understand` (`non-technical` & `technical`) in both Local and Incubator modes, plus `422` on missing or unknown `spec_id`.
  - UI regression assertions for `understand` in the Reports tab and the Inspector Drawer `Brief` toggle (zero `innerHTML`).
  - Concurrent `POST .../board/reports` polling (with cookie + `X-SpecHatch-Board: 1`) interleaved in the 6th concurrent board client of `tests/test_concurrent_mcp_incubator_simulation.py` across SQLite, PostgreSQL, MySQL, and MariaDB (`DEC-0001`).

### Out of Scope
- Alembic migrations to sync full raw spec Markdown bodies into Incubator SQL (v1 synthesizes Incubator briefs from existing ledger metadata).
- Org-wide `/ui/portfolio` roll-ups (`BS-0016`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `POST /api/spechatch/v1/projects/{slug}/board/reports` with `report_type="understand"`, **WHEN** called with a valid `spec_id` and `brief_audience` (`"non-technical"` or `"technical"`) in both Local and Incubator modes, **THEN** both backends return `200 OK` with a structured `UnderstandingReport` payload and rendered Markdown brief (and return `422` when `spec_id` is missing or unknown).
- [x] **AC-2:** **GIVEN** the Live Spec Board UI (`board.js` / `board.css`), **WHEN** a user selects `Spec Brief` in the **Reports** tab or clicks **`Non-Technical` / `Technical`** inside the **Inspector Drawer**, **THEN** the brief loads via `POST .../board/reports` with `X-SpecHatch-Board: 1` and renders cleanly using pure DOM APIs (zero `innerHTML`).
- [x] **AC-3:** **GIVEN** the multi-DB concurrency simulation (`tests/test_concurrent_mcp_incubator_simulation.py`, `DEC-0001`), **WHEN** concurrent `POST .../board/reports` requests run alongside 5 concurrent developers mutating specs/decisions/lessons, **THEN** all report requests succeed (`200 OK`) with zero DB deadlocks, `500`s, or errors.
- [x] **AC-4:** **GIVEN** the full test suite and quality gates, **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all tests and specs pass with zero regressions or findings.

## 4. Edge Cases, Empty States & Error Handling

- **Missing/blank `spec_id` with `report_type="understand"`:** Rejected at Pydantic validation (`422`).
- **Unknown `spec_id`:** Raises `BoardReportError` (`422`) in both Local and Incubator modes.
- **Switching selected card in Inspector Drawer:** Resets/caches drawer brief cleanly by `spec_id + brief_audience` so stale briefs from a previously inspected spec are never shown.

## 5. Clarifications / Open Questions

- None.
