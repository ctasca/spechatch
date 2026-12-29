---
id: BS-0018
kind: brainstorm
title: Live Spec Board Reports Hub (Roadmap Summaries, Retrospectives, Changelogs,
  and Spec Briefs)
status: done
created: 2026-12-29 10:52
updated: 2026-12-29 13:45
tests:
  required: false
estimate: 13
promoted_to: E-0014
---
# BS-0018 — Live Spec Board Reports Hub (Roadmap Summaries, Retrospectives, Changelogs, and Spec Briefs)

## 1. Problem

SpecHatch already provides deterministic, zero-LLM reporting commands in the CLI (`spechatch roadmap summarize`, `spechatch retro`, `spechatch changelog`, `spechatch understand`, `spechatch estimate calibrate`), but they are only accessible from a developer terminal.

Meanwhile, PMs, Engineering Managers, Founders, and non-technical stakeholders primarily interact with SpecHatch through the **Live Spec Board** (`spechatch board` / `spechatch board --local`). Without a browser-based reporting surface, stakeholders have to ask engineers to run CLI commands and paste Markdown into Slack, email, or docs.

## 2. Options Considered

1. **Option A — Read-Only `Reports` Tab in Live & Local Spec Boards + Export Actions (Recommended):**
   - Add a 5th top-level tab (`Board | Graph | Decisions | Lessons | Reports`) in `board.js` backed by a typed read-only `POST /api/spechatch/v1/projects/{slug}/board/reports` endpoint accepting a strict Pydantic request body (`BoardReportRequest`, `extra="forbid"`, zero query parameters) and enforcing existing project-scoped cookie / Bearer RBAC, `X-SpecHatch-Board: 1` CSRF guard (for cookie auth), and strict CSP — implemented in **both** `src/spechatch/board_local.py` and `src/spechatch/incubator/routes_board.py`.
   - Supported report generators (reusing existing zero-LLM Python engines):
     1. **Roadmap Summary (`roadmap_summary`):** Audience selector (`executive`, `stakeholder`, `engineering`, `release-notes`), optional version/epic filter, completion KPIs, shipped highlights, risks/blockers.
     2. **Sprint / Release Retrospective (`retro`):** Window selector (`7d`, `14d`, `30d`, `90d`, `all`), delivery vs. defect mix, Fibonacci velocity & per-tier friction calibration table, hotspots, and defects missing `LL-*` lessons.
     3. **Changelog (`changelog`):** Keep a Changelog preview for a selected release version or full history.
     4. **Estimation Calibration (`estimate_calibrate`):** Historical shipped Fibonacci anchors grouped by point tier (`1, 2, 3, 5, 8, 13, 21`).
     5. **Spec Brief (`understand`):** Accessible both in `Reports` (by selecting a spec ID) and as a **`Brief` (`Technical` / `Non-Technical`)** toggle inside the existing **Inspector Drawer**.
   - **Zero-XSS Rendering & Exports:**
     - Render structured report cards/tables + clean Markdown preview strictly via DOM APIs (`createElement` / `textContent` — zero `innerHTML`).
     - Provide one-click **Copy Markdown**, **Download `.md`**, **Download `.json`**, and **Print / Save PDF** (`window.print()` with clean `@media print` CSS rules in `board.css`).
   - **Multi-DB Concurrency (`DEC-0001`):** Cover concurrent `POST .../board/reports` reads alongside ledger writes across SQLite, PostgreSQL, MySQL, and MariaDB in `tests/test_concurrent_mcp_incubator_simulation.py`.

2. **Option B — Client-Side-Only Report Synthesis in `board.js`:**
   - Re-implement `roadmap summarize`, `retro`, and `changelog` formatting in JavaScript from `/board/data`.
   - *Rejected:* Duplicates formatting logic across Python and JS, causing report drift between CLI and Browser outputs.

3. **Option C — Local Board Only (`--local`):**
   - Only expose Reports in `board_local.py`.
   - *Trade-off:* Simpler initially, but misses the main enterprise persona — stakeholders viewing a shared Team Incubator board without a local Git checkout.

## 3. Recommendation

Pursue **Option A** (possibly as a 2-phase Epic):
- **Phase 1:** Shared typed report endpoint (`roadmap_summary`, `retro`, `changelog`, `estimate_calibrate`) in both `board_local.py` and `routes_board.py`, plus the **Reports** tab in `board.js` with Copy Markdown, Download `.md`/`.json`, and `@media print` PDF export.
- **Phase 2:** Rich `understand` Spec Briefs in the Inspector Drawer (using full local markdown in `--local` mode and synced summary/AC metadata in Incubator mode).
- Remains **100% read-only** — zero split-brain between Incubator DB and local Git working trees, zero new runtime dependencies, and zero LLM API keys.

## 4. Open Questions

- Should `Reports` support custom date ranges (`--since YYYY-MM-DD`) in addition to quick presets (`7d`, `14d`, `30d`, `90d`)?
- For Incubator mode `understand` briefs, should we render from existing `SpecLedgerRow` metadata (`title`, `status`, `version`, `estimate`, `tasks_done/total`, `health`, `links`) first, or optionally sync `intent_summary` / `ac_summary` during `roadmap sync` (Alembic migration)?
- Should report exports also support Slack/Teams-ready plain text or stick to Markdown + JSON + Print/PDF?
- Should the `Reports` tab also be accessible from `BS-0016`'s `/ui/portfolio` dashboard for org-wide roll-up summaries later?

> Promoted to `E-0014` ([specs/epics/E-0014-live-spec-board-reports-hub-roadmap-summaries-retrospectives/EPIC.md](specs/epics/E-0014-live-spec-board-reports-hub-roadmap-summaries-retrospectives/EPIC.md)) on 2026-12-29 13:45.
