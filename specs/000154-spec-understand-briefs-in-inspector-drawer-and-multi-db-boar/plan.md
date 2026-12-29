# Plan — 000154: Spec `understand` Briefs in Inspector Drawer and Multi-DB Board Reports Concurrency

## 1. Architecture Overview

1. **Engine (`src/spechatch/board_reports.py`):**
   - Extend `BoardReportType` with `"understand"`, add `spec_id: str | None = None` and `brief_audience: Literal["technical", "non-technical"] = "non-technical"` to `BoardReportRequest`, and enforce `spec_id` presence when `report_type == "understand"`.
   - Local mode delegates to `understand_spec(config, cwd, spec_id)` + `render_understanding_report(report, audience=req.brief_audience, fmt="markdown")`.
   - Incubator mode builds `UnderstandingReport` from `SpecLedgerRow` (+ child rows for epics, matching `DecisionLedgerRow`s, and `SpecLink`s) and renders via the exact same `render_understanding_report(...)`.
2. **UI (`src/spechatch/incubator/static/board.js`, `board.css`):**
   - Add `"understand"` to the `Reports` tab (Spec ID dropdown + `Non-Technical` / `Technical` audience selector + structured brief section).
   - Add an on-demand **Spec Brief** section inside `renderDrawer()` with `Non-Technical` / `Technical` toggle buttons and a Copy Brief button (pure DOM APIs, zero `innerHTML`).
3. **Multi-DB Concurrency (`tests/test_concurrent_mcp_incubator_simulation.py`):**
   - Extend `_board_sse_and_poll_worker` to interleave `POST .../board/reports` (cookie + `X-SpecHatch-Board: 1`) alongside `/board/data` polling and 5-developer concurrent ledger writes, asserting `report_snapshots > 0` and zero errors.

## 2. Verification Strategy

- `node --check src/spechatch/incubator/static/board.js`
- `make format && make lint && make typecheck`
- `spechatch_test_run` (including `tests/test_board_reports.py`, `tests/test_board_ui_and_cli.py`, and `tests/test_concurrent_mcp_incubator_simulation.py`)
- `uv run --no-sync spechatch verify`
