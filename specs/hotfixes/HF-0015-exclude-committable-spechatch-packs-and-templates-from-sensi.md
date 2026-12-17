---
id: HF-0015
kind: hotfix
title: Exclude committable .spechatch packs and templates from sensitive_file_tracked
status: done
created: 2026-12-17 16:55
updated: 2026-12-17 17:00
tests:
  required: true
  links:
    - tests/test_security_audit.py
---

# HF-0015 — Exclude committable `.spechatch` packs and templates from `sensitive_file_tracked`

## 1. Incident Summary & Impact

Running `spechatch security audit` on any repository that commits custom/installed agent packs (`.spechatch/packs/**`), custom template overrides (`.spechatch/templates/**`), or `.spechatch/.gitignore` fails with `critical` `sensitive_file_tracked` findings on every tracked file under `.spechatch/` (e.g. 182 false-positive criticals on harmless `SKILL.md`, `LICENSE.txt`, and `.spechatch-source.json` files).

This directly contradicts `.spechatch/.gitignore` and official SpecHatch documentation, which intentionally keep `.spechatch/packs/`, `.spechatch/templates/`, and `.spechatch/.gitignore` committable in Git while ignoring only `.spechatch/.env` (local secrets).

## 2. Root Cause & Immediate Fix

- **Root cause:** In `src/spechatch/security_audit.py` (`_scan_workspace`), the Git-tracked sensitive file check used a blanket `or tracked.startswith(".spechatch/")` predicate, treating every file inside `.spechatch/` as a leaked secret.
- **Immediate fix:** Replace `tracked.startswith(".spechatch/")` with a targeted check that flags secret env files under `.spechatch/` (`.spechatch/.env`, `.spechatch/.env.*` excluding `.env.example`/`.env.sample`/`.env.template`, and `.spechatch/*.env`) while allowing committable `.spechatch/packs/**`, `.spechatch/templates/**`, and `.spechatch/.gitignore`. Standard `_SENSITIVE_TRACKED_NAMES` (`.env`, `.env.local`, `.env.production`) and `_SENSITIVE_TRACKED_EXTS` (`.pem`, `.key`, `.p12`, `.pfx`) continue to be flagged everywhere, including inside `.spechatch/`.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a Git repository tracking `.spechatch/packs/skills/demo/SKILL.md`, `.spechatch/templates/bugfix.md`, and `.spechatch/.gitignore`, **WHEN** `spechatch security audit --category workspace` executes, **THEN** it reports `0` `sensitive_file_tracked` findings for those files.
- [x] **AC-2:** **GIVEN** a Git repository tracking `.spechatch/.env`, `.spechatch/.env.local`, `.spechatch/secrets.env`, or `.spechatch/packs/private.key`, **WHEN** `spechatch security audit --category workspace` executes, **THEN** each sensitive file is still flagged as `critical` `sensitive_file_tracked`.
- [x] **AC-3:** **GIVEN** the updated workspace scanner and regression tests in `tests/test_security_audit.py`, **WHEN** `make lint`, `make typecheck`, and `make test` execute, **THEN** all checks pass with `0` failures.
