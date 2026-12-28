---
id: BUG-0021
kind: bugfix
title: Protect Actual SpecHatch Secret Env Paths in Default Sandbox deny_read and Security Audit
status: done
version: 0.134.6
created: 2026-12-28 15:12
updated: '2026-12-28 15:22'
scope:
  - src/spechatch/config.py
  - src/spechatch/security_audit.py
  - spechatch.project.yml
  - docs/project-config-reference.md
  - tests/test_sandbox_compiler.py
  - tests/test_security_audit.py
tests:
  required: true
  paths:
    - tests/test_sandbox_compiler.py
    - tests/test_security_audit.py
---

# BUG-0021 — Protect Actual SpecHatch Secret Env Paths in Default Sandbox deny_read and Security Audit

## 1. Bug Summary & Reproduction Steps

1. Run `spechatch init` or inspect `default_project_config(...).sandbox.deny_read` (and `spechatch.project.yml`).
2. Observe that `sandbox.deny_read` defaults to `["~/.config/spechatch/secrets.env", ".env", ".env.*", "~/.ssh", "~/.aws"]`.
3. Compare against SpecHatch's actual secret stores in `src/spechatch/secrets.py` and `src/spechatch/settings.py`: `~/.config/spechatch/.env` (user-global) and `.spechatch/.env` (repo-local). `~/.config/spechatch/secrets.env` does not exist, leaving both real SpecHatch secret stores unprotected by default.

## 2. Root Cause

`_default_sandbox_deny_read()` in `src/spechatch/config.py` and `_CORE_SANDBOX_DENY_READ` in `src/spechatch/security_audit.py` hardcoded `~/.config/spechatch/secrets.env` from an early sandbox draft instead of SpecHatch's actual secret files (`~/.config/spechatch/.env` and `.spechatch/.env`).

## 3. Proposed Fix

1. Update `_default_sandbox_deny_read()` in `src/spechatch/config.py` to:
   `["~/.config/spechatch/.env", ".spechatch/.env", ".env", ".env.*", "~/.ssh", "~/.aws"]`.
2. Update `_CORE_SANDBOX_DENY_READ` in `src/spechatch/security_audit.py` to require `".env"`, `".spechatch/.env"`, `"~/.config/spechatch/.env"`, `"~/.ssh"`, and `"~/.aws"`.
3. Synchronize `spechatch.project.yml` (per `LL-0001`), `docs/project-config-reference.md`, and regression tests in `tests/test_sandbox_compiler.py` and `tests/test_security_audit.py`.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** a newly generated `ProjectConfig` via `default_project_config()`, **WHEN** inspecting `sandbox.deny_read` and compiling IDE sandbox configs (`compile_sandbox_policies`), **THEN** both `"~/.config/spechatch/.env"` and `".spechatch/.env"` are included in `deny_read` (and compiled `.claude/settings.json` / `.aiignore`), and the non-existent `"~/.config/spechatch/secrets.env"` path is no longer emitted by default.
- [x] **AC-2:** **GIVEN** a `.claude/settings.json` sandbox config audited by `spechatch security audit`, **WHEN** `sandbox.filesystem.denyRead` omits `"~/.config/spechatch/.env"` or `".spechatch/.env"`, **THEN** `_scan_sandbox_configs()` reports a missing core deny-read finding; when both real secret paths plus `.env`, `~/.ssh`, and `~/.aws` are present, it reports zero missing-path findings.
- [x] **AC-3:** **GIVEN** `spechatch.project.yml` and `docs/project-config-reference.md`, **WHEN** inspected after the fix, **THEN** both list `"~/.config/spechatch/.env"` and `".spechatch/.env"` in `sandbox.deny_read` and contain no default reference to `"~/.config/spechatch/secrets.env"`.
