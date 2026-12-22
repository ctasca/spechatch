# 000125 — Atomic Tasks

- [x] **T1 — Generalize collapsible columns to `done`, `deferred`, and `wont_fix` in `board.js` and `board.css`:** Add `COLLAPSIBLE_STATUSES`, `state.collapsedCols` (with `doneCollapsed` sync), `isColumnCollapsed` / `setColumnCollapsed`, `.sh-col-collapse-btn` with `aria-expanded` / `aria-label`, and `.st-deferred` styling.
- [x] **T2 — Add automated tests and verify quality gates:** Add `test_board_collapsible_wont_fix_and_deferred_columns` in `tests/test_board_ui_and_cli.py` and run `make lint`, `make typecheck`, and `spechatch_test_run`.
