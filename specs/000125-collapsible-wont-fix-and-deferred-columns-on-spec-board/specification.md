---
id: '000125'
kind: spec
title: Collapsible Wont Fix and Deferred Columns on Spec Board
status: done
depends_on:
- '000122'
version: 0.114.0
created: 2026-12-22 14:25
updated: '2026-12-22 14:29'
tests:
  required: true
  files:
  - tests/test_board_ui_and_cli.py
---

# 000125 — Collapsible Wont Fix and Deferred Columns on Spec Board

## 1. Intent & Problem

On the Live Spec Board (`spechatch board`), the **Done** column supports collapsing into a compact 52px vertical strip so active workflow columns (`draft`, `clarified`, `approved`, `in_progress`, `in_review`, `blocked`) remain easy to scan without excessive horizontal scrolling. However, the closed/low-priority **`deferred`** and **`wont_fix`** columns currently always render at full 300px width, consuming 600px of horizontal space even when empty or rarely inspected.

Making both **`deferred`** and **`wont_fix`** collapsible using the same interaction pattern as **`done`** (`-` / `+` toggle button in the column header, click-anywhere-to-expand when collapsed, vertical label + count pill) keeps the board compact and consistent across Incubator and `--local` offline modes.

## 2. Scope & Non-Goals

### In Scope
- Define `COLLAPSIBLE_STATUSES = new Set(["done", "deferred", "wont_fix"])` in `src/spechatch/incubator/static/board.js`.
- Generalize per-column collapse state (`state.collapsedCols` map keyed by status name, while keeping `state.doneCollapsed` synchronized for `"done"` backward compatibility) with helpers `isColumnCollapsed(st, items)` and `setColumnCollapsed(st, value)`.
- Default collapse behavior on initial render:
  - `done`: auto-collapses when `items.length > 10` (existing behavior preserved).
  - `deferred` and `wont_fix`: default to collapsed (`true`) on initial render so active columns stay prominent, while displaying their status dot, vertical label, count pill, and `+` button.
- Render a `-` / `+` collapse/expand toggle button (`sh-btn sh-col-collapse-btn`, with descriptive `title`, `aria-label`, and `aria-expanded`) inside `.sh-col-actions` for every status in `COLLAPSIBLE_STATUSES`, and allow clicking anywhere on a collapsed column to expand it.
- Preserve per-column collapse state across filter changes, view switches (`Board` / `Graph` / `Decisions`), manual refresh, SSE updates, and `--local` live polling refreshes.
- Keep the `ID ↓` / `ID ↑` sort toggle (`000123`) scoped strictly to `done` (not shown on `deferred` or `wont_fix`).
- Add automated test coverage in `tests/test_board_ui_and_cli.py` verifying collapsible column tokens, zero-XSS compliance, and local board asset serving.

### Out of Scope
- Making active/open columns (`draft`, `clarified`, `approved`, `in_progress`, `in_review`, `blocked`) or `abandoned` collapsible.
- Adding Spec ID sort controls to `deferred` or `wont_fix`.
- Cross-session `localStorage` persistence or backend API/schema changes.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the Spec Board is open in Board view with `done`, `deferred`, and `wont_fix` columns present, **WHEN** the board renders initially, **THEN** `deferred` and `wont_fix` render with the `.sh-col.collapsed` 52px vertical strip (showing status dot, vertical column name, item count pill, and `+` expand button with `aria-expanded="false"`), while `done` retains its existing initial auto-collapse threshold (`items.length > 10`).
- [x] **AC-2:** **GIVEN** the `deferred` or `wont_fix` column is collapsed, **WHEN** the user clicks its `+` toggle button or anywhere on the collapsed column strip, **THEN** only that column expands to full 300px width displaying its cards and a `-` collapse button (`aria-expanded="true"`), and clicking `-` collapses it back to the 52px vertical strip without affecting any other column.
- [x] **AC-3:** **GIVEN** the user has toggled the collapsed/expanded state of `done`, `deferred`, or `wont_fix`, **WHEN** the user applies filters (search, epic, kind, regressed, leased), switches views (`Board` / `Graph` / `Decisions`), or receives a manual refresh, SSE update, or `--local` poll refresh, **THEN** each column's user-selected collapsed/expanded state is preserved independently.
- [x] **AC-4:** **GIVEN** the `done` column is expanded alongside `deferred` and `wont_fix`, **WHEN** all three columns render, **THEN** `done` still renders its `ID ↓` / `ID ↑` sort toggle (`000123`) next to `-`, while `deferred` and `wont_fix` render only their `-` / `+` collapse toggle inside `.sh-col-actions` and non-collapsible columns render no collapse button.
- [x] **AC-5:** **GIVEN** the updated `board.js` static asset, **WHEN** audited by the test suite and served via Incubator or `--local` offline mode, **THEN** zero unsafe DOM sinks (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, inline handlers) exist and strict CSP compliance is preserved.

## 4. Edge Cases, Empty States & Error Handling

- **Empty `deferred` or `wont_fix` column (`0` items):** Renders cleanly in collapsed state showing `0` in the count pill; expanding it displays an empty `.sh-col-body` without runtime errors.
- **Custom project statuses without `deferred` or `wont_fix`:** If a project's `spechatch.project.yml` omits `deferred` or `wont_fix`, `COLLAPSIBLE_STATUSES` simply skips them with no errors.
- **Click propagation on `-` / `+` button:** The toggle button calls `ev.stopPropagation()` so clicking `+` on a collapsed column does not double-toggle via the column's expand click listener.
- **Status styling for `deferred`:** Ensure `deferred` has a clean muted status dot/border class in `board.js` (`STATUS_CLASSES` / `STATUS_HEX`) and `board.css` (`.st-deferred`) matching `wont_fix` / `abandoned` rather than falling back to `.st-custom` accent purple.

## 5. Clarifications / Open Questions

- None. Default initial state (`deferred` and `wont_fix` collapsed; `done` auto-collapsed when `> 10` items), independent per-column persistence, and zero-XSS rules are fully specified.
