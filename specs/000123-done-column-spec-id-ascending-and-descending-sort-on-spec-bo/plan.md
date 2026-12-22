# 000123 — Technical Plan

## 1. Architecture & Modules

This feature is purely client-side within the bundled Spec Board static assets, automatically benefiting both Incubator-hosted boards (`routes_board.py`) and offline local boards (`board_local.py`) with zero backend API or schema changes.

- **`src/spechatch/incubator/static/board.js`**
  - Add `doneSort: "desc"` to the top-level `state` object.
  - Add a pure helper `compareSpecIds(a, b, direction)` that performs natural numeric-aware comparison on `a.id` and `b.id` using `localeCompare(..., undefined, { numeric: true, sensitivity: "base" })` with a deterministic fallback tie-breaker, inverting the result when `direction === "desc"`.
  - Update `renderBoardView(container, nodes)`:
    - For `st === "done"`, sort a shallow copy of `items` (`items.slice().sort((a, b) => compareSpecIds(a, b, state.doneSort))`) before rendering cards.
    - Wrap the Done column header controls in a `.sh-col-actions` container.
    - When `!collapsed`, render the sort button (`button.sh-btn.sh-col-sort-btn`) with `type="button"`, `data-sort-dir={state.doneSort}`, `aria-label`, `title`, and text label (`"ID ↓"` for `"desc"`, `"ID ↑"` for `"asc"`). On click, call `ev.stopPropagation()`, toggle `state.doneSort` between `"desc"` and `"asc"`, and call `render()`.
    - Keep the existing collapse/expand (`+` / `-`) button inside `.sh-col-actions`.
- **`src/spechatch/incubator/static/board.css`**
  - Add `.sh-col-actions` flex layout (`display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0;`).
  - Add `.sh-col-sort-btn` compact styling (`padding: 3px 7px; font-size: 11px; font-family: ui-monospace, ...; white-space: nowrap;`) compatible with both `[data-theme="dark"]` and `[data-theme="light"]`.
  - Ensure `.sh-col.collapsed .sh-col-actions` stacks cleanly when collapsed.

## 2. Data Contracts & Dependencies

- **No backend or schema changes:** Uses the existing `id: str` field on every `BoardNode` returned by `/api/spechatch/v1/projects/{slug}/board/data` (both Incubator and `build_local_board_data`).
- **No new external dependencies:** Pure vanilla ES6+ DOM APIs (`createElement`, `textContent`) maintaining strict zero-XSS and CSP compliance (`script-src 'self'`, `style-src 'self'`).

## 3. Test Strategy

- **`tests/test_board_ui_and_cli.py`**
  - Extend `test_board_static_assets_zero_xss_and_enterprise_features` (and/or add a dedicated test `test_board_done_column_sort_assets_and_headers`) to verify:
    - Zero forbidden XSS patterns in `board.html` and `board.js`.
    - Presence of `doneSort`, `compareSpecIds`, `sh-col-sort-btn`, `sh-col-actions`, and `data-sort-dir` in `board.js` and corresponding `.sh-col-actions` / `.sh-col-sort-btn` rules in `board.css`.
    - Local loopback board server serves the updated `board.js` and `board.css` with strict CSP headers.
  - Run quality gates via canonical entrypoints (`make lint`, `make typecheck`, and `spechatch_test_run` / `make test`).
