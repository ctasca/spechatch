---
id: '000146'
kind: spec
title: Retro Velocity Calibration, Live Spec Board Point Badges, and Incubator Estimate
  Sync
status: done
epic_id: E-0011
depends_on:
- '000145'
version: 0.134.0
created: 2026-12-26 11:47
updated: '2026-12-26 13:02'
tests:
  required: true
  paths:
    - tests/test_retro.py
    - tests/test_estimate.py
    - tests/test_incubator_migrations.py
    - tests/test_concurrent_mcp_incubator_simulation.py
upstream_hashes:
  '000145': 189a387ebb69827f
---
# 000146 — Retro Velocity Calibration, Live Spec Board Point Badges, and Incubator Estimate Sync

## 1. Intent & Problem

Once Fibonacci complexity estimates exist on specs and epics (`000145`), teams need visibility into velocity, calibration accuracy, and real-time board progress. This spec delivers Phase 2 of `E-0011`: velocity & estimate-vs-friction calibration in `spechatch retro`, compact Fibonacci point pills & Epic roll-ups on the Live Spec Board (`--local` and Incubator), Incubator DB/API/SSE sync for `estimate`, and multi-DB concurrency tests (`DEC-0001`).

## 2. Scope & Non-Goals

### In Scope
- **`spechatch retro` Velocity & Calibration (`src/spechatch/retro.py`):**
  - Report total Fibonacci points delivered in the selected window (`--since`, `--from`/`--to`, `--epic`), estimated vs. unestimated counts, and per-point-tier friction calibration (average repair-loop attempts, stall rate, post-merge `Change Delta` revision rate) across Markdown, JSON, and text outputs.
- **Live Spec Board Point Pills (`src/spechatch/board_local.py` & `src/spechatch/incubator/static/board.js` / `board.css`):**
  - Display a compact Fibonacci pill (`5 pts`) on estimated Kanban cards and summed child points on Epic cards (omitted cleanly when unestimated).
- **Incubator Persistence & SSE (`src/spechatch/incubator/`):**
  - Add nullable `estimate: int | None` column to the Incubator `Spec` model + Alembic forward/downgrade migration.
  - Upsert and return `estimate` across sync/upsert/board endpoints and `spechatch_context` payloads (zero new MCP tools).
- **Multi-Developer Concurrency Coverage (`DEC-0001`):**
  - Extend `tests/test_concurrent_mcp_incubator_simulation.py` to cover concurrent estimate upserts and Live Board payloads across SQLite, PostgreSQL, MySQL, and MariaDB.

### Out of Scope
- Burndown charts or external sprint tracker sync (Jira/Linear story points).
- Adding new MCP tools.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** shipped specs with Fibonacci `estimate` values and local repair-loop/revision history, **WHEN** `spechatch retro --format json` (or `markdown` / `text`) runs, **THEN** the report includes total delivered points and per-tier friction calibration (and omits/gracefully summarizes when zero specs are estimated).
- [x] **AC-2:** **GIVEN** estimated specs and an Epic with estimated child specs, **WHEN** the Live Spec Board (`spechatch board --local` and Incubator UI) renders, **THEN** estimated cards display a compact Fibonacci point badge (`5 pts`) and Epic cards display the summed child points roll-up.
- [x] **AC-3:** **GIVEN** an Incubator database migrated with Alembic, **WHEN** specs with `estimate` values are upserted via `spechatch roadmap sync` or `spechatch estimate`, **THEN** `estimate` persists in the database, appears in `/board` and `spechatch_context` responses, and survives round-trip sync.
- [x] **AC-4:** **GIVEN** 5 concurrent developers/agents syncing estimated specs against Incubator (`DEC-0001`), **WHEN** `tests/test_concurrent_mcp_incubator_simulation.py` executes across SQLite, PostgreSQL, MySQL, and MariaDB, **THEN** all estimate upserts and board reads converge cleanly with zero race conditions or stale reads.

## 4. Edge Cases, Empty States & Error Handling

- **Zero estimated specs in retro window:** Omit calibration table clutter and show `estimated_specs: 0` cleanly in JSON.
- **Clearing an estimate (`estimate: null`):** Syncing a spec whose `estimate:` was removed clears the stored DB value cleanly.
- **Unmigrated legacy DB:** Alembic migration must be additive (`NULL` default) and reversible (`downgrade()`).

## 5. Clarifications / Open Questions

- None — depends on `000145` contracts and `DEC-0001` concurrency requirements.
