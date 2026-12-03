---
id: HF-0006
kind: hotfix
title: Decouple macOS CI job from push and PR matrix
status: done
version: 0.51.1
authors:
- ctasca
created: '2026-12-03 14:21'
updated: '2026-12-03 14:23'
files:
  - .github/workflows/ci.yml
tests:
  required: true
  files:
    - tests/test_ci_and_packaging.py
---

# HF-0006 — Decouple macOS CI job from push and PR matrix

## 1. Incident Summary & Impact

GitHub Actions CI runs on `push` and `pull_request` repeatedly fail on the `macos-latest` (`macOS arm64`) matrix entry with an infrastructure error:

> `Internal server error. The job was not acquired by Runner of type hosted even after multiple attempts. Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times.`

Because `macos-latest` is part of the blocking `check` matrix on every `push` and `pull_request`, transient GitHub macOS arm64 runner capacity shortages break the CI badge and block PR merges even when all Linux and Windows checks pass.

## 2. Root Cause & Immediate Fix

- **Root Cause:** `.github/workflows/ci.yml` includes `macos-latest` in the blocking `check` job matrix executed on every `push` and `pull_request`. Runner acquisition failures occur before job execution begins, so `continue-on-error` cannot prevent workflow failure.
- **Immediate Fix:**
  1. Keep `ubuntu-latest` (Python `3.11` & `3.12`) and `windows-latest` (Python `3.11`) in the blocking `check` matrix for `push` and `pull_request`.
  2. Add `workflow_dispatch` and a weekly `schedule` (`cron: "0 6 * * 1"`) trigger to `.github/workflows/ci.yml`.
  3. Move the `macos-latest` (Python `3.11`) verification into a dedicated `macos-check` job gated by `if: github.event_name == 'workflow_dispatch' || github.event_name == 'schedule'`.
  4. Update `tests/test_ci_and_packaging.py` to assert the decoupled `check` matrix and `macos-check` job configuration.

### Out of Scope
- Provisioning self-hosted macOS runners or modifying `.github/workflows/release.yml`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `.github/workflows/ci.yml`, **WHEN** a `push` or `pull_request` event triggers CI, **THEN** the `check` matrix runs only on `ubuntu-latest` (Python 3.11 & 3.12) and `windows-latest` (Python 3.11) without `macos-latest`.
- [x] **AC-2:** **GIVEN** `.github/workflows/ci.yml`, **WHEN** a `workflow_dispatch` or weekly `schedule` event triggers CI, **THEN** the dedicated `macos-check` job runs on `macos-latest` (Python 3.11) executing ruff, mypy, pytest, and `spechatch verify`.
- [x] **AC-3:** **GIVEN** the updated workflow and tests, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks pass with 0 issues.
