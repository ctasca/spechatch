---
id: HF-0017
kind: hotfix
title: Default Git pre-commit hook prompt to No in setup wizard
status: done
version: 0.99.1
created: 2026-12-19 11:06
updated: '2026-12-19 11:10'
tests:
  required: true
  paths:
    - tests/test_setup_wizard.py
---

# HF-0017 — Default Git pre-commit hook prompt to No in setup wizard

## 1. Incident Summary & Impact

In Step 5 of `spechatch setup` (`run_setup_wizard`), the prompt `"Install managed Git pre-commit hook (runs 'spechatch verify --staged')?"` defaulted to `default=True` (`[Y/n]`). Users accepting defaults or running `spechatch setup --yes` unexpectedly had `.git/hooks/pre-commit` installed, which can interfere with existing hook managers (`pre-commit`, `lefthook`, `husky`) or surprise developers during initial onboarding.

## 2. Root Cause & Immediate Fix

In `src/spechatch/wizard.py`, change `default=True` to `default=False` (`[y/N]`) on the `prompter.confirm(...)` call for installing the managed Git pre-commit hook. Users can still explicitly opt in with `y` during the wizard or run `spechatch install-hooks` later.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a Git repository where `spechatch setup --yes` (or default prompt answers) runs, **WHEN** Step 5 executes, **THEN** `.git/hooks/pre-commit` is NOT installed by default.
- [x] **AC-2:** **GIVEN** a Git repository where a user explicitly confirms `True` for the Git pre-commit hook prompt in `run_setup_wizard`, **WHEN** Step 5 executes, **THEN** `.git/hooks/pre-commit` is installed cleanly.
