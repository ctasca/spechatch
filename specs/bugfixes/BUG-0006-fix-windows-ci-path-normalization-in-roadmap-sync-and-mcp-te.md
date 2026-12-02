---
id: BUG-0006
kind: bugfix
title: Fix Windows CI path normalization in roadmap sync and MCP test_run test
status: done
version: 0.38.1
authors:
- ctasca
created: '2026-12-01 15:47'
updated: '2026-12-01 15:48'
files:
  - src/spechatch/cli.py
tests:
  required: true
  files:
    - tests/test_cli_spec_lifecycle.py
    - tests/test_mcp_auto_sync.py
---

# BUG-0006 — Fix Windows CI path normalization in roadmap sync and MCP test_run test

## 1. Root Cause

The first `windows-latest` GitHub Actions CI run surfaced two Windows path handling issues:
1. `src/spechatch/cli.py` (`roadmap sync`) formatted the relative roadmap path using `Path.__str__`, printing `Updated specs\ROADMAP.md` on Windows instead of the POSIX-normalized `Updated specs/ROADMAP.md` used across `spechatch` CLI and MCP outputs.
2. `tests/test_mcp_auto_sync.py` (`test_mcp_test_run_local_auto_sync_and_fallback`) interpolated raw Windows paths (`C:\Users\runneradmin\...`) into a double-quoted YAML scalar via string `.replace(...)`, causing `yaml.safe_load` to fail on invalid `\U`/`\r` YAML escape sequences.

## 2. Fix

- Normalize `rel` with `.as_posix()` in `src/spechatch/cli.py` when printing `Updated <rel>` / `Unchanged <rel>` during `spechatch roadmap sync`.
- Update `tests/test_mcp_auto_sync.py` to configure `tests.runners.fake.command` via `yaml.safe_load` / `yaml.safe_dump` with quoted executable and script paths so Windows backslashes and spaces are properly escaped.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `spechatch roadmap sync` on Windows or POSIX, **WHEN** the roadmap file is created or updated, **THEN** stdout prints POSIX-normalized `Updated specs/ROADMAP.md` (or `Unchanged specs/ROADMAP.md`).
- [x] **AC-2:** **GIVEN** `test_mcp_test_run_local_auto_sync_and_fallback` on Windows, **WHEN** `spechatch.project.yml` is written with the fake runner command, **THEN** `yaml.safe_load` parses the file without escape errors and `toolset.test_run(remote=False)` returns `passed: True`.
- [x] **AC-3:** **GIVEN** the full test suite and verification checks, **WHEN** `make check` and `spechatch verify` run, **THEN** all lint, typecheck, test, and verification checks pass with 0 issues.
