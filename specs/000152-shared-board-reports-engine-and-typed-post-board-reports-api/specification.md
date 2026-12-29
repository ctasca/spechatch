---
id: '000152'
kind: spec
title: Shared Board Reports Engine and Typed POST Board Reports API (Local and Incubator)
status: done
epic_id: E-0014
version: 0.136.0
estimate: 5
created: 2026-12-29 13:45
updated: '2026-12-29 14:21'
scope:
- src/spechatch/board_reports.py
- src/spechatch/board_local.py
- src/spechatch/incubator/routes_board.py
- tests/test_board_reports.py
tests:
  required: true
  paths:
  - tests/test_board_reports.py
  - tests/test_board_ui_and_cli.py
  - tests/test_incubator_board_backend.py
---
# 000152 — Shared Board Reports Engine and Typed `POST` Board Reports API (Local and Incubator)

## 1. Intent & Problem

Slice 1/3 of Epic `E-0014` (`BS-0018`, `5 pts`). SpecHatch's deterministic, zero-LLM reporting engines (`roadmap_summary`, `retro`, `changelog`, `estimate`) currently read local filesystem Markdown specs via `discover_specs()`. To power the Live Spec Board **Reports** tab in **both** Local mode (`spechatch board --local`) and Live Team Incubator mode (`spechatch board`, which has SQL rows rather than a local Git checkout), we need a shared pure-data/DB-row report engine (`src/spechatch/board_reports.py`) and a single typed read-only `POST /api/spechatch/v1/projects/{slug}/board/reports` endpoint implemented identically in `board_local.py` and `incubator/routes_board.py`.

## 2. Scope & Non-Goals

### In Scope
- **New module `src/spechatch/board_reports.py`:**
  - Strict Pydantic request schema `BoardReportRequest` (`ConfigDict(extra="forbid")`, zero query parameters):
    - `report_type: Literal["roadmap_summary", "retro", "changelog", "estimate_calibrate"]`
    - `audience: Literal["stakeholders", "engineering"] = "stakeholders"` (used by `roadmap_summary`, matching `SummaryAudience`)
    - `window: Literal["7d", "14d", "30d", "90d", "all"] | None = None` (used by `roadmap_summary` and `retro`)
    - `date_from: str | None = None` and `date_to: str | None = None` (`YYYY-MM-DD`, validated via `parse_iso_date`; mutually validated so `date_from <= date_to`)
    - `epic_id: str | None = None` (optional epic filter for `roadmap_summary` / `retro`)
    - `version: str | None = None` (optional version filter for `changelog`)
    - `include_unreleased: bool = False` (optional for `changelog`)
    - `limit_per_card: int = Field(default=3, ge=1, le=20)` (optional for `estimate_calibrate`)
  - Strict Pydantic response schema `BoardReportResponse`:
    - `report_type: str`
    - `title: str`
    - `generated_at: str` (UTC ISO-8601)
    - `source_mode: Literal["local", "incubator"]`
    - `markdown: str` (rendered via the existing deterministic Markdown renderers + `render_calibration_markdown`)
    - `payload: dict[str, Any]` (structured report data for UI cards/tables & JSON download)
  - `generate_local_board_report(config, cwd, req)` — delegates to `build_roadmap_summary`, `build_retro_report`, `build_changelog`, and `build_calibration_anchors` + their Markdown renderers.
  - `generate_incubator_board_report(project, spec_rows, decision_rows, lesson_rows, link_rows, req)` — builds the exact same `RoadmapSummaryReport`, `RetroReport`, `ChangelogReport`, and `CalibrationReport` models from Incubator SQL rows and renders them through the exact same Markdown renderers (zero duplicated formatting).
- **Local Board (`src/spechatch/board_local.py`):**
  - Add `do_POST` handling `POST /api/spechatch/v1/projects/{slug}/board/reports`.
  - Enforce max body size (`64 KiB`), JSON parsing (`400` on invalid JSON), Pydantic validation (`422` on invalid/unknown fields or invalid date range), and existing security headers (`X-Content-Type-Options`, `Cache-Control: no-store`, `CORP`).
- **Incubator Board (`src/spechatch/incubator/routes_board.py`):**
  - Add `@router.post("/api/spechatch/v1/projects/{slug}/board/reports", response_model=BoardReportResponse)`.
  - Enforce existing project-scoped cookie or Bearer API-key authentication (`assert_project_access(..., role="viewer")`) AND require `X-SpecHatch-Board: 1` CSRF guard header (`403 Forbidden` if missing) when authenticated via board session cookie.
  - Return `422 Unprocessable Entity` on invalid/unknown request fields or invalid date ranges (`BoardReportError` / `RoadmapSummaryError` / `ChangelogError`).
- **Comprehensive tests (`tests/test_board_reports.py`):**
  - Unit tests for all 4 report types in both `local` and `incubator` modes (verifying schema parity and deterministic Markdown output).
  - HTTP/API tests against both `create_local_board_server` and FastAPI Incubator `TestClient` covering auth (`401`/`403`), CSRF guard (`403` without `X-SpecHatch-Board: 1` on cookie auth, `200` with header or Bearer token), strict `extra="forbid"` validation (`422`), invalid date range (`422`), and all 4 report types (`200`).

### Out of Scope
- Browser `Reports` tab UI (`board.js` / `board.css`) — implemented in `000153`.
- `understand` spec briefs & Inspector Drawer toggle + multi-DB concurrency tests — implemented in `000154`.
- Any write/mutation operations or Alembic schema migrations.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `BoardReportRequest` in `src/spechatch/board_reports.py`, **WHEN** validated with unknown fields, invalid `report_type`, or `date_from > date_to`, **THEN** strict Pydantic validation (`extra="forbid"`) rejects the request with `422` and zero query parameters are read.
- [x] **AC-2:** **GIVEN** a local workspace served by `create_local_board_server`, **WHEN** `POST /api/spechatch/v1/projects/{slug}/board/reports` is called for each of `roadmap_summary`, `retro`, `changelog`, and `estimate_calibrate`, **THEN** it returns `200 OK` with a valid `BoardReportResponse` (`source_mode="local"`, deterministic `markdown`, and structured `payload`).
- [x] **AC-3:** **GIVEN** a Team Incubator server with synced `SpecLedgerRow`, `DecisionLedgerRow`, `LessonLedgerRow`, and `SpecLink` rows, **WHEN** `POST /api/spechatch/v1/projects/{slug}/board/reports` is called with valid board cookie + `X-SpecHatch-Board: 1` (or Bearer API key), **THEN** it enforces RBAC & CSRF (`401`/`403` when missing/invalid) and returns `200 OK` with a schema-identical `BoardReportResponse` (`source_mode="incubator"`) rendered through the shared Python renderers.
- [x] **AC-4:** **GIVEN** the full test suite and quality gates, **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all tests (including `tests/test_board_reports.py`) and specs pass with zero regressions or findings.

## 4. Edge Cases, Empty States & Error Handling

- **Empty project (0 specs / 0 decisions / 0 lessons / 0 estimated specs):** All 4 report types return `200 OK` with valid empty metrics and clean Markdown (never `500`).
- **Date window precedence:** If `date_from` or `date_to` is provided, use explicit ISO dates; otherwise if `window` is `"7d" | "14d" | "30d" | "90d"`, compute `date_from = today - timedelta(days=N)`. `"all"` or `None` means unbounded.
- **Invalid `window` / `date_from > date_to` / unknown `version`:** Return `422 Unprocessable Entity` with a clear error message.
- **Cookie CSRF vs. Bearer auth:** On Incubator `POST .../board/reports`, if `Authorization: Bearer ...` is absent (cookie-authenticated browser session), `X-SpecHatch-Board: 1` is mandatory (`403` if missing).
- **Oversized local POST body:** Reject `Content-Length > 65536` with `413` (`Request Entity Too Large`) and malformed JSON with `400`.

## 5. Clarifications / Open Questions

- None — all contracts, security rules, and report schemas are fully specified.
