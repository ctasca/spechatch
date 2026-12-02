---
id: HF-0004
kind: hotfix
title: Sort CLI commands and subcommands alphabetically in help output
status: done
version: 0.15.1
authors:
- carlo.tasca
created: 2026-11-28 14:23
updated: 2026-11-28 14:23
tests:
  required: true
  pytest:
  - tests/test_readme_docs.py
---

# HF-0004 — Sort CLI commands and subcommands alphabetically in help output

## 1. Incident / Symptom

`spechatch --help` and nested subcommand `--help` outputs listed commands in registration order rather than alphabetical order, making the 22+ commands harder to scan.

## 2. Fix

- Add `_sort_subparsers_alphabetically(parser)` in `src/spechatch/cli.py` and invoke it before returning from `build_parser()`, sorting both `choices` (usage metavar) and `_choices_actions` (help listing) recursively for top-level and nested subcommands.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a user runs `spechatch --help` (or any nested subcommand `--help`), THE SYSTEM SHALL display all available commands in strict alphabetical order in both the usage summary and the command list.
