---
id: BUG-0020
kind: bugfix
title: Align Local and Live Spec Board Columns and Make Non-Workflow Columns Collapsible
status: done
version: 0.134.4
created: 2026-12-28 12:07
updated: '2026-12-28 12:38'
scope:
  - src/spechatch/board_local.py
  - src/spechatch/incubator/static/board.js
  - tests/test_board_ui_and_cli.py
scope:
  - src/spechatch/board_local.py
  - src/spechatch/incubator/static/board.js
  - tests/test_board_ui_and_cli.py
tests:
  required: true
  paths:
    - tests/test_board_ui_and_cli.py
    - tests/test_incubator_board_backend.py
---

# BUG-0020 — Align Local and Live Spec Board Columns and Make Non-Workflow Columns Collapsible

## 1. Bug Summary & Reproduction Steps

1. Run `spechatch board --local` on a project whose `spechatch.project.yml` defines secondary statuses (`blocked`, `deferred`, `abandoned`, `wont_fix`) with zero specs in `blocked` or `abandoned`.
2. Run `spechatch board` against the Live Incubator on the same project.
3. Observe two discrepancies:
   - The local board renders empty secondary columns (`BLOCKED (0)`, `ABANDONED (0)`), while the Live Incubator board hides empty secondary columns and only shows the 6 core columns (`draft`, `clarified`, `approved`, `in_progress`, `in_review`, `done`) plus populated secondary columns (`>= 1` spec).
   - In `board.js`, only `done`, `deferred`, and `wont_fix` are collapsible (`COLLAPSIBLE_STATUSES`), leaving `blocked`, `abandoned`, `superseded`, and any custom statuses permanently expanded as full-width columns.

## 2. Root Cause

- `build_local_board_data()` in `src/spechatch/board_local.py` emits every status key in `config.statuses.definitions` unconditionally instead of filtering empty secondary statuses like `get_board_data()` in `src/spechatch/incubator/routes_board.py`.
- `src/spechatch/incubator/static/board.js` hardcodes an allowlist `COLLAPSIBLE_STATUSES = new Set(["done", "deferred", "wont_fix"])` instead of making every status outside the 5 active workflow columns (`draft`, `clarified`, `approved`, `in_progress`, `in_review`) collapsible.

## 3. Proposed Fix

1. In `src/spechatch/board_local.py`, always include the 6 core columns (`draft`, `clarified`, `approved`, `in_progress`, `in_review`, `done`) and only include secondary/custom statuses when at least one spec in the project has that status — matching `routes_board.py`.
2. In `src/spechatch/incubator/static/board.js`, replace the `COLLAPSIBLE_STATUSES` allowlist with an `ALWAYS_EXPANDED_STATUSES` set (`draft`, `clarified`, `approved`, `in_progress`, `in_review`) and `isCollapsibleStatus(st)` returning `!ALWAYS_EXPANDED_STATUSES.has(st)` so every other column (`done`, `blocked`, `deferred`, `wont_fix`, `abandoned`, `superseded`, and custom statuses) is collapsible.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project whose `spechatch.project.yml` defines `blocked`, `deferred`, `abandoned`, and `wont_fix` with zero specs in `blocked` and `abandoned` and one spec each in `deferred` and `wont_fix`, **WHEN** `build_local_board_data()` generates the local board payload, **THEN** `statuses` includes the 6 core columns (`draft`, `clarified`, `approved`, `in_progress`, `in_review`, `done`) plus only populated secondary statuses (`deferred`, `wont_fix`) and omits empty `blocked` and `abandoned` — matching `routes_board.py`.
- [x] **AC-2:** **GIVEN** the Spec Board frontend `src/spechatch/incubator/static/board.js`, **WHEN** rendering columns for active workflow statuses (`draft`, `clarified`, `approved`, `in_progress`, `in_review`) vs any other status (`done`, `blocked`, `deferred`, `wont_fix`, `abandoned`, `superseded`, or custom), **THEN** only the 5 active workflow columns remain non-collapsible and every other column is collapsible.
- [x] **AC-3:** **GIVEN** a populated secondary status (e.g. a spec in `blocked` or `abandoned`), **WHEN** `build_local_board_data()` runs, **THEN** that status IS included in `statuses` so the spec remains visible on the local board.
