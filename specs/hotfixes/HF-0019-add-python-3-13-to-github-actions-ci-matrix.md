---
id: HF-0019
kind: hotfix
title: Add Python 3.13 to GitHub Actions CI matrix
status: done
version: '0.102.4'
created: 2026-12-21 10:30
updated: 2026-12-21 10:37
files:
  - .github/workflows/ci.yml
  - tests/test_ci_and_packaging.py
tests:
  required: true
  paths:
    - tests/test_ci_and_packaging.py
---

# HF-0019 — Add Python 3.13 to GitHub Actions CI matrix

## 1. Incident Summary & Impact

Both `pyproject.toml` (PyPI classifiers: Python `3.11`, `3.12`, `3.13`) and `specs/constitution.md` (`Python >=3.11`, tested on `3.11–3.13`) advertise full Python 3.13 compatibility, but `.github/workflows/ci.yml` only executes `check` on Linux `3.11`/`3.12` + Windows `3.11`, and `macos-check` on `3.11`. Additionally, the weekly cron `0 6 * * 1` hits GitHub Actions' top-of-the-hour Monday backlog. As a result, regressions or native wheel incompatibilities on Python `3.12` (Windows/macOS) and `3.13` (Linux/Windows/macOS) are not caught by CI before release.

## 2. Root Cause & Immediate Fix

- **Root Cause:** `.github/workflows/ci.yml` omitted Python `3.13` on `ubuntu-latest`, omitted `3.12` and `3.13` on `windows-latest` and `macos-check`, used a `:00` Monday cron minute, and `tests/test_ci_and_packaging.py` only asserted OS presence rather than full `3.11`–`3.13` Python version matrix coverage.
- **Immediate Fix:**
  1. Update `jobs.check.strategy.matrix.include` in `.github/workflows/ci.yml` to run Python `"3.11"`, `"3.12"`, and `"3.13"` on both `ubuntu-latest` and `windows-latest`.
  2. Add `strategy.matrix.python-version: ["3.11", "3.12", "3.13"]` (with `fail-fast: false`) to `jobs.macos-check` (keeping it gated to `workflow_dispatch` and `schedule`), and shift the Monday schedule cron from `0 6 * * 1` to `23 6 * * 1` to avoid `:00` cron delays.
  3. Update `test_github_workflows_ci_and_release_are_valid` in `tests/test_ci_and_packaging.py` to assert Python `"3.11"`, `"3.12"`, and `"3.13"` coverage across `ubuntu-latest`, `windows-latest`, and `macos-check`.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** `.github/workflows/ci.yml`, **WHEN** the `check` job matrix is inspected, **THEN** both `ubuntu-latest` and `windows-latest` include Python `"3.11"`, `"3.12"`, and `"3.13"`, while `macos-latest` remains isolated in `macos-check`.
- [x] **AC-2:** **GIVEN** `.github/workflows/ci.yml`, **WHEN** `jobs.macos-check` and `on.schedule` are inspected, **THEN** `macos-check` runs a Python `["3.11", "3.12", "3.13"]` matrix on `workflow_dispatch` and `schedule` (with a non-`:00` Monday cron `23 6 * * 1`).
- [x] **AC-3:** **GIVEN** `tests/test_ci_and_packaging.py`, **WHEN** `make test`, `spechatch verify`, and `make check` execute, **THEN** `test_github_workflows_ci_and_release_are_valid` verifies full `3.11`–`3.13` matrix coverage across Linux, Windows, and macOS and all checks pass with zero errors.
