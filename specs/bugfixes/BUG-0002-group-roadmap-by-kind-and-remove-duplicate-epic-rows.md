---
id: BUG-0002
kind: bugfix
title: Group roadmap by kind and remove duplicate epic rows
status: done
version: "0.5.1"
authors:
  - carlo.tasca
created: "2026-11-27 15:30"
updated: "2026-11-27 15:31"
tests:
  required: true
  pytest:
    - tests/test_roadmap.py
---

# BUG-0002 — Group roadmap by kind and remove duplicate epic rows

## 1. Bug Summary & Reproduction Steps

1. Create an `epic` (`E-0001`), one or more `spec` items, and a `bugfix` (`BUG-0001`).
2. Run `uv run spechatch roadmap sync`.
3. Observe that `E-0001` is duplicated in both `## Epics` and `## Specs`, and `BUG-0001` is mixed into `## Specs` with empty `Epic`/`Tasks` columns and a redundant `Kind` column.

## 2. Root Cause

`render_roadmap()` rendered an `## Epics` table for `epic` records and then iterated over *all* specs unconditionally for the `## Specs` table.

## 3. Proposed Fix

Group `render_roadmap()` output into dedicated, non-duplicated sections per kind (`## Epics`, `## Specs`, `## Bugfixes`, `## Hotfixes`, `## Brainstorms`, `## Nice-to-Have`, `## Code Reviews`, plus any custom kind), rendering only non-empty sections and dropping the redundant `Kind` column.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** WHEN `spechatch roadmap sync` runs with epics, specs, and bugfixes, THE SYSTEM SHALL place each kind in its own section (`## Epics`, `## Specs`, `## Bugfixes`) with zero duplicate rows and without a redundant `Kind` column.
- [x] **AC-2:** WHEN a kind has zero specs on disk, THE SYSTEM SHALL omit its empty section from `specs/ROADMAP.md`.
