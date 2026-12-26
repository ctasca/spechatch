---
id: '000145'
kind: spec
title: Fibonacci Spec and Task Estimation CLI, ROADMAP Points, and Planning Poker
  Skill
status: done
epic_id: E-0011
version: 0.133.0
created: 2026-12-26 11:47
updated: '2026-12-26 12:41'
tests:
  required: true
  paths:
    - tests/test_estimate.py
    - tests/test_agent_catalog.py
---
# 000145 — Fibonacci Spec and Task Estimation CLI, ROADMAP Points, and Planning Poker Skill

## 1. Intent & Problem

Teams practicing Spec-Driven Development with AI agents need a fast, structured way to estimate complexity and surface hidden assumptions before implementation. This spec delivers Phase 1 of `E-0011`: strict Fibonacci estimation (`1, 2, 3, 5, 8, 13, 21`) in `SpecFrontmatter` and `tasks.md`, an offline-first `spechatch estimate` CLI helper, an optional `Points` column in `specs/ROADMAP.md`, and the 5-locale `methodology` (optional) `spechatch-planning-poker` skill.

## 2. Scope & Non-Goals

### In Scope
- Add optional `estimate: int | None = None` to `SpecFrontmatter` and `SpecRecord` (`src/spechatch/specs.py`), validated against the strict Fibonacci sequence `(1, 2, 3, 5, 8, 13, 21)`.
- Parse optional per-task Fibonacci point markers (`[3]`) from `tasks.md` checkboxes and expose `task_points_total` on `SpecRecord`.
- Add offline-first `src/spechatch/estimate.py` and `spechatch estimate` CLI command:
  - `spechatch estimate <id> <points>` — validate Fibonacci value, persist `estimate:` in frontmatter, warn on `>= 13` (recommend splitting), and sync `ROADMAP.md` / Incubator.
  - `spechatch estimate <id> --from-tasks` — sum per-task points from `tasks.md` (rounding up to the nearest Fibonacci card or recording exact sum when valid).
  - `spechatch estimate calibrate [--json]` — list recently shipped estimated specs grouped by Fibonacci card as calibration anchors for Planning Poker.
  - `spechatch estimate clear <id>` — remove `estimate:` from frontmatter.
- Update `src/spechatch/roadmap.py` (and 5-locale `roadmap.col.points` keys) to render an optional `Points` column only when at least one spec in the project has an estimate, rolling up child estimates for Epics.
- Add `spechatch-planning-poker` as a `methodology` (optional) skill in `SKILL_CATALOG` (`src/spechatch/agents.py`) across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), guiding anti-anchoring blind reveal rounds between Human and AI Agent, divergence debate, `>= 13` split checks, and persistence via `spechatch estimate`.
- Enable `spechatch-planning-poker` in `spechatch.project.yml` and whitelist `!.agents/skills/spechatch-planning-poker/` in `.gitignore` (`LL-0002`).
- Update `src/spechatch/manpage.py`, `docs/cli-reference.md`, and tests.

### Out of Scope
- `spechatch retro` velocity/calibration metrics, Live Spec Board badges, and Incubator DB migrations (covered in `000146`).
- T-shirt sizes or hour-based estimates.
- New MCP tools.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a spec or epic YAML frontmatter with `estimate: 5` (valid Fibonacci) or `estimate: 4` (non-Fibonacci), **WHEN** specs are discovered/validated, **THEN** valid Fibonacci values `(1, 2, 3, 5, 8, 13, 21)` parse cleanly onto `SpecRecord.estimate` and non-Fibonacci values produce a clear validation error.
- [x] **AC-2:** **GIVEN** a spec directory with `tasks.md` containing per-task Fibonacci tags (e.g. `[2]`, `[3]`), **WHEN** `spechatch estimate <id> --from-tasks` runs, **THEN** the task points are summed and persisted cleanly to the spec's frontmatter `estimate:` field.
- [x] **AC-3:** **GIVEN** a user runs `spechatch estimate <id> 13` (or `21`), **WHEN** the command persists the estimate, **THEN** it succeeds and prints a clear split recommendation warning because the complexity is `>= 13`.
- [x] **AC-4:** **GIVEN** a repository with zero estimated specs vs. at least one estimated spec (including children under an epic), **WHEN** `spechatch roadmap sync` runs, **THEN** `specs/ROADMAP.md` omits the `Points` column when no estimates exist and renders a localized `Points` column (with Epic child point roll-ups) once estimates are present.
- [x] **AC-5:** **GIVEN** completed specs with Fibonacci estimates, **WHEN** `spechatch estimate calibrate --json` runs, **THEN** it outputs deterministic calibration anchor examples grouped by Fibonacci point value offline with zero network calls.
- [x] **AC-6:** **GIVEN** `SKILL_CATALOG` and `spechatch agents sync`, **WHEN** `spechatch-planning-poker` is rendered across all 5 locales, **THEN** it is registered under tier `methodology`, follows `BUG-0019` branch/path generalization rules, passes YAML frontmatter validation, and is tracked in Git via `.gitignore` (`LL-0002`).

## 4. Edge Cases, Empty States & Error Handling

- **Non-Fibonacci value (e.g., `0`, `4`, `6`, `-1`, `"large"`):** Reject with a clear error listing the allowed Fibonacci deck `(1, 2, 3, 5, 8, 13, 21)`.
- **`--from-tasks` with no tagged tasks:** Exit non-zero with an actionable message showing the `[3]` task point syntax.
- **No calibrated specs yet:** `spechatch estimate calibrate` exits `0` with a helpful empty-state message explaining how to record the first anchor estimate.
- **Epic with mixed estimated/unestimated children:** Sum known child estimates and indicate partial coverage cleanly (e.g. `8 (2/3)` or `8`).

## 5. Clarifications / Open Questions

- None — all design decisions were resolved in `BS-0010`.
