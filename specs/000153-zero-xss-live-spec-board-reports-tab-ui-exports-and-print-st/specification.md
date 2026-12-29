---
id: '000153'
kind: spec
title: Zero-XSS Live Spec Board Reports Tab UI, Exports, and Print Styling
status: done
epic_id: E-0014
depends_on:
- '000152'
version: 0.137.0
estimate: 5
created: 2026-12-29 13:45
updated: '2026-12-29 14:51'
scope:
- src/spechatch/incubator/static/board.js
- src/spechatch/incubator/static/board.css
- tests/test_board_ui_and_cli.py
tests:
  required: true
  paths:
  - tests/test_board_ui_and_cli.py
  - tests/test_board_reports.py
upstream_hashes:
  '000152': 6a4b5fa92ea1d3de
---
# 000153 — Zero-XSS Live Spec Board Reports Tab UI, Exports, and Print Styling

## 1. Intent & Problem

Slice 2/3 of Epic `E-0014` (depends on `000152`, `5 pts`). With the shared read-only `POST /api/spechatch/v1/projects/{slug}/board/reports` endpoint live in both `board_local.py` and `incubator/routes_board.py`, stakeholders now need an intuitive, zero-XSS **Reports** tab inside the Live Spec Board (`board.js` / `board.css`) to generate, inspect, copy, download (`.md` / `.json`), and print/save-PDF reports directly from the browser.

## 2. Scope & Non-Goals

### In Scope
- **5th Top-Level Navigation Tab (`board.js`):**
  - Add `Reports` to the header view switcher (`Board | Graph | Decisions | Lessons | Reports`) with a clean SVG icon.
- **Typed `POST .../board/reports` Client (`fetchBoardReport` in `board.js`):**
  - Sends `POST /api/spechatch/v1/projects/${encodeURIComponent(state.slug)}/board/reports` with `Content-Type: application/json`, `X-SpecHatch-Board: 1` CSRF guard header, `credentials: "same-origin"`, and a strictly typed JSON request body matching `BoardReportRequest` (zero query parameters).
  - Auto-loads the default report (`roadmap_summary`) when first opening the `Reports` tab; re-runs on clicking **Generate Report** or changing report type.
- **Contextual Parameter Controls:**
  - Report Type selector: `Roadmap Summary` (`roadmap_summary`), `Retrospective` (`retro`), `Changelog` (`changelog`), `Estimation Calibration` (`estimate_calibrate`).
  - Contextual controls shown per report type:
    - `roadmap_summary`: Audience (`stakeholders` / `engineering`), Window (`all`, `7d`, `14d`, `30d`, `90d`), optional `From` / `To` ISO dates, Epic filter.
    - `retro`: Window (`30d`, `7d`, `14d`, `90d`, `all`), optional `From` / `To` ISO dates, Epic filter.
    - `changelog`: Optional Version selector (from loaded nodes), `Include Unreleased` toggle.
    - `estimate_calibrate`: Anchors per card (`1`–`20`, default `3`).
- **Zero-XSS Structured Rendering + Markdown Preview (`board.js`):**
  - Render all KPI summary cards, structured tables, release lists, friction hotspots, and the Markdown preview strictly via `document.createElement` / `textContent` — **zero `innerHTML`** anywhere in `board.js`.
- **One-Click Export Actions (`board.js`):**
  - **Copy Markdown** (`navigator.clipboard.writeText`), **Download `.md`**, **Download `.json`**, and **Print / Save PDF** (`window.print()`).
- **Clean Print & Report Styling (`board.css`):**
  - Dark & light theme report layout styles (`.sh-reports`, `.sh-report-controls`, `.sh-report-actions`, `.sh-report-kpis`, `.sh-report-table`, `.sh-report-md`).
  - `@media print` rules hiding chrome (`.sh-header`, `.sh-subbar`, `.sh-run-strip`, `.sh-report-controls`, `.sh-report-actions`) and rendering high-contrast printable pages with `overflow: visible` and `break-inside: avoid`.
- **Regression Tests (`tests/test_board_ui_and_cli.py`):**
  - Verify the `Reports` tab, `POST .../board/reports` + `X-SpecHatch-Board: 1`, all 4 report types, zero `innerHTML` in `board.js`, export helpers (`clipboard`, `.md`, `.json`, `window.print`), and `@media print` rules in `board.css`.

### Out of Scope
- `understand` spec briefs in the Inspector Drawer & multi-DB concurrency simulation (`000154`).
- External JS/CSS frameworks or PDF generation libraries (zero new runtime dependencies).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the Live Spec Board header in `src/spechatch/incubator/static/board.js`, **WHEN** a user selects the **Reports** tab, **THEN** the UI renders contextual controls for `roadmap_summary`, `retro`, `changelog`, and `estimate_calibrate`, posts a strict JSON body with `X-SpecHatch-Board: 1` to `/api/spechatch/v1/projects/{slug}/board/reports`, and displays structured KPIs/tables plus Markdown preview.
- [x] **AC-2:** **GIVEN** any rendered report in `src/spechatch/incubator/static/board.js`, **WHEN** inspecting DOM construction and export controls, **THEN** `board.js` uses zero `innerHTML` (pure DOM APIs / `textContent` only) and provides **Copy Markdown**, **Download `.md`**, **Download `.json`**, and **Print / Save PDF** (`window.print()`).
- [x] **AC-3:** **GIVEN** `src/spechatch/incubator/static/board.css`, **WHEN** printing or saving a report as PDF (`@media print`), **THEN** board chrome and interactive filter toolbars are hidden and the report renders cleanly with `overflow: visible` and high-contrast print styling.
- [x] **AC-4:** **GIVEN** the full test suite and quality gates, **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all tests (including new assertions in `tests/test_board_ui_and_cli.py`) and specs pass with zero regressions or findings.

## 4. Edge Cases, Empty States & Error Handling

- **Empty report / zero records:** Displays a centered `.sh-empty` or zero-count KPIs cleanly without JS exceptions.
- **API errors (`401`, `403`, `422`, network failure):** Displays an inline `.sh-report-error` banner with the server's `detail` message (via `textContent`) and allows retrying.
- **Clipboard fallback:** If `navigator.clipboard` is unavailable in non-HTTPS contexts, gracefully falls back to `document.execCommand("copy")` on a temporary off-screen `<textarea>`.

## 5. Clarifications / Open Questions

- None.
