---
id: '000015'
kind: spec
title: Unified Test Runner and Remote Health Ingest Command
status: done
version: 0.15.0
authors:
- carlo.tasca
created: 2026-11-28 14:08
updated: 2026-11-28 14:12
tests:
  required: true
  pytest:
  - tests/test_junit_ingest_and_webhooks.py
  - tests/test_readme_docs.py
---

# 000015 — Unified Test Runner and Remote Health Ingest Command

## 1. Intent & Problem

Updating spec `health` (`untested` → `healthy` | `regressed`) in the incubator currently requires running two manual shell commands (`pytest --junitxml=/tmp/junit.xml` followed by `spechatch test ingest --junit /tmp/junit.xml --commit $(git rev-parse --short HEAD) --branch $(git branch --show-current) --remote`). Providing a single ergonomic `spechatch test run [--remote]` command automates running configured test runners into a temporary JUnit XML file, detecting the current Git commit and branch, attributing results to linked specs, and optionally ingesting them to the incubator in one step.

## 2. Scope & Non-Goals

### In Scope
- **`spechatch test run` Sub-action (`src/spechatch/cli.py` & `src/spechatch/junit.py`):**
  - `spechatch test run [--runner NAME] [--commit SHA] [--branch NAME] [--remote]`.
  - Executes configured `tests.runners` from `spechatch.project.yml` (all runners by default, or filtered via `--runner NAME`), substituting `{report}` with a temporary JUnit XML path and `{targets}` with empty string (full test suite).
  - Auto-detects Git `--commit` (`git rev-parse --short HEAD`) and `--branch` (`git branch --show-current`) when omitted (gracefully falling back to `None` outside Git repos).
  - Parses generated JUnit XML report(s), attributes results to all local specs, prints `[HEALTHY]` / `[REGRESSED]` summary, and when `--remote` is passed POSTs results to `POST /api/spechatch/v1/projects/{slug}/tests/ingest`.
  - Cleans up temporary JUnit XML files automatically.
  - Exits `1` if any runner exits non-zero or any attributed spec has failures; exits `0` otherwise.
- **Documentation & Blueprint Sync:**
  - Update `README.md` (`spechatch test run --remote`) and mark the TODO completed in `spechatch-incubator-blueprint.md`.

### Out of Scope
- Parallel multi-runner execution or custom runner plugins.
- Changing existing `spechatch test [spec_id]` or `spechatch test ingest --junit ...` behavior.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a user runs `spechatch test run`, THE SYSTEM SHALL execute configured `tests.runners` into temporary JUnit XML file(s), attribute passing/failing cases to linked specs, print `[HEALTHY]` / `[REGRESSED]` counts, and exit `0` when all tests pass (or `1` when any fail).
- [x] **AC-2:** WHEN a user runs `spechatch test run --remote`, THE SYSTEM SHALL auto-detect Git commit & branch (unless explicitly overridden via `--commit`/`--branch`), push attributed results to `POST /projects/{slug}/tests/ingest`, and update live spec `health` in the incubator DB.
- [x] **AC-3:** WHEN `--runner NAME` is passed, THE SYSTEM SHALL execute only that named runner (exiting `1` with a clear error if `NAME` is not in `tests.runners`).
- [x] **AC-4:** WHEN no `tests.runners` are configured in `spechatch.project.yml`, THE SYSTEM SHALL exit `1` with a clear configuration message.

## 4. Edge Cases, Empty States & Error Handling

- **Runner exits non-zero AND produces JUnit XML (normal test failure):** Still parse and attribute the JUnit XML (and push regressions with `--remote`!) before exiting `1`.
- **Runner exits non-zero WITHOUT producing JUnit XML (crash/import error):** Print stderr/exit code clearly and exit `1`.
- **Non-Git directory:** Git commit/branch auto-detection returns `None` without crashing.
- **Note for `spechatch` itself:** Update `spechatch.project.yml`'s pytest runner command to `uv run --extra incubator pytest {targets} --junitxml={report}` so running `spechatch test run --remote` inside this repo preserves the `[incubator]` extra.

## 5. Clarifications / Open Questions

- None. Implements the planned ergonomics TODO from `spechatch-incubator-blueprint.md`.
