---
id: E-0014
kind: epic
title: Live Spec Board Reports Hub (Roadmap Summaries, Retrospectives, Changelogs,
  and Spec Briefs)
status: done
created: 2026-12-29 13:45
updated: '2026-12-29 15:47'
tests:
  required: true
  paths:
  - tests/test_board_reports.py
  - tests/test_board_ui_and_cli.py
  - tests/test_concurrent_mcp_incubator_simulation.py
promoted_from: BS-0018
---
# E-0014 — Live Spec Board Reports Hub (Roadmap Summaries, Retrospectives, Changelogs, and Spec Briefs)

## 1. Goal

Expose SpecHatch's deterministic, zero-LLM reporting engines (`roadmap summarize`, `retro`, `changelog`, `estimate calibrate`, and `understand`) directly inside both the **Local** (`spechatch board --local`) and **Live Team Incubator** (`spechatch board`) Spec Boards via a read-only **Reports** tab and Inspector Drawer brief view, enabling PMs, Engineering Managers, Founders, and stakeholders to generate, inspect, copy, download, and print reports from the browser without CLI access.

## 2. Scope & Non-Goals

### In Scope
- **`HF-0032`:** Include all built-in spec kinds (including `code-review`) plus dynamic node kinds in the Live Spec Board **All Kinds** `<select>` filter dropdown (`board.js`).
- **`HF-0033`:** Center `.sh-empty` empty-state messages across the full grid width (`grid-column: 1 / -1`) in the Live Spec Board **Decisions** and **Lessons** views (`board.css`).
- **`HF-0034`:** Preserve frontmatter `created:` / `updated:` timestamps on Incubator roadmap sync and auto-refresh Board Report `From` / `To` date filters (`Window: Custom`).
- **`000152` (`5 pts`):** Shared pure-data/DB-row report adapter engine (`src/spechatch/board_reports.py`) + strict Pydantic `POST /api/spechatch/v1/projects/{slug}/board/reports` (`BoardReportRequest`, `extra="forbid"`, zero query params) in both `board_local.py` and `incubator/routes_board.py` covering `roadmap_summary`, `retro`, `changelog`, and `estimate_calibrate`, enforcing RBAC and `X-SpecHatch-Board: 1` CSRF protection.
- **`000153` (`5 pts`, depends on `000152`):** Zero-XSS 5th top-level `Reports` tab (`Board | Graph | Decisions | Lessons | Reports`) in `board.js` (pure DOM APIs, zero `innerHTML`) with interactive filters, structured KPI/table views, Markdown preview, Copy Markdown, Download `.md`/`.json`, and Print/Save PDF (`@media print` in `board.css`).
- **`000154` (`3 pts`, depends on `000153`):** `understand` spec brief support (`Technical` / `Non-Technical`) in both `Reports` and the Inspector Drawer (full local Markdown in `--local` mode; synced `SpecLedgerRow` metadata in Incubator mode with no Alembic migration required) + multi-DB concurrency tests (`DEC-0001`: SQLite, PostgreSQL, MySQL, MariaDB) in `tests/test_concurrent_mcp_incubator_simulation.py`.

### Out of Scope
- Any write/mutation operations from the `Reports` tab (remains 100% read-only; zero split-brain between Incubator DB and local Git).
- LLM API keys, external PDF libraries, or new runtime dependencies.
- Org-wide `/ui/portfolio` roll-up reports (deferred to `BS-0016`).

## 3. Shared Architecture & Contracts

- **Single Typed Endpoint:** `POST /api/spechatch/v1/projects/{slug}/board/reports` accepting `BoardReportRequest` (`extra="forbid"`, zero query params) and returning a typed `BoardReportResponse` (`report_type`, `title`, `generated_at`, `source_mode`, `markdown`, `payload`).
- **Dual-Mode Parity:** Identical request/response schema and RBAC/CSRF/CSP guarantees in `src/spechatch/board_local.py` (local filesystem specs) and `src/spechatch/incubator/routes_board.py` (Incubator SQL ledger rows).
- **Zero-XSS Frontend Contract:** All report tables, cards, Markdown previews, and Inspector briefs in `board.js` MUST use `document.createElement` / `textContent` exclusively (zero `innerHTML`).

## 4. Integration Acceptance Criteria

- [x] **AC-1:** **GIVEN** both Local (`board_local.py`) and Live Team Incubator (`routes_board.py`) Spec Boards with synced specs, decisions, and lessons, **WHEN** a user submits typed `POST /api/spechatch/v1/projects/{slug}/board/reports` requests for `roadmap_summary`, `retro`, `changelog`, `estimate_calibrate`, and `understand`, **THEN** both backends enforce RBAC/CSRF, reject unknown fields (`422`), and return deterministic, schema-identical JSON + Markdown reports.
- [x] **AC-2:** **GIVEN** the browser Live Spec Board UI (`board.js` / `board.css`), **WHEN** a stakeholder opens the `Reports` tab or toggles `Brief` in the Inspector Drawer, **THEN** all report views render safely via pure DOM APIs (zero `innerHTML`) with working Copy Markdown, Download `.md`/`.json`, and `@media print` PDF export.
- [x] **AC-3:** **GIVEN** the full test suite and quality gates including multi-DB concurrency (`DEC-0001`), **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all tests across SQLite, PostgreSQL, MySQL, and MariaDB pass with zero regressions or findings.

## Origin

> Promoted from `BS-0018` ([specs/brainstorms/BS-0018-live-spec-board-reports-hub-roadmap-summaries-retrospectives.md](specs/brainstorms/BS-0018-live-spec-board-reports-hub-roadmap-summaries-retrospectives.md)) on 2026-12-29 13:45.
