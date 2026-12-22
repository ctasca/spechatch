# 000125 — Technical Plan

## 1. Architecture & Modules

Purely client-side update in the shared Spec Board static assets, automatically applying to both Incubator-hosted boards and `--local` offline boards:

- **`src/spechatch/incubator/static/board.js`**
  - Add `"deferred"` to `STATUS_CLASSES` and `STATUS_HEX` (`"#64748b"`).
  - Add `COLLAPSIBLE_STATUSES = new Set(["done", "deferred", "wont_fix"])`.
  - Add `collapsedCols: {}` to `state` alongside existing `doneCollapsed: null`.
  - Add helpers:
    - `isColumnCollapsed(st, items)`: returns `false` if `!COLLAPSIBLE_STATUSES.has(st)`; initializes `state.collapsedCols[st]` on first render (`items.length > 10` for `"done"`, `true` for `"deferred"` and `"wont_fix"`), keeping `state.doneCollapsed` synced when `st === "done"`.
    - `setColumnCollapsed(st, collapsed)`: updates `state.collapsedCols[st] = Boolean(collapsed)` and mirrors `state.doneCollapsed` when `st === "done"`.
  - Update `renderBoardView(container, nodes)`:
    - Compute `isCollapsible = COLLAPSIBLE_STATUSES.has(st)` and `collapsed = isColumnCollapsed(st, items)`.
    - For `isCollapsible`, render `.sh-col-actions` containing the Done-only sort button (`isDone && !collapsed`) and the collapse/expand button (`sh-btn sh-col-collapse-btn`, `+` / `-`, `aria-expanded`, `aria-label`, `title`, `ev.stopPropagation()`).
    - Attach click-to-expand on `col` when `collapsed` is true.
- **`src/spechatch/incubator/static/board.css`**
  - Add `.st-deferred` to the muted status color rule (`.st-deferred, .st-wont_fix, .st-abandoned, .st-superseded { --st-color: var(--st-muted); }`).

## 2. Data Contracts & Dependencies

- **No backend or schema changes:** Uses existing `statuses` and `nodes` fields returned by `/board/data`.
- **No new dependencies:** Pure vanilla ES6+ DOM APIs preserving strict zero-XSS and CSP compliance.

## 3. Test Strategy

- **`tests/test_board_ui_and_cli.py`**
  - Add `test_board_collapsible_wont_fix_and_deferred_columns` verifying:
    - `COLLAPSIBLE_STATUSES`, `"deferred"`, `"wont_fix"`, `collapsedCols`, `isColumnCollapsed`, `setColumnCollapsed`, `sh-col-collapse-btn`, and `aria-expanded` in `board.js`.
    - `.st-deferred` in `board.css`.
    - Zero-XSS compliance and clean serving via local loopback board server.
  - Run `make lint`, `make typecheck`, and `spechatch_test_run`.
