# 000133 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/lessons.py`:** Add `match_error_signature(signature: str, text: str) -> bool` handling case-insensitive substring matching and `re:<pattern>` regex search (catching `re.error` safely).
- **`src/spechatch/junit.py`:**
  - Add `details: str | None = None` to `JUnitCase` and populate it from `elem.text.strip()` in `parse_junit_files()`.
  - Add `LessonMatch(BaseModel)` (`lesson_id`, `title`, `severity`, `file_path`, `error_signature`, `matched_tests`) and `match_failed_cases_to_lessons(cases: list[JUnitCase], lessons: list[LessonEntry]) -> list[LessonMatch]`.
- **`src/spechatch/cli.py`:**
  - Add `_print_matched_lessons_for_test()` / `_print_unattributed_matched_lessons()` helpers and call them in `_cmd_test_ingest()` and `_cmd_test_run()`.
- **`src/spechatch/mcp_server.py`:**
  - In `SpechatchMCPToolset.test_run()`, collect active lessons, run `match_failed_cases_to_lessons(cases, active_lessons)`, and include `"matched_lessons"` in the response payload.

## 2. Data Contracts & Dependencies

- **New dependencies:** None.
- **MCP surface:** Strictly unchanged (11 `full` / 5 `core` tools; zero schema parameter changes).
- **Backward compatibility:** `JUnitCase.details` defaults to `None`; `matched_lessons` is an additive field on `spechatch_test_run` responses.

## 3. Test Strategy

- `tests/test_lessons_junit_matching.py`:
  - Unit tests for `JUnitCase.details` parsing from XML with both `message` attribute and traceback body.
  - Unit tests for `match_error_signature()` (plain substring, case-insensitive, `re:<pattern>`, invalid regex safety, empty strings).
  - Unit tests for `match_failed_cases_to_lessons()` (active-only filtering, severity ordering, deduplication, passing/skipped ignored).
  - CLI integration tests for `spechatch test ingest` (attributed & unattributed failures printing matched `LL-*` lessons).
  - MCP `SpechatchMCPToolset.test_run()` test asserting `matched_lessons` in output.
