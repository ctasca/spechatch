---
id: BUG-0001
kind: bugfix
title: Replace roadmap milestone with version and include time in timestamps
status: done
version: "0.4.1"
authors:
  - carlo.tasca
created: "2026-11-27 14:57"
updated: "2026-11-27 14:58"
tests:
  required: true
  pytest:
    - tests/test_templates_and_new.py
    - tests/test_roadmap.py
    - tests/test_cli_spec_lifecycle.py
---

# BUG-0001 — Replace roadmap milestone with version and include time in timestamps

## 1. Bug Summary & Reproduction Steps

1. Run `uv run spechatch roadmap sync` on a repository with completed specs.
2. Observe that `specs/ROADMAP.md` displays a `Milestone` column (which is redundant for projects without formal milestones and hid the shipped SemVer version) and a date-only `Updated` column (`YYYY-MM-DD`) instead of `YYYY-MM-DD HH:MM`.

## 2. Root Cause

- `SpecRecord`, `TemplateContext`, `roadmap.py`, and `spechatch new` modeled `milestone` instead of `version`.
- `create_spec()` stamped `created` and `updated` with `date.today().isoformat()` (date-only) rather than `YYYY-MM-DD HH:MM`.

## 3. Proposed Fix

- Replace `milestone` / `--milestone` with `version` / `--version` across `templates.py`, `specs.py`, `roadmap.py`, and `cli.py`.
- Stamp `created` and `updated` in `create_spec()` as `YYYY-MM-DD HH:MM`.
- Update existing Specs `000001`–`000003` frontmatter and re-sync `specs/ROADMAP.md`.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** WHEN `spechatch new <kind> "<title>" --version 0.4.1` runs, THE SYSTEM SHALL record `version: 0.4.1` and `YYYY-MM-DD HH:MM` timestamps for `created` and `updated`.
- [x] **AC-2:** WHEN `spechatch roadmap sync` runs, THE SYSTEM SHALL render a `Version` column (instead of `Milestone`) and preserve `YYYY-MM-DD HH:MM` timestamps in `Updated`.
