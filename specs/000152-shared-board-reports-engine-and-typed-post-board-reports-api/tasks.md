# 000152 — Atomic Tasks

- [x] **T1 — Implement `src/spechatch/board_reports.py`:** Create `BoardReportRequest` (`extra="forbid"`), `BoardReportResponse`, `BoardReportError`, `render_calibration_markdown`, `generate_local_board_report`, and `generate_incubator_board_report` covering `roadmap_summary`, `retro`, `changelog`, and `estimate_calibrate`.
- [x] **T2 — Wire `POST /api/spechatch/v1/projects/{slug}/board/reports` in `board_local.py` and `incubator/routes_board.py`:** Add strict JSON/Pydantic validation, security headers, and Incubator RBAC + cookie CSRF (`X-SpecHatch-Board: 1`) enforcement.
- [x] **T3 — Add comprehensive tests in `tests/test_board_reports.py` and verify all gates:** Cover all 4 report types in both local and Incubator modes, empty states, RBAC/CSRF (`401`/`403`), `extra="forbid"` & invalid date range (`422`), then run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch verify`.
