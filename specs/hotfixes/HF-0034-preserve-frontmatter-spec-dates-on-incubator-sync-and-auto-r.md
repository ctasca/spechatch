---
id: HF-0034
kind: hotfix
title: Preserve Frontmatter Spec Dates on Incubator Sync and Auto-Refresh Board Report Date Filters
status: done
epic_id: E-0014
version: 0.137.1
created: 2026-12-29 14:59
updated: '2026-12-29 15:24'
scope:
- src/spechatch/client.py
- src/spechatch/incubator/models.py
- src/spechatch/incubator/routes_ledger.py
- src/spechatch/incubator/static/board.js
- tests/test_board_reports.py
- tests/test_board_ui_and_cli.py
tests:
  required: true
  paths:
  - tests/test_board_reports.py
  - tests/test_board_ui_and_cli.py
---

# HF-0034 — Preserve Frontmatter Spec Dates on Incubator Sync and Auto-Refresh Board Report Date Filters

## 1. Incident Summary & Impact

In the Live Spec Board **Reports** tab (`roadmap_summary`, `retro`, `changelog`) when running against a Team Incubator server:
1. Selecting a preset window (e.g. `7d`) matches every spec in the project, and selecting a historical `From` / `To` date range returns `0` specs, because `SpecLedgerRow.created_at` and `SpecLedgerRow.updated_at` are stamped with `datetime.now(UTC)` on sync rather than the spec's frontmatter `created:` / `updated:` timestamps.
2. Changing the `From` or `To` `<input type="date">` controls in `board.js` does not trigger `fetchBoardReport()` and leaves the `Window:` dropdown displaying the previous preset instead of reflecting the custom date range.

## 2. Root Cause & Immediate Fix

- **Root Cause 1 (Incubator Sync Timestamps):** `UpsertRoadmapRequest` (`src/spechatch/incubator/models.py`) and `IncubatorClient._spec_to_roadmap_payload()` (`src/spechatch/client.py`) omit frontmatter `created` / `updated` timestamps, so `routes_ledger.py` (`upsert_roadmap`, `bulk_upsert_roadmap`, and `bootstrap_project`) always write `now` to `SpecLedgerRow.created_at` / `updated_at`.
- **Root Cause 2 (UI Date Pickers):** In `src/spechatch/incubator/static/board.js`, `fromInp` and `toInp` `change` listeners update `state.reports.dateFrom`/`dateTo` without calling `fetchBoardReport()` or switching the `Window:` selector to `"custom"`.
- **Immediate Fix (zero Alembic migration):**
  1. Add optional `created_at: datetime | None = None` and `updated_at: datetime | None = None` to `UpsertRoadmapRequest`.
  2. Parse `spec.created` and `spec.updated` frontmatter strings to UTC ISO-8601 in `IncubatorClient._spec_to_roadmap_payload()`.
  3. Persist `item.created_at` / `item.updated_at` (defaulting to `now` when absent) in `routes_ledger.py` (`bootstrap_project`, `upsert_roadmap`, `bulk_upsert_roadmap`), comparing UTC-normalized timestamps in `bulk_upsert_roadmap`'s diff check so a single `spechatch roadmap sync` backfills historical dates cleanly.
  4. In `board.js`, auto-call `fetchBoardReport()` on `fromInp` / `toInp` `change` events and display `"Window: Custom"` whenever `dateFrom` or `dateTo` is set.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** specs with historical frontmatter `created:` / `updated:` timestamps synced via `POST /api/spechatch/v1/projects/{slug}/roadmap/bulk` (or `/roadmap`), **WHEN** `POST .../board/reports` is called with `window="7d"` or explicit `date_from` / `date_to`, **THEN** `SpecLedgerRow.updated_at` preserves the frontmatter date and the report includes only specs inside the requested date window.
- [x] **AC-2:** **GIVEN** the Reports tab date inputs in `src/spechatch/incubator/static/board.js`, **WHEN** a user sets `From` or `To`, **THEN** the `change` handler triggers `fetchBoardReport()` and reflects the custom range in the Window selector.
- [x] **AC-3:** **GIVEN** the full test suite and quality gates, **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all tests and specs pass with zero regressions or findings.
