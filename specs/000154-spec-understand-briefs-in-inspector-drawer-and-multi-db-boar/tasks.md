# 000154 — Atomic Tasks

- [x] **T1 — Add `understand` brief support to `src/spechatch/board_reports.py`:** Extend `BoardReportRequest` (`spec_id`, `brief_audience`), wire Local (`understand_spec`) and Incubator (ledger-synthesized `UnderstandingReport`) generators through `render_understanding_report`.
- [x] **T2 — Add `understand` to the Reports tab and `Brief` (`Non-Technical` / `Technical`) toggle to the Inspector Drawer in `board.js` / `board.css`:** Pure DOM APIs (zero `innerHTML`) with on-demand fetch + Copy Brief.
- [x] **T3 — Add `understand` tests and multi-DB concurrency (`DEC-0001`) coverage:** Update `tests/test_board_reports.py`, `tests/test_board_ui_and_cli.py`, and `tests/test_concurrent_mcp_incubator_simulation.py`, then run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch verify`.
