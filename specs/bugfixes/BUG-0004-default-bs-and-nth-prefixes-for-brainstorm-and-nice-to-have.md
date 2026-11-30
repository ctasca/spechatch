---
id: BUG-0004
kind: bugfix
title: Default BS- and NTH- prefixes for brainstorm and nice-to-have counters
status: done
version: 0.26.1
authors:
- ctasca
created: '2026-11-30 15:02'
updated: '2026-11-30 15:04'
files:
  - src/spechatch/config.py
  - src/spechatch/completion.py
  - spechatch.project.yml
tests:
  required: true
  files:
    - tests/test_config.py
---

# BUG-0004 — Default BS- and NTH- prefixes for brainstorm and nice-to-have counters

## 1. Problem

`_default_counters()` in `src/spechatch/config.py` previously initialized `brainstorm` and `nice-to-have` with `prefix=""` and `pad=6` (separate from `global`). Creating the first brainstorm or nice-to-have spec therefore generated ID `000001`, colliding directly with the first `spec` (`000001`) in `spechatch verify` and the Incubator ledger.

## 2. Root Cause & Fix

- Updated `_default_counters()` in `src/spechatch/config.py` so:
  - `brainstorm` defaults to `prefix="BS-"`, `pad=4`, `start=1`, `step=1` (`BS-0001`, ...).
  - `nice-to-have` defaults to `prefix="NTH-"`, `pad=4`, `start=1`, `step=1` (`NTH-0001`, ...).
- Updated this repository's `spechatch.project.yml` to match.
- Extended the pure-shell spec ID regex in `src/spechatch/completion.py` to recognize `BS-`, `NTH-`, and `CR-` prefixes alongside `E-`, `BUG-`, and `HF-`.
- Added a regression test in `tests/test_config.py`.

## 3. Acceptance Criteria

- [x] `default_project_config()` sets `BS-` (`pad=4`) for `brainstorm` and `NTH-` (`pad=4`) for `nice-to-have`.
- [x] `spechatch.project.yml` uses `BS-` and `NTH-`.
- [x] Shell completion helpers recognize `BS-`, `NTH-`, and `CR-` spec IDs.
- [x] Regression test in `tests/test_config.py` passes.
