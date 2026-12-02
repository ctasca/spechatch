---
id: HF-0002
kind: hotfix
title: Add automatic .gitignore inside global and local spechatch secret directories
status: done
version: 0.12.1
authors:
- carlo.tasca
created: 2026-11-28 12:59
updated: 2026-11-28 12:59
tests:
  required: true
  pytest:
  - tests/test_secrets.py
---

# HF-0002 — Add automatic .gitignore inside global and local spechatch secret directories

## 1. Incident / Symptom

Developers who track `~/.config` in a dotfiles repository (or initialize `.spechatch/` before root `.gitignore` is updated) could accidentally stage secrets stored in `~/.config/spechatch/.env` or `.spechatch/.env` because neither directory creates a self-contained `.gitignore` (like `.pytest_cache/.gitignore`).

## 2. Fix

- In `src/spechatch/secrets.py` (`_ensure_dir_gitignore`, called by `_write_env_lines`):
  - When creating/writing secrets in the global config directory (`~/.config/spechatch/`), automatically create `.gitignore` containing `# Created by spechatch automatically.\n*\n` if missing.
  - When creating/writing secrets in a repo-local `.spechatch/` directory, automatically create `.spechatch/.gitignore` containing `# Created by spechatch automatically.\n*\n!templates/\n!templates/**\n` if missing (ignoring all local secrets while keeping optional custom `.spechatch/templates/` trackable).
  - Never overwrite an existing `.gitignore` in either directory.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `put_secret()` writes to `~/.config/spechatch/.env` (or any non-`.spechatch` global directory), THE SYSTEM SHALL create a `.gitignore` file containing `*` inside that directory if not already present.
- [x] **AC-2:** WHEN `put_secret()` writes to `<repo>/.spechatch/.env`, THE SYSTEM SHALL create `<repo>/.spechatch/.gitignore` ignoring `*` while allowing `!templates/` and `!templates/**`.
- [x] **AC-3:** WHEN a `.gitignore` already exists in the secrets directory, THE SYSTEM SHALL preserve it untouched.
