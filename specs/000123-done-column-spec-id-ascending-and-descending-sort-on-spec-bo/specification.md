---
id: '000123'
kind: spec
title: Done Column Spec ID Ascending and Descending Sort on Spec Board
status: done
depends_on:
- '000122'
version: 0.112.0
created: 2026-12-22 13:45
updated: '2026-12-22 13:46'
tests:
  required: true
  files:
  - tests/test_board_ui_and_cli.py
---

# 000123 — Done Column Spec ID Ascending and Descending Sort on Spec Board

## 1. Intent & Problem

As a SpecHatch project matures, the **Done** column on the Live Spec Board (`spechatch board`, introduced in `000122`) accumulates dozens or hundreds of completed specifications, epics, bugfixes, and hotfixes. Currently, cards in the Done column are rendered strictly in payload arrival order with no way to reverse or order them by Spec ID. Users reviewing recently completed work must scroll to the bottom of the Done column, while users auditing historical specs from the beginning may want ascending order.

Adding a lightweight, zero-XSS **ASC / DESC sort by Spec ID** toggle directly in the Done column header lets users switch between newest-first (`DESC`) and oldest-first (`ASC`) ordering in one click, in both Incubator-backed and `--local` offline board modes.

## 2. Scope & Non-Goals

### In Scope
- Add a client-side sort state (`state.doneSort`, values `"desc"` | `"asc"`, default `"desc"`) in `src/spechatch/incubator/static/board.js`.
- Add a deterministic, natural/numeric-aware Spec ID comparator (`compareSpecIds`) that sorts a shallow copy of the Done column's filtered items without mutating `state.data.nodes`.
- Render a compact sort toggle button (`ID ↓` for `DESC`, `ID ↑` for `ASC`) in the **Done** column header alongside the existing collapse/expand (`-` / `+`) button, grouped inside a `.sh-col-actions` container.
- Hide the sort toggle button when the Done column is collapsed (52px vertical strip) while preserving `state.doneSort` across collapse/expand, filter changes, view switches, manual refresh, and live SSE updates.
- Style the `.sh-col-actions` container and `.sh-col-sort-btn` button in `src/spechatch/incubator/static/board.css` for both dark and light themes.
- Add automated test coverage in `tests/test_board_ui_and_cli.py` verifying the new Done column sort behavior, CSS hooks, and zero-XSS compliance.

### Out of Scope
- Sorting controls on non-Done columns (`draft`, `clarified`, `approved`, `in_progress`, `blocked`, etc.).
- Sorting by fields other than Spec ID (e.g., title, version, updated timestamp).
- Server-side sorting query parameters or changes to the `/board/data` API schema.
- Cross-session `localStorage` persistence (kept consistent with existing in-memory board UI state such as `theme` and `doneCollapsed`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the Spec Board is open in Board view with multiple specifications in the `done` column, **WHEN** the Done column renders initially (default `state.doneSort = "desc"`), **THEN** cards in the `done` column are ordered by Spec ID in descending natural order (e.g., `000122` before `000001`, `HF-0022` before `HF-0002`), and the Done column header displays a sort toggle button labeled `ID ↓` with `data-sort-dir="desc"` and an accessible `aria-label`.
- [x] **AC-2:** **GIVEN** the Done column is expanded and currently sorted `desc`, **WHEN** the user clicks the Done column sort toggle button, **THEN** `state.doneSort` toggles to `"asc"`, the Done column re-renders with cards ordered by Spec ID in ascending natural order (e.g., `000001` before `000122`), the button updates to `ID ↑` (`data-sort-dir="asc"`), and clicking the button again toggles back to `"desc"` without collapsing the column.
- [x] **AC-3:** **GIVEN** the user has selected a Done column sort direction (`asc` or `desc`), **WHEN** the user collapses and re-expands the Done column, applies search/epic/kind/health/lease filters, switches views (`Board` / `Graph` / `Decisions`), or receives a manual or SSE data refresh, **THEN** the selected `state.doneSort` direction is preserved and applied to the rendered Done column items, and the sort button is hidden while the Done column is collapsed.
- [x] **AC-4:** **GIVEN** the Done column contains heterogeneous Spec IDs (zero-padded numeric IDs like `000001`–`000122`, prefixed IDs like `E-0001`, `BUG-0002`, `BUG-0010`, `HF-0022`, or `DRAFT-...` IDs) or zero/one items, **WHEN** the Done column is sorted in either direction, **THEN** sorting is deterministic with natural numeric ordering, never mutates `state.data.nodes`, never affects other columns or views, and handles empty or single-item Done columns without runtime errors.
- [x] **AC-5:** **GIVEN** the updated `board.js` and `board.css` static assets, **WHEN** the Spec Board is served in either Incubator mode or `--local` offline mode and audited by the test suite, **THEN** zero unsafe DOM sinks (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, inline handlers) exist and strict CSP compliance is preserved.

## 4. Edge Cases, Empty States & Error Handling

- **Empty or single-item Done column:** The comparator and render loop handle `0` or `1` Done items cleanly without throwing; the sort button remains functional and toggles `state.doneSort` predictably.
- **Heterogeneous ID formats:** IDs with different prefixes (`000001`, `BUG-0002`, `BUG-0010`, `E-0009`, `HF-0022`, `DRAFT-20261222-foo`) are compared using `String(a.id || "").localeCompare(String(b.id || ""), undefined, { numeric: true, sensitivity: "base" })` with a deterministic string fallback tie-breaker so `BUG-0002` always sorts before `BUG-0010` in `ASC` order.
- **Missing or non-string `id` field:** Coerced safely via `String(node && node.id != null ? node.id : "")` so malformed payloads cannot throw `TypeError`.
- **Click propagation on collapsed/expanded header:** The sort button calls `ev.stopPropagation()` so clicking it never triggers parent click handlers on the column.
- **Narrow column header layout:** `.sh-col-actions` uses `flex-shrink: 0` and compact button padding so the column title, count badge, sort button, and collapse button fit comfortably within the 300px column width in both dark and light themes.

## 5. Clarifications / Open Questions

- None. All behaviors, defaults (`desc`), comparator semantics, collapsed-state visibility, and zero-XSS constraints are fully specified.
