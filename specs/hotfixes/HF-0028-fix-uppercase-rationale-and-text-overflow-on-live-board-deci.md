---
id: HF-0028
kind: hotfix
title: Fix uppercase rationale and text overflow on Live Board decision and lesson
  cards
status: done
version: 0.125.2
created: 2026-12-24 10:49
updated: '2026-12-24 10:54'
tests:
  required: true
  targets:
  - tests/test_board_ui_and_cli.py::test_board_decision_and_lesson_card_wrapping_and_casing
---

# HF-0028 — Fix uppercase rationale and text overflow on Live Board decision and lesson cards

## 1. Incident Summary & Impact

On the Live Spec Board **Decisions** tab (`v0.125.0`), architectural decision cards (`DEC-*`) render their rationale (`d.reason`) in ALL CAPS and allow long unbroken tokens (such as file paths like `tests/test_concurrent_mcp_incubator_simulation.py`) to overflow past the right card border.

## 2. Root Cause & Immediate Fix

- **Root Cause:** `renderDecisionsView()` in `src/spechatch/incubator/static/board.js` reused the KPI header label class `.sh-kpi-lbl` (which applies `text-transform: uppercase; letter-spacing: 0.04em;`) for `d.reason`, and `.sh-dec-card` / `.sh-chip` lacked `min-width: 0` and `overflow-wrap: anywhere; word-break: break-word;`.
- **Fix:**
  1. Replace `"sh-kpi-lbl"` with `"sh-dec-reason"` on `d.reason` in `src/spechatch/incubator/static/board.js`.
  2. Define `.sh-dec-reason` in `src/spechatch/incubator/static/board.css` with normal casing (`font-size: 12px; line-height: 1.5; color: var(--text-muted);`) and `overflow-wrap: anywhere; word-break: break-word;`.
  3. Add `min-width: 0; overflow-wrap: anywhere; word-break: break-word;` to `.sh-dec-card` and `max-width: 100%; overflow-wrap: anywhere; word-break: break-word;` to `.sh-dec-card .sh-chip` so both Decisions and Lessons cards wrap long paths cleanly.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** an active `DEC-*` decision with a rationale containing mixed-case text and a long unbroken file path, **WHEN** rendered in the Live Spec Board **Decisions** tab, **THEN** `renderDecisionsView` uses `.sh-dec-reason` (not `.sh-kpi-lbl`) so the rationale displays in normal casing rather than uppercase.
- [x] **AC-2:** **GIVEN** a `DEC-*` decision card or `LL-*` lesson card containing long unbroken paths in its rationale or scope/rejected chips, **WHEN** styled by `board.css`, **THEN** `.sh-dec-card`, `.sh-dec-reason`, and `.sh-dec-card .sh-chip` apply `min-width: 0` / `overflow-wrap: anywhere` / `word-break: break-word` so text never overflows past the card border.
