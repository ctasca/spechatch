# Plan — 000152: Shared Board Reports Engine and Typed `POST` Board Reports API

## 1. Architecture Overview

Introduce `src/spechatch/board_reports.py` as a single, zero-LLM report orchestration layer shared by both `board_local.py` (stdlib `ThreadingHTTPServer`) and `incubator/routes_board.py` (FastAPI).

- **Request / Response Contract:**
  - `BoardReportRequest(BaseModel)` with `model_config = ConfigDict(extra="forbid")`.
  - `BoardReportResponse(BaseModel)` with `report_type`, `title`, `generated_at`, `source_mode`, `markdown`, `payload`.
  - `BoardReportError(ValueError)` for domain validation errors (mapped to `422`).
- **Local Mode (`generate_local_board_report`):**
  - Reuses `build_roadmap_summary` + `render_summary_markdown`, `build_retro_report` + `render_retro_markdown`, `build_changelog` + `render_changelog_markdown`, and `build_calibration_anchors` + `render_calibration_markdown`.
- **Incubator Mode (`generate_incubator_board_report`):**
  - Maps `SpecLedgerRow`, `DecisionLedgerRow`, `LessonLedgerRow`, and `SpecLink` directly into `RoadmapSummaryReport`, `RetroReport`, `ChangelogReport`, and `CalibrationReport` models, then calls the exact same `render_*_markdown` functions.
  - Zero filesystem access, zero Alembic migrations, zero duplicated Markdown formatting.

## 2. File Touchpoints

1. **`src/spechatch/board_reports.py` (new):** Schemas, `render_calibration_markdown`, `generate_local_board_report`, `generate_incubator_board_report`.
2. **`src/spechatch/board_local.py`:** Add `do_POST` for `POST /api/spechatch/v1/projects/{slug}/board/reports` with 64 KiB body limit, JSON parsing, `BoardReportRequest` validation, and security headers.
3. **`src/spechatch/incubator/routes_board.py`:** Add `POST /api/spechatch/v1/projects/{slug}/board/reports` with dual cookie+CSRF / Bearer RBAC auth and security headers.
4. **`tests/test_board_reports.py` (new):** Unit + HTTP/API tests covering local server, Incubator `TestClient`, RBAC, CSRF, strict Pydantic `422`, empty states, and all 4 report types.

## 3. Verification Strategy

- `make format && make lint && make typecheck`
- `spechatch_test_run` (verify `tests/test_board_reports.py` and all existing 621+ tests pass with `0` regressions)
- `uv run --no-sync spechatch verify` (verify `0` findings in strict mode)
