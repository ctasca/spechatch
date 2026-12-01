---
id: BUG-0007
kind: bugfix
title: Pin astral-sh/setup-uv to v10.4.0 in GitHub Actions workflows
status: done
version: 0.39.1
authors:
- ctasca
created: '2026-12-01 16:21'
updated: '2026-12-01 16:24'
files:
  - .github/workflows/ci.yml
  - .github/workflows/release.yml
tests:
  required: true
  files:
    - tests/test_ci_and_packaging.py
---

# BUG-0007 — Pin `astral-sh/setup-uv` to `v10.4.0` in GitHub Actions workflows

## 1. Root Cause

`astral-sh/setup-uv` does not publish a floating `v10` major tag (only exact SemVer tags such as `v10.4.0`), causing GitHub Actions to fail with `Unable to resolve action astral-sh/setup-uv@v10, repository or version not found`.

## 2. Fix

Pin `astral-sh/setup-uv@v10.4.0` in `.github/workflows/ci.yml` and `.github/workflows/release.yml`, and update `tests/test_ci_and_packaging.py` to assert `astral-sh/setup-uv@v10.4.0`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `.github/workflows/ci.yml` and `.github/workflows/release.yml`, **WHEN** parsed as YAML, **THEN** both reference `astral-sh/setup-uv@v10.4.0` (an exact published GitHub release tag).
- [x] **AC-2:** **GIVEN** `tests/test_ci_and_packaging.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks pass with 0 issues.
