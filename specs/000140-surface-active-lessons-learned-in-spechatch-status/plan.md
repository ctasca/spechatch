# 000140 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/status_view.py`:**
  - Import `LessonEntry` and `collect_lessons` from `spechatch.lessons`.
  - Add `active_lessons_count: int = 0` to `StatusHealth`.
  - Add `active_lessons: list[LessonEntry] = Field(default_factory=list)` to `StatusSnapshot`.
  - In `build_status_snapshot()`, call `active_lessons, lesson_parse_errors = collect_lessons(config, cwd, status="active")`, populate `active_lessons` and `active_lessons_count=len(active_lessons)`, and set `parse_errors_count=len(parse_errors) + len(lesson_parse_errors)`.
  - In `render_status_cockpit()`, add `Lessons: {snapshot.health.active_lessons_count} active` to `health_parts` and render the `ACTIVE LESSONS LEARNED ({len(snapshot.active_lessons)})` section right after `ACTIVE ARCHITECTURAL DECISIONS`, with severity coloring (`critical`/`high` red, `medium` yellow, `low` dim), scope label, and 6-item cap with overflow hint.

## 2. Data Contracts & Dependencies

- Reuses `LessonEntry` and `collect_lessons()` from `src/spechatch/lessons.py`.
- Additive-only changes to `StatusHealth` and `StatusSnapshot` JSON schema (`active_lessons_count` and `active_lessons`).

## 3. Test Strategy

- **`tests/test_status_cli.py`:**
  - Verify `spechatch status --local --no-color` and `spechatch status --local --json` with 0 lessons (empty state), active + retired lessons (only active counted/shown), >6 lessons (overflow hint in cockpit, all in JSON), and a malformed lesson file (`parse_errors_count` incremented).
- Run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
