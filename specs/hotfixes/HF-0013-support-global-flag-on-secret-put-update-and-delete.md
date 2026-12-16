---
id: HF-0013
kind: hotfix
title: Support --global flag on secret put, edit, and delete
status: done
version: 0.86.2
created: 2026-12-16 09:57
updated: 2026-12-16 09:58
tests:
  required: true
  links:
    - tests/test_cli_secret.py
---

# HF-0013 — Support --global flag on secret put, edit, and delete

## 1. Incident Summary & Impact

When `spechatch doctor` detects a missing or invalid Incubator API key (or during multi-project setup in `spechatch setup`), it recommends remediation commands using `--global`:
- `spechatch secret put API_KEY <shk_...> --global --shared`
- `spechatch secret delete API_KEY --global && spechatch secret put API_KEY <working_shk_key> --global --shared`

Running those recommended commands fails with `spechatch: error: unrecognized arguments: --global`, because `secret get` and `secret list` accept `--global` while `secret put`, `secret edit`, and `secret delete` only declare `--local`.

## 2. Root Cause & Immediate Fix

- **Root Cause:** In `src/spechatch/cli.py`, `secret put`, `secret edit`, and `secret delete` default to the user-global store (`~/.config/spechatch/.env`) and only registered `--local`, omitting the explicit `--global` counterpart that `secret get` and `secret list` already provide.
- **Immediate Fix:**
  - Add a mutually exclusive `--local` / `--global` argument group to `secret put`, `secret edit`, and `secret delete` in `src/spechatch/cli.py` (`--global` targets `~/.config/spechatch/.env`, matching the default when neither flag is supplied, and passing both `--local` and `--global` fails with argparse mutual-exclusion error).
  - Update `docs/cli-reference.md` if needed for the new `--global` flag documentation.
  - Add regression tests in `tests/test_cli_secret.py` covering `put`, `edit`, and `delete` with `--global` (including `--global --shared`) and rejecting `--local --global` together.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a SpecHatch workspace with a configured global `.env` path, **WHEN** a user runs `spechatch secret put API_KEY shk_<key> --global --shared`, **THEN** the command exits `0` and saves `SPECHATCH_API_KEY` to the global store (`~/.config/spechatch/.env`).
- [x] **AC-2:** **GIVEN** an existing key in the global secret store, **WHEN** a user runs `spechatch secret edit API_KEY <new_val> --global --shared` and `spechatch secret delete API_KEY --global --shared`, **THEN** both commands exit `0` and update/remove the key in the global store.
- [x] **AC-3:** **GIVEN** any of `spechatch secret put`, `edit`, or `delete`, **WHEN** both `--local` and `--global` are passed together, **THEN** argparse rejects the invocation as mutually exclusive with a non-zero exit code.
- [x] **AC-4:** **GIVEN** the updated test suite in `tests/test_cli_secret.py`, **WHEN** `make test` is executed, **THEN** all existing and new secret CLI tests pass with 0 failures.
