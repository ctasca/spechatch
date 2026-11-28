---
id: '000008'
kind: spec
title: Executable Hook Runner, Task Step Sync, and Git Hook Installer
status: done
epic_id: E-0002
version: 0.9.0
authors:
- carlo.tasca
created: 2026-11-27 17:04
updated: 2026-11-28 10:15
tests:
  required: true
  pytest:
  - tests/test_hooks_and_step.py
---

# 000008 — Executable Hook Runner, Task Step Sync, and Git Hook Installer

## 1. Intent & Problem

`spechatch.project.yml` declares a `hooks:` section, and specs track atomic tasks in `tasks.md`, yet nothing executes those hooks, syncs granular task progress, or wires `spechatch` into Git's pre-commit lifecycle. Teams need a clean, simplified hook schema (`before-spec` and `after-spec` with optional per-hook `kinds:` filtering), a `spechatch step` command to report task progress, and a safe `spechatch install-hooks` installer for `.git/hooks/pre-commit`.

## 2. Scope & Non-Goals

### In Scope
- **Simplified Hook Schema (`src/spechatch/config.py` & `spechatch init`):**
  - Keep only `before-spec` and `after-spec` in `HooksConfig` (removing unused `before-spec-step` and `after-spec-step`).
  - Add optional `kinds: list[str] | None` filter on `HookCommand` (omitted = runs for all kinds; e.g. `kinds: [hotfix]` or `kinds: [epic]`).
  - Ensure `spechatch init` generates the simplified `hooks:` block and update `spechatch-incubator-blueprint.md` and `spechatch.project.yml`.
- **Executable Hook Runner (`src/spechatch/hooks.py`):**
  - Execute matching `before-spec` and `after-spec` hooks during `spechatch new` (with `--no-hooks` opt-out).
  - Pass a structured JSON `HookPayload` (`event`, `project`, `kind`, `spec_id`, `title`, `status`, `tasks_done`, `tasks_total`, `cwd`) on `stdin`.
  - Default `hooks.before-spec` and `hooks.after-spec` to empty lists (`[]`) so every configured hook command is a real executable command.
  - Abort spec creation without writing files if any `before-spec` hook exits non-zero.
- **Task Step Sync (`spechatch step <spec_id>`):**
  - Parse `tasks.md` checkboxes for `<spec_id>` and print granular progress (e.g. `000008: 3/4 tasks complete`).
  - When `--remote` is passed, upsert the updated progress to the incubator ledger.
- **Git Pre-Commit Hook Installer (`spechatch install-hooks`):**
  - Idempotently install a managed `.git/hooks/pre-commit` script (`# managed-by: spechatch`, chmod `0755`) invoking `spechatch verify --staged`.
  - Support Git worktrees (`.git` file pointing to `gitdir: ...`), refuse unmanaged overwrites unless `--force`, and support `--uninstall`.

### Out of Scope
- Implementing `spechatch verify --staged` itself (Spec `000009`).
- JUnit XML ingestion and HTTP webhook delivery (Spec `000010`).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a project configures custom shell commands under `hooks.before-spec` or `hooks.after-spec` (optionally filtered by `kinds:`) and runs `spechatch new`, THE SYSTEM SHALL execute only matching hooks in order, pass JSON `HookPayload` on `stdin`, and abort spec creation without writing files if a `before-spec` hook exits non-zero.
- [x] **AC-2:** WHEN `spechatch init` generates `spechatch.project.yml`, THE SYSTEM SHALL emit `before-spec: []` and `after-spec: []` under `hooks:` (omitting `before-spec-step`, `after-spec-step`, and non-existent placeholder commands).
- [x] **AC-3:** WHEN a user runs `spechatch step <spec_id>`, THE SYSTEM SHALL parse `tasks.md` checkbox counts (`tasks_done/tasks_total`) and, when `--remote` is passed, upsert the updated progress to the incubator ledger.
- [x] **AC-4:** WHEN a user runs `spechatch install-hooks` in a Git repository or worktree, THE SYSTEM SHALL create an executable (`0755`) `.git/hooks/pre-commit` containing `# managed-by: spechatch` invoking `spechatch verify --staged`, and re-running it SHALL be idempotent.
- [x] **AC-5:** WHEN `.git/hooks/pre-commit` already exists without `# managed-by: spechatch`, THE SYSTEM SHALL fail with a clear error unless `--force` is provided; WHEN `--uninstall` is passed, THE SYSTEM SHALL remove only a managed hook.

## 4. Edge Cases, Empty States & Error Handling

- **Not a Git repository (`.git` missing):** `spechatch install-hooks` exits `1` with a clear error message.
- **Git worktree (`.git` file with `gitdir:`):** Resolve the target `gitdir` so `hooks/pre-commit` installs cleanly.
- **Unknown `<spec_id>` on `spechatch step`:** Exit `1` with `Error: Spec '<id>' not found.`
- **Hook timeout:** Enforce a `30s` default timeout and surface a clear `HookError`.
- **`--no-hooks`:** Skip all configured hooks cleanly on `spechatch new`.

## 5. Clarifications / Open Questions

- None. Simplified `hooks:` schema (`before-spec`, `after-spec` + optional `kinds:`) confirmed by human checkpoint.
