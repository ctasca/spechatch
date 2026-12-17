---
id: BUG-0016
kind: bugfix
title: Align spechatch-roadmap-summarize skill CLI flags across all locales
status: done
version: 0.92.1
created: 2026-12-17 10:21
updated: 2026-12-17 10:27
tests:
  required: true
  links:
    - tests/test_agent_catalog.py
---

# BUG-0016 — Align spechatch-roadmap-summarize skill CLI flags across all locales

## 1. Bug Summary & Reproduction Steps

1. Inspect `.agents/skills/spechatch-roadmap-summarize/SKILL.md` (or render `spechatch-roadmap-summarize` in any of the 5 locales: `en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`).
2. Compare the documented CLI options in step 1 of the skill against `uv run spechatch roadmap summarize --help`.
3. Observe 4 non-existent or mismatched flags in the skill text:
   - `--since YYYY-MM-DD` *(actual CLI flags: `--from YYYY-MM-DD`, `--to YYYY-MM-DD`)*
   - `--version X.Y.Z` *(no `--version` flag exists; actual status filter is `--status STATUS`)*
   - `--audience executive|pm|technical` *(actual CLI choices: `--audience engineering|stakeholders`)*
   - `--include-decisions` *(no such flag exists; decisions are already included in `spechatch roadmap summarize --format json`)*
4. Running any of those documented flags fails with an `argparse` unrecognized argument error (`exit 2`).

## 2. Root Cause

When authoring `skill.spechatch-roadmap-summarize.body` across `src/spechatch/locales/{en-US,it-IT,de-DE,es-ES,fr-FR}.json` in Spec `000100`, the skill template listed assumed flag names (`--since`, `--version`, `--audience executive|pm|technical`, `--include-decisions`) instead of verifying the exact `argparse` signature of `spechatch roadmap summarize` in `src/spechatch/cli.py`.

## 3. Proposed Fix

1. Update `"skill.spechatch-roadmap-summarize.body"` in all 5 locale files (`src/spechatch/locales/{en-US,it-IT,de-DE,es-ES,fr-FR}.json`) so step 1 references only the exact real CLI flags of `spechatch roadmap summarize`:
   - `--format json` (and note `markdown|html|json|text|csv` + `-o PATH` when exporting reports)
   - `--from YYYY-MM-DD`, `--to YYYY-MM-DD`
   - `--status STATUS`
   - `--epic E-XXXX`
   - `--audience engineering|stakeholders`
2. Re-sync the workspace skill file `.agents/skills/spechatch-roadmap-summarize/SKILL.md` via `uv run spechatch agents sync`.
3. Add a regression test in `tests/test_agent_catalog.py` verifying that `render_skill("spechatch-roadmap-summarize", ...)` across all 5 locales contains `--from`, `--to`, `--status`, `--epic`, and `--audience engineering|stakeholders`, and does **not** contain `--since`, `--version`, `--include-decisions`, or `--audience executive`.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** `render_skill("spechatch-roadmap-summarize", cfg, locale=loc)` across all 5 supported locales (`en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`), **WHEN** the rendered `SKILL.md` is inspected, **THEN** it documents the exact real `spechatch roadmap summarize` CLI flags (`--format json`, `--from YYYY-MM-DD`, `--to YYYY-MM-DD`, `--status`, `--epic`, `--audience engineering|stakeholders`) and contains none of the invalid flags (`--since`, `--version`, `--include-decisions`, `--audience executive`).
- [x] **AC-2:** **GIVEN** the synced workspace file `.agents/skills/spechatch-roadmap-summarize/SKILL.md`, **WHEN** `spechatch agents sync` and `spechatch verify` execute, **THEN** `.agents/skills/spechatch-roadmap-summarize/SKILL.md` reflects the updated flags with zero drift findings.
- [x] **AC-3:** **GIVEN** the regression test added to `tests/test_agent_catalog.py`, **WHEN** `make test` runs, **THEN** all tests pass with `0` failures.
