---
id: HF-0032
kind: hotfix
title: Include All Spec Kinds in Live Spec Board Type Filter Dropdown
status: done
epic_id: E-0014
version: 0.135.6
created: 2026-12-29 13:52
updated: '2026-12-29 14:03'
scope:
- src/spechatch/incubator/static/board.js
- tests/test_board_ui_and_cli.py
tests:
  required: true
  paths:
  - tests/test_board_ui_and_cli.py
---

# HF-0032 — Include All Spec Kinds in Live Spec Board Type Filter Dropdown

## 1. Incident Summary & Impact

In the Live Spec Board (both Local and Team Incubator), the **All Kinds** `<select>` filter dropdown omits `code-review` (`CR-*`) and any custom/additional spec kinds present in the loaded board nodes, making it impossible to filter the board by code-review specs.

## 2. Root Cause & Immediate Fix

- **Root Cause:** `src/spechatch/incubator/static/board.js` hardcodes `["epic", "spec", "bugfix", "hotfix", "brainstorm", "nice-to-have"]` when building the kind filter `<select>`, diverging from the full set of supported spec kinds (`KIND_CLASSES` includes `code-review`, and projects may also contain additional kinds in `state.data.nodes`).
- **Immediate Fix:** Populate the kind filter dropdown from a canonical `BOARD_FILTER_KINDS` list containing all built-in spec kinds (`epic`, `spec`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`, `code-review`) plus any additional distinct `node.kind` values present in `state.data.nodes` (sorted alphabetically).

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** the Live Spec Board toolbar in `src/spechatch/incubator/static/board.js`, **WHEN** rendering the **All Kinds** filter dropdown, **THEN** every built-in spec kind (`epic`, `spec`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`, `code-review`) plus any extra `node.kind` present in `state.data.nodes` is included as a selectable `<option>`.
- [x] **AC-2:** **GIVEN** a regression test in `tests/test_board_ui_and_cli.py`, **WHEN** `make lint` and `spechatch test run` execute, **THEN** the test verifies `code-review` and dynamic node kinds are wired into the board kind filter dropdown with zero regressions.
