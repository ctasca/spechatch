---
id: '000133'
kind: spec
title: Automatic error_signature JUnit Matching in spechatch test run
status: done
epic_id: E-0010
depends_on:
  - '000132'
version: 0.122.0
created: 2026-12-24 08:44
updated: '2026-12-24 09:20'
tests:
  required: true
  files:
    - tests/test_lessons_junit_matching.py
    - tests/test_lessons.py
---

# 000133 — Automatic `error_signature` JUnit Matching in `spechatch test run`

## 1. Intent & Problem

Child Spec `000132` introduced Git-first retrospective lessons (`specs/lessons/LL-*.md`) with an optional `error_signature` field (plain substring or `re:<pattern>`). Today, when a test fails during `spechatch test run`, `spechatch test ingest`, or `spechatch_test_run` (MCP), SpecHatch reports failing test IDs and regressed specs, but does not automatically cross-reference JUnit `<failure>`/`<error>` messages and tracebacks against active `LL-*` error signatures.

Child Spec `000133` (Phase 2 of Epic `E-0010`) closes the deterministic failure-to-fix loop: whenever a JUnit failure or traceback matches an active `LL-*` lesson's `error_signature`, SpecHatch surfaces the matching lesson immediately in CLI output and MCP `spechatch_test_run` JSON results.

## 2. Scope & Non-Goals

### In Scope
- **Full JUnit failure/error text capture (`src/spechatch/junit.py`):**
  - Extend `JUnitCase` with `details: str | None = None` to preserve `<failure>` / `<error>` body text (stack traces, DB driver errors) alongside the `message` attribute.
  - Add `LessonMatch` model (`lesson_id`, `title`, `severity`, `file_path`, `error_signature`, `matched_tests`) and `match_failed_cases_to_lessons(cases, lessons)`.
- **Deterministic signature matcher (`src/spechatch/lessons.py`):**
  - Add `match_error_signature(signature: str, text: str) -> bool` supporting case-insensitive plain substring matching and `re:<pattern>` regex matching (`re.IGNORECASE`), safely returning `False` on malformed patterns without crashing test runs.
  - Match only `status == "active"` lessons (ignore `retired` and `promoted` lessons).
- **CLI surfacing (`src/spechatch/cli.py`):**
  - In both `spechatch test run` and `spechatch test ingest`, surface matched active `LL-*` lessons directly beneath each matching failed test (and in a summary block for any failed tests not attributed to a spec).
- **MCP surfacing (`src/spechatch/mcp_server.py`):**
  - Include `matched_lessons` in `spechatch_test_run` output with **zero new MCP tools** and zero schema budget growth.

### Out of Scope
- Incubator database persistence, REST API, Live Board SSE `lesson.*` events, and multi-dev concurrency tests (Child Spec `000134`).
- LLM-based traceback summarization or fuzzy semantic matching.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a JUnit XML `<testcase>` with a `<failure>` or `<error>` containing both a `message` attribute and traceback body text, **WHEN** `parse_junit_files()` parses the report, **THEN** `JUnitCase` preserves both `message` and `details` cleanly.
- [x] **AC-2:** **GIVEN** active `LL-*` lessons with plain substring and `re:<pattern>` `error_signature` values (plus retired/promoted lessons), **WHEN** `match_failed_cases_to_lessons()` evaluates failed JUnit cases, **THEN** only `active` lessons matching the failure `message` or `details` are returned, deduplicated and ordered by severity (`critical > high > medium > low`) then lesson ID.
- [x] **AC-3:** **GIVEN** a failing JUnit test matching an active `LL-*` lesson, **WHEN** `spechatch test ingest`, `spechatch test run`, or `spechatch_test_run` (MCP) executes, **THEN** CLI output prints the matched lesson ID, severity, title, and file path under the failing test (and for unattributed failing tests), and MCP `spechatch_test_run` returns `matched_lessons` without altering the 11/5 MCP tool surface.
- [x] **AC-4:** **GIVEN** all changes implemented for `000133`, **WHEN** `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, and `spechatch_test_run(remote=True)` execute, **THEN** all checks pass with zero errors and `000133` tests are attributed cleanly.

## 4. Edge Cases, Empty States & Error Handling

- **No `specs/lessons/` directory or zero lessons with `error_signature`:** Clean no-op (`matched_lessons: []`), zero extra CLI noise.
- **Passing or skipped test cases:** Never matched against `error_signature` even if `message` is populated.
- **Malformed regex in an edited `LL-*.md` file:** Caught safely in `match_error_signature()` (returns `False`) so `spechatch test run` never crashes due to a bad regex.
- **Unattributed failing tests:** Failing tests not linked to any spec's `tests.files` still get matched against `LL-*` and surfaced in a concise "Matched Lessons" section in CLI and in `matched_lessons` in MCP.

## 5. Clarifications / Open Questions

- None. Resolved in `BS-0006` / `E-0010`.
