---
id: HF-0024
kind: hotfix
title: Place in_review column immediately after in_progress on Live Spec Board
status: done
version: 0.116.2
created: 2026-12-23 12:25
updated: '2026-12-23 12:29'
tests:
  required: true
  files:
    - tests/test_incubator_board_backend.py
---

# HF-0024 — Place in_review column immediately after in_progress on Live Spec Board

## 1. Incident Summary & Impact

On the Live Spec Board (`/ui/projects/{slug}/board`), when a spec transitions to `in_review`, the **IN REVIEW** column renders to the right of collapsed terminal columns (`DONE`, `WONT FIX`) instead of immediately after **IN PROGRESS** and before **DONE**. This breaks the left-to-right SDD workflow progression (`DRAFT` → `CLARIFIED` → `APPROVED` → `IN PROGRESS` → `IN REVIEW` → `DONE`).

## 2. Root Cause & Immediate Fix

- **Root cause:** `_DEFAULT_STATUS_ORDER` in `src/spechatch/incubator/routes_board.py` omitted `"in_review"` (and `"deferred"`), causing `get_board_data()` to append `"in_review"` at the end of `ordered_statuses` as an unrecognized status after `"done"` and `"wont_fix"`. In addition, `board.js` and `board.css` lacked dedicated `in_review` styling tokens (`STATUS_CLASSES`, `STATUS_HEX`, `--st-in_review`).
- **Immediate fix:**
  - Insert `"in_review"` immediately after `"in_progress"` (and before `"done"`) in `_DEFAULT_STATUS_ORDER` and include `"in_review"` in the core always-visible workflow columns in `src/spechatch/incubator/routes_board.py` (and place `"deferred"` after `"wont_fix"`).
  - Add `"in_review"` to `STATUS_CLASSES` and `STATUS_HEX` in `src/spechatch/incubator/static/board.js` and `--st-in_review` / `.st-in_review` in `src/spechatch/incubator/static/board.css`.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a project on the Incubator containing specs in `draft`, `in_progress`, `in_review`, `done`, `wont_fix`, and `deferred` statuses, **WHEN** `GET /api/spechatch/v1/projects/{slug}/board/data` is requested, **THEN** `statuses` places `"in_review"` immediately after `"in_progress"` and before `"done"`, `"wont_fix"`, and `"deferred"`.
- [x] **AC-2:** **GIVEN** a project with no specs currently in `in_review`, **WHEN** `GET /api/spechatch/v1/projects/{slug}/board/data` is requested, **THEN** `"in_review"` is still positioned immediately after `"in_progress"` and before `"done"` in `statuses` so transitioning a spec into `in_review` never shifts column layout.
- [x] **AC-3:** **GIVEN** the bundled `board.js` and `board.css` static assets, **WHEN** inspected, **THEN** `"in_review"` is registered in `STATUS_CLASSES`, `STATUS_HEX`, and `.st-in_review` styling rules.
