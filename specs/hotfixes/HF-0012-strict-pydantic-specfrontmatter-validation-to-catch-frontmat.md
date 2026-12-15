---
id: HF-0012
kind: hotfix
title: Strict Pydantic SpecFrontmatter validation to catch frontmatter key typos
status: done
version: 0.83.2
created: 2026-12-15 09:53
updated: 2026-12-15 09:59
completed: 2026-12-15
tests:
  required: true
  paths:
    - tests/test_spec_frontmatter.py
---

# HF-0012 — Strict Pydantic SpecFrontmatter validation to catch frontmatter key typos

## 1. Incident Summary & Impact

During implementation of Epic `E-0006`, child specs `000089`, `000090`, and `000091` were authored with `epic: E-0006` instead of `epic_id: E-0006` in their YAML frontmatter. Because `_parse_spec_file()` in `src/spechatch/specs.py` parsed YAML into an untyped `dict` and cherry-picked fields with `fm.get(...)`, unknown or misspelled keys were silently ignored. As a result, `spechatch verify` passed with zero findings while `specs/ROADMAP.md` and the Incubator displayed `E-0006` as `0/0 done` with no child specs linked.

## 2. Root Cause & Immediate Fix

- **Root Cause:** `_parse_spec_file()` did not validate the YAML frontmatter dictionary against a strict schema, allowing typos (`epic`, `author`, `depends`, `test`, etc.) and invalid field types (`depends_on: "000001"`) to pass silently.
- **Immediate Fix:**
  1. Introduce a strict Pydantic `SpecFrontmatter(BaseModel)` model (`ConfigDict(extra="forbid")`) in `src/spechatch/specs.py` enumerating all canonical frontmatter keys (`id`, `kind`, `title`, `status`, `epic_id`, `depends_on`, `version`, `authors`, `created`, `updated`, `completed`, `tests`, `files`, `contracts`, `decisions`, `promoted_from`, `promoted_to`, `hatched_from`, and an optional `metadata: dict[str, Any]` escape hatch for custom team keys).
  2. Add `validate_spec_frontmatter()` to format Pydantic `extra_forbidden` errors with actionable `difflib.get_close_matches()` (plus common singular/prefix alias) typo suggestions (e.g. `Unknown frontmatter key 'epic' (did you mean 'epic_id'?)`) and clear type validation errors.
  3. Wire `validate_spec_frontmatter()` into `_parse_spec_file()` so `discover_specs()`, `spechatch verify`, `spechatch inspect`, `spechatch doctor`, and `spechatch roadmap sync` all fail fast on frontmatter typos or malformed field types.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a spec Markdown file whose YAML frontmatter contains an unknown or misspelled key such as `epic: E-0006`, **WHEN** `_parse_spec_file()`, `discover_specs()`, or `spechatch verify` runs, **THEN** validation fails with a clear error identifying the unknown key and suggesting the closest canonical key (`did you mean 'epic_id'?`).
- [x] **AC-2:** **GIVEN** a spec Markdown file with common singular/short typos (`author`, `depends`, `test`, `file`, `contract`, `decision`), **WHEN** `validate_spec_frontmatter()` runs, **THEN** each unknown key is rejected with its matching canonical suggestion (`authors`, `depends_on`, `tests`, `files`, `contracts`, `decisions`).
- [x] **AC-3:** **GIVEN** a spec Markdown file with a wrong field type (such as `depends_on: "000001"` instead of a YAML list, or `tests: "pytest"` instead of a mapping), **WHEN** `_parse_spec_file()` runs, **THEN** validation fails with a clear field type error instead of silently coercing or dropping the value.
- [x] **AC-4:** **GIVEN** a spec Markdown file using any canonical frontmatter key (including `completed`, `promoted_from`, `promoted_to`, `hatched_from`, and custom keys nested under `metadata:`), **WHEN** `_parse_spec_file()` and `spechatch verify` run, **THEN** validation succeeds with zero errors.
- [x] **AC-5:** **GIVEN** the entire `spechatch` repository under `specs/`, **WHEN** `discover_specs()` and `spechatch verify` run, **THEN** all existing specs pass strict `SpecFrontmatter` validation with zero errors.
