---
id: '000140'
kind: spec
title: Surface Active Lessons Learned in spechatch status
status: done
version: 0.128.0
created: 2026-12-25 09:45
updated: '2026-12-25 10:00'
tests:
  required: true
  paths:
    - tests/test_status_cli.py
---

# 000140 — Surface Active Lessons Learned in `spechatch status`

## 1. Intent & Problem

`spechatch_context` (MCP) and `specs/ROADMAP.md` both surface active retrospective Lessons Learned (`LL-*`) alongside active Architectural Decisions (`DEC-*`), and both `spechatch-context` and `spechatch-checkpoint` instruct developers and agents to fall back to `spechatch status` when offline or when MCP is unavailable. However, `spechatch status` currently reports `active_decisions` in its health bar, cockpit view, and `--json` payload while omitting `active_lessons`.

Surfacing active `LL-*` lessons in `spechatch status` restores full local-CLI parity with `spechatch_context` and ensures developers immediately see scoped retrospective guardrails during start-of-session orientation.

## 2. Scope & Non-Goals

### In Scope
- Extend `StatusHealth` (`src/spechatch/status_view.py`) with `active_lessons_count: int = 0` and include lesson parse errors in `parse_errors_count`.
- Extend `StatusSnapshot` (`src/spechatch/status_view.py`) with `active_lessons: list[LessonEntry] = Field(default_factory=list)` populated via `collect_lessons(config, cwd, status="active")`.
- Update `render_status_cockpit()` (`src/spechatch/status_view.py`) to:
  - Display `Lessons: <N> active` in the Health header bar next to `Decisions: <M> active`.
  - Render an `ACTIVE LESSONS LEARNED (<N>)` section right after `ACTIVE ARCHITECTURAL DECISIONS (<M>)`, displaying each lesson's ID, severity badge (`[critical]`, `[high]`, `[medium]`, `[low]`), truncated title, and scope (up to 6 entries, with an overflow hint `... and <K> more (run 'spechatch lessons list')`, or an empty hint `None recorded yet. Use 'spechatch lessons add --title ...'.`).
- Ensure `spechatch status --json` serializes `health.active_lessons_count` and `active_lessons` cleanly without breaking existing fields.
- Add automated test coverage in `tests/test_status_cli.py`.

### Out of Scope
- Modifying `spechatch status --board` (Kanban) or `spechatch status --graph` layouts.
- Modifying Incubator endpoints, MCP tools, or `spechatch lessons` CLI subcommands.
- Fetching remote Incubator lessons in `spechatch status` (remains offline-first from `paths.lessons_dir`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a workspace with active and retired `LL-*` lessons in `paths.lessons_dir`, **WHEN** calling `build_status_snapshot(config, cwd)` or running `spechatch status --local --json`, **THEN** `health.active_lessons_count` equals the count of `active` lessons only (excluding `retired` / `promoted` lessons) and `active_lessons` contains the serialized active `LessonEntry` records.
- [x] **AC-2:** **GIVEN** a workspace with active `LL-*` lessons, **WHEN** running `spechatch status --local --no-color`, **THEN** the cockpit Health bar includes `Lessons: <N> active` and renders an `ACTIVE LESSONS LEARNED (<N>)` section displaying each active lesson's ID, severity, title, and scope (with overflow truncation beyond 6 entries).
- [x] **AC-3:** **GIVEN** a workspace with zero active lessons (or no `specs/lessons/` directory), **WHEN** running `spechatch status --local --no-color`, **THEN** `Lessons: 0 active` is shown in the Health bar and the `ACTIVE LESSONS LEARNED (0)` section displays `None recorded yet. Use 'spechatch lessons add --title ...'.` without errors.
- [x] **AC-4:** **GIVEN** a malformed lesson markdown file in `paths.lessons_dir`, **WHEN** calling `build_status_snapshot(config, cwd)`, **THEN** `build_status_snapshot` does not crash and increments `health.parse_errors_count` for the invalid lesson file.

## 4. Edge Cases, Empty States & Error Handling

- **Missing `specs/lessons/` directory:** `collect_lessons()` returns `([], [])`, so `active_lessons_count == 0` and `active_lessons == []` with zero errors.
- **More than 6 active lessons:** Cockpit displays the first 6 sorted by ID and appends `... and <N-6> more (run 'spechatch lessons list')`, matching the `ACTIVE ARCHITECTURAL DECISIONS` overflow pattern; `--json` always returns all active lessons.
- **Malformed lesson file:** Parse errors returned by `collect_lessons()` are added to `health.parse_errors_count` without crashing `spechatch status`.

## 5. Clarifications / Open Questions

- None. Mirrors the existing `active_decisions` contract in `src/spechatch/status_view.py`.
