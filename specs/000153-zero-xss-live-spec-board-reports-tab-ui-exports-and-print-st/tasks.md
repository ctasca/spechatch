# 000153 — Atomic Tasks

- [x] **T1 — Add `Reports` tab, typed `POST .../board/reports` client, and zero-XSS report renderers in `board.js`:** Wire the 5th tab (`Reports`), contextual filter controls for all 4 report types, structured DOM views, Markdown preview, Copy Markdown, Download `.md`/`.json`, and Print/Save PDF.
- [x] **T2 — Add Reports layout and `@media print` stylesheet rules in `board.css`:** Style report controls, KPI grids, tables, badges, Markdown preview, error banners, and clean high-contrast print/PDF output.
- [x] **T3 — Add regression tests in `tests/test_board_ui_and_cli.py` and verify all gates:** Assert `Reports` tab, `POST .../board/reports` + `X-SpecHatch-Board: 1`, zero `innerHTML`, export actions, and `@media print`, then run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch verify`.
