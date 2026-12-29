# Plan — 000153: Zero-XSS Live Spec Board Reports Tab UI, Exports, and Print Styling

## 1. Architecture Overview

Extend the existing vanilla-JS, zero-dependency Live Spec Board (`board.js` + `board.css`) with a 5th `Reports` tab backed by `POST /api/spechatch/v1/projects/{slug}/board/reports` (shipped in `000152`).

- **State Management (`board.js`):**
  - Add `state.reports` holding selected report type, filters, loading/error status, latest `BoardReportResponse`, and transient `copied` feedback.
- **Network Layer (`fetchBoardReport`):**
  - Build a clean JSON request body containing only fields valid for `BoardReportRequest` (omitting empty strings so Pydantic defaults apply cleanly).
  - Send `POST /api/spechatch/v1/projects/${encodeURIComponent(state.slug)}/board/reports` with `X-SpecHatch-Board: 1` and `credentials: "same-origin"`.
- **Rendering (`renderReportsView`):**
  - Pure DOM construction (`el()`, `textContent`, zero `innerHTML`).
  - Dedicated structured renderers: `renderRoadmapSummaryReport`, `renderRetroReport`, `renderChangelogReport`, `renderCalibrationReport`, followed by a clean `<pre class="sh-report-md">` Markdown preview.
- **Exports & Print:**
  - `copyTextToClipboard(md)`, `downloadReportFile(filename, content, mime)`, and `window.print()`.
  - `@media print` block in `board.css` hiding nav/filter chrome and formatting report cards/tables cleanly for PDF export.

## 2. File Touchpoints

1. **`src/spechatch/incubator/static/board.js`:** Add `ICONS.reports`, `state.reports`, `fetchBoardReport`, export helpers, `renderReportsView`, and wire `"reports"` into header switcher & `render()`.
2. **`src/spechatch/incubator/static/board.css`:** Add `.sh-reports` layout, KPI cards, tables, error banner, Markdown preview, and `@media print` rules.
3. **`tests/test_board_ui_and_cli.py`:** Add `test_board_reports_tab_zero_xss_exports_and_print_css`.

## 3. Verification Strategy

- `make format && make lint && make typecheck`
- `spechatch_test_run`
- `uv run --no-sync spechatch verify`
