# 000123 — Atomic Tasks

- [x] **T1 — Implement Done column Spec ID ASC/DESC sort in `board.js` and `board.css`:** Add `state.doneSort` (default `"desc"`), `compareSpecIds(a, b, direction)` natural comparator, `.sh-col-actions` + `.sh-col-sort-btn` toggle control in the Done column header (hidden when collapsed, preserving state across filters/views/SSE), and dark/light theme CSS styling.
- [x] **T2 — Add automated tests and verify quality gates:** Add/update tests in `tests/test_board_ui_and_cli.py` covering Done column sort tokens, CSS rules, zero-XSS compliance, and local board asset serving; run `make lint`, `make typecheck`, and `spechatch_test_run`.
