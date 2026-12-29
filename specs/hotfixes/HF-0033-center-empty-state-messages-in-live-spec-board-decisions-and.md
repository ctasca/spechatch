---
id: HF-0033
kind: hotfix
title: Center Empty State Messages in Live Spec Board Decisions and Lessons Views
status: done
epic_id: E-0014
version: 0.135.6
created: 2026-12-29 13:55
updated: '2026-12-29 14:03'
scope:
- src/spechatch/incubator/static/board.css
- tests/test_board_ui_and_cli.py
tests:
  required: true
  paths:
  - tests/test_board_ui_and_cli.py
---

# HF-0033 — Center Empty State Messages in Live Spec Board Decisions and Lessons Views

## 1. Incident Summary & Impact

In the Live Spec Board (both Local and Team Incubator), when a project has zero architectural decisions (`DEC-*`) or zero lessons learned (`LL-*`) — or zero lessons matching the current search — the `.sh-empty` empty-state block renders left-aligned in the first grid track instead of horizontally centered across the view.

## 2. Root Cause & Immediate Fix

- **Root Cause:** Both `renderDecisions()` and `renderLessons()` in `src/spechatch/incubator/static/board.js` append `.sh-empty` inside `.sh-decisions`, which uses `display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));`. Without `grid-column: 1 / -1`, `.sh-empty` is confined to the first `340px` column on the left.
- **Immediate Fix:** Add `grid-column: 1 / -1; justify-self: center;` to `.sh-empty` (or `.sh-decisions > .sh-empty`) in `src/spechatch/incubator/static/board.css` so empty-state messages span all grid tracks and center horizontally across the viewport.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** the Decisions or Lessons view in `src/spechatch/incubator/static/board.css` with zero records (or zero search matches), **WHEN** `.sh-empty` is rendered inside `.sh-decisions`, **THEN** it spans the full grid (`grid-column: 1 / -1`) and centers horizontally across the container.
- [x] **AC-2:** **GIVEN** a regression test in `tests/test_board_ui_and_cli.py`, **WHEN** `make lint` and `spechatch test run` execute, **THEN** the test verifies the `.sh-empty` full-grid centering rule is present in `board.css` with zero regressions.
