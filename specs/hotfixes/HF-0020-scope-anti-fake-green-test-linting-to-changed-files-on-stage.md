---
id: HF-0020
kind: hotfix
title: Scope anti-fake-green test linting to changed files on staged/diff and surface opt-out hints
status: done
version: '0.103.1'
created: 2026-12-21 11:34
updated: 2026-12-21 11:34
files:
  - src/spechatch/test_lint.py
  - src/spechatch/verify.py
  - tests/test_tdle_test_lint.py
tests:
  required: true
  paths:
    - tests/test_tdle_test_lint.py
---

# HF-0020 — Scope anti-fake-green test linting to changed files on staged/diff and surface opt-out hints

## 1. Incident Summary & Impact

In multi-developer teams with `verify.lint_tests: true` enabled in `spechatch.project.yml`, running `spechatch verify --staged` (pre-commit) or `spechatch verify --diff <base>` (PR CI) currently lints every linked test file in the repository instead of only the test files changed in the commit/PR. Consequently, an untouched legacy skipped test or helper test authored by another teammate blocks unrelated PRs. Additionally, `fake_green_unconditional_skip` and `fake_green_trivial_assert` findings do not mention the inline `spechatch: allow-fake-green` opt-out comment for legitimate quarantined tests.

## 2. Root Cause & Immediate Fix

- **Root Cause:** `verify_repository()` called `lint_linked_tests(config, specs, cwd, spec_id=spec_id)` without passing the active `staged_list` filter, and skip/trivial finding messages omitted the inline opt-out hint.
- **Immediate Fix:**
  1. Add an optional `only_files: set[str] | None = None` filter to `lint_linked_tests()` in `src/spechatch/test_lint.py` so callers can restrict linting to changed files.
  2. In `src/spechatch/verify.py`, pass `only_files=set(staged_list)` when `staged_list` is non-empty (`--staged` / `--diff <base>`) and `spec_id is None`, while bare `spechatch verify --lint-tests` (no `--staged`/`--diff`) continues auditing all linked test files across the repo.
  3. Surface the inline opt-out hint (`# spechatch: allow-fake-green` for Python, `// spechatch: allow-fake-green` for JS/TS, Go, Rust, PHP) in `fake_green_unconditional_skip` and `fake_green_trivial_assert` finding messages.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a multi-spec repository with `verify.lint_tests: true` and an untouched legacy test file containing `@pytest.mark.skip`, **WHEN** a developer runs `spechatch verify --staged` or `--diff <base>` touching only a clean test file, **THEN** verification passes with zero `fake_green_*` findings from the untouched legacy test file.
- [x] **AC-2:** **GIVEN** the same repository, **WHEN** the developer either modifies the legacy test file in `--staged`/`--diff` OR runs a full repo audit (`spechatch verify --lint-tests` without `--staged`/`--diff`), **THEN** the `fake_green_unconditional_skip` finding is reported and includes the `spechatch: allow-fake-green` opt-out hint.
- [x] **AC-3:** **GIVEN** all changes and regression tests in `tests/test_tdle_test_lint.py`, **WHEN** `spechatch test run` and `make check` execute, **THEN** all checks (`ruff`, `mypy`, `pytest`, and `spechatch verify --lint-tests`) pass with zero errors.
