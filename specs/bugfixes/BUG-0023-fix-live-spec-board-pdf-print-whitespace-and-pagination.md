---
id: BUG-0023
kind: bugfix
title: Fix Live Spec Board PDF Print Whitespace and Pagination
status: done
version: 0.143.2
created: 2027-01-02 10:25
updated: '2027-01-02 10:33'
scope:
  - src/spechatch/incubator/static/board.css
  - src/spechatch/incubator/static/board.js
  - tests/test_board_ui_and_cli.py
tests:
  required: true
  paths:
    - tests/test_board_ui_and_cli.py
---

# BUG-0023 — Fix Live Spec Board PDF Print Whitespace and Pagination

## 1. Bug Summary & Reproduction Steps

1. Open the Live Spec Board (`spechatch board` or `spechatch board --local`) and navigate to the **Reports** tab.
2. Generate a multi-row report (for example, `Roadmap Summary (stakeholders)` on a repository with 50+ specs).
3. Click **Print / Save PDF** (`window.print()`).
4. **Observed defect:**
   - Page 1 contains only the header and KPI cards followed by ~75% blank whitespace.
   - Page 2 contains only the `Shipped Highlights (N)` heading inside a card border followed by ~90% blank whitespace; the table is pushed onto Page 3.
   - A second nearly empty page appears before the `Markdown Preview` raw `<pre>` block (heading alone on one page, raw Markdown pushed to the next page), adding 7–8 redundant pages of raw unformatted Markdown to the exported PDF.
   - Narrow metadata columns (`ID`, `Version`, `Updated`) wrap mid-token (`BUG-` / `0022`, `2027-01-` / `02`), doubling row height and inflating total page count.

## 2. Root Cause

In `src/spechatch/incubator/static/board.css` (`@media print`), `break-inside: avoid;` is applied to large multi-page container elements (`.sh-report-section`, `.sh-report-table-wrap`, `.sh-report-list`, and `.sh-report-md`). When any container exceeds a single printable page height:
1. Chromium/WebKit print pagination pushes `.sh-report-section` off Page 1 to try to keep it intact, leaving Page 1 mostly blank.
2. Because `.sh-report-table-wrap` and `.sh-report-md` also declare `break-inside: avoid`, the browser strands the section `<h3>` heading on a nearly empty page and pushes the table/`<pre>` onto the following page.
3. The raw `Markdown Preview` section (`sh-report-section` containing `<pre class="sh-report-md">`) is not hidden in `@media print`, even though every report type already renders a structured print view above it and dedicated **Copy Markdown** / **Download .md** buttons exist.
4. Report table metadata cells (`ID`, `Spec ID`, `Kind`, `Version`, `Updated`, `Date`, `Status`, `Tasks`, `Card`) lack `white-space: nowrap`, causing dates and hyphenated IDs to wrap onto two lines in print.

## 3. Proposed Fix

1. **Fix print pagination rules in `src/spechatch/incubator/static/board.css` (`@media print`):**
   - Remove `break-inside: avoid` from multi-page containers (`.sh-report-section`, `.sh-report-table-wrap`, `.sh-report-list`, `.sh-report-md`) and explicitly set `break-inside: auto; page-break-inside: auto;` so content flows naturally starting immediately below the KPI grid on Page 1.
   - Keep `break-inside: avoid; page-break-inside: avoid;` strictly on compact atomic items (`.sh-report-kpi`, `.sh-report-table tr`, `.sh-report-list li`).
   - Add `break-after: avoid; page-break-after: avoid;` on `.sh-report-section h3` so section headings stay attached to the first rows of their table/list and never appear orphaned on a blank page.
   - Ensure `.sh-report-table thead { display: table-header-group; }` and use compact print spacing/padding so tables paginate cleanly.
   - Hide `.sh-report-md-section` in `@media print` (`display: none !important;`) so Print / Save PDF outputs only the clean structured report (while preserving the Markdown Preview section on screen).
   - Add `.sh-col-nowrap { white-space: nowrap; }` in `board.css` for compact metadata columns.
2. **Tag Markdown Preview section & narrow table columns in `src/spechatch/incubator/static/board.js`:**
   - Add the `sh-report-md-section` class to the `Markdown Preview` `<section>` so `@media print` can hide it cleanly without affecting screen rendering.
   - In `makeReportTable()`, tag compact metadata columns (`ID`, `Spec ID`, `Kind`, `Version`, `Updated`, `Date`, `Status`, `Tasks`, `Card`) with `sh-col-nowrap` so IDs and ISO dates never wrap awkwardly in print or narrow viewports.
3. **Add regression tests in `tests/test_board_ui_and_cli.py`:**
   - Assert `@media print` does not apply `break-inside: avoid` to `.sh-report-section`, `.sh-report-table-wrap`, `.sh-report-list`, or `.sh-report-md`, applies `break-inside: auto` to those containers, keeps `break-inside: avoid` on `.sh-report-kpi` and `.sh-report-table tr`, sets `break-after: avoid` on `.sh-report-section h3`, hides `.sh-report-md-section` in print, and styles `.sh-col-nowrap` with `white-space: nowrap`.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** `src/spechatch/incubator/static/board.css` `@media print` rules, **WHEN** a multi-page Live Spec Board report is printed or exported to PDF, **THEN** multi-page containers (`.sh-report-section`, `.sh-report-table-wrap`, `.sh-report-list`, `.sh-report-md`) use `break-inside: auto`, section headings (`.sh-report-section h3`) use `break-after: avoid`, and only compact items (`.sh-report-kpi`, `.sh-report-table tr`, `.sh-report-list li`) use `break-inside: avoid` so no near-empty pages are produced.
- [x] **AC-2:** **GIVEN** `src/spechatch/incubator/static/board.js` and `board.css`, **WHEN** a report is printed or exported to PDF, **THEN** the raw `Markdown Preview` section carries `.sh-report-md-section` and is hidden in `@media print` (`display: none !important;`) while remaining visible on screen.
- [x] **AC-3:** **GIVEN** `makeReportTable()` in `board.js` and `board.css`, **WHEN** report tables render compact metadata columns (`ID`, `Spec ID`, `Kind`, `Version`, `Updated`, `Date`, `Status`, `Tasks`, `Card`), **THEN** those cells receive `.sh-col-nowrap` (`white-space: nowrap`) so dates and hyphenated spec IDs stay on a single line, and automated regression assertions in `tests/test_board_ui_and_cli.py` pass with 0 regressions.
