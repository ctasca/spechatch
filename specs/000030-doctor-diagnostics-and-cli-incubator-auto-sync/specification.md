---
id: '000030'
kind: spec
title: Doctor Diagnostics and CLI Incubator Auto-Sync
status: done
version: 0.29.0
authors:
- ctasca
created: '2026-12-01 08:24'
updated: '2026-12-01 08:49'
files:
  - src/spechatch/doctor.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - src/spechatch/manpage.py
  - README.md
tests:
  required: true
  files:
    - tests/test_doctor_and_cli_auto_sync.py
---

# 000030 — Doctor Diagnostics and CLI Incubator Auto-Sync

## 1. Intent & Problem

Two everyday developer-experience gaps remain after Phase 5:
1. **No single-command workspace diagnostic:** Checking whether a repository's `spechatch.project.yml`, `constitution.md`, specs/roadmap, git pre-commit hook, agent skills/rules sync state, secret store permissions, shell completions/man pages, and Incubator/DB health are all healthy currently requires running 5+ separate commands.
2. **CLI commands ignore `SPECHATCH_INCUBATOR_AUTO_SYNC`:** Today `SPECHATCH_INCUBATOR_AUTO_SYNC=true` only applies to MCP tools (`000021`), so developers running `spechatch new`, `spechatch promote`, `spechatch roadmap sync`, `spechatch step`, or `spechatch test run` from the terminal still forget `--remote` and wonder why the Incubator DB wasn't updated.

This specification delivers Phase 6a: a dedicated `spechatch doctor` command (plus `spechatch_doctor` MCP tool) and unified `SPECHATCH_INCUBATOR_AUTO_SYNC` support across CLI commands with a `--local` opt-out and graceful offline fallback.

## 2. Scope & Non-Goals

### In Scope
- **New Diagnostic Module (`src/spechatch/doctor.py`):**
  - `DoctorCheck(name, status, summary, hint)` where `status` is `"ok" | "warn" | "error"`.
  - `DoctorReport(checks, passed, error_count, warn_count)`.
  - `run_doctor(cwd, *, config_path=None, global_env=None, skip_remote=False, timeout=5.0, strict=False) -> DoctorReport` executing 8 checks:
    1. `config`: `spechatch.project.yml` presence & Pydantic validation (`error` if missing/invalid).
    2. `constitution`: configured `constitution_file` exists & non-empty (`warn` if missing).
    3. `specs`: `verify_repository()` spec & roadmap drift check (`error` in strict mode or `warn` in advisory mode on findings).
    4. `git-hooks`: checks `.git/hooks/pre-commit` for `# managed-by: spechatch` (`warn` if missing).
    5. `agents`: `list_skills()` + `list_rules()` drift/missing check (`warn` with `spechatch agents sync` hint if any drifted/missing).
    6. `secrets`: checks secret store files (`~/.config/spechatch/.env`, `.spechatch/.env`) for safe `0600` permissions and reports `SPECHATCH_AUTHOR` / `SPECHATCH_INCUBATOR_AUTO_SYNC` status without ever printing secret values.
    7. `shell-docs`: checks whether shell completions (`_spechatch`, `spechatch`, `spechatch.fish`) and `spechatch.1` man page are installed (`ok` or `warn` with install hints).
    8. `incubator`: unless `skip_remote=True`, probes `GET /api/spechatch/v1/health` with `timeout`, reporting version and HTTP/DB latency (`warn` if unreachable so standalone local repos stay green).
- **CLI Command `spechatch doctor` (`src/spechatch/cli.py`):**
  - Registered under `LOCAL_COMMANDS`.
  - Options: `--json`, `--skip-remote`, `--timeout SECONDS` (default `5.0`), `--strict` (treat warnings as exit code `1`).
- **MCP Tool `spechatch_doctor` (`src/spechatch/mcp_server.py`):**
  - Exposes `doctor(skip_remote=False, timeout=5.0)` on `SpechatchMCPToolset` and registers `spechatch_doctor`.
- **CLI Auto-Sync (`SPECHATCH_INCUBATOR_AUTO_SYNC` + `--local` opt-out in `src/spechatch/cli.py`):**
  - Helper `_resolve_cli_remote(args, settings) -> tuple[bool, bool]` (`(use_remote, is_auto)`):
    - `--local` → `(False, False)` (overrides `SPECHATCH_INCUBATOR_AUTO_SYNC=true`).
    - `--remote` → `(True, False)` (hard-fails on Incubator errors, preserving existing behavior).
    - Neither → `(True, True)` when `settings.incubator_auto_sync` is `True`, else `(False, False)`.
  - Add `--local` flag (mutually exclusive with `--remote`) and wire `_resolve_cli_remote()` into:
    - `spechatch new`
    - `spechatch promote`
    - `spechatch roadmap sync`
    - `spechatch step`
    - `spechatch test` (`run` and `ingest`)
  - When `is_auto=True` and the Incubator is unreachable or rejects allocation, print a concise non-fatal `Warning: auto-sync skipped ...` to `stderr` and continue locally with exit code `0`.
- **Documentation & Tests:**
  - Add `COMMAND_DOCS["doctor"]` in `src/spechatch/manpage.py`.
  - Update `README.md` (`doctor` command, `--local` flag, updated `SPECHATCH_INCUBATOR_AUTO_SYNC` description, 14 MCP tools).
  - Add `tests/test_doctor_and_cli_auto_sync.py`.

### Non-Goals
- Auto-fixing issues inside `spechatch doctor` (read-only diagnostic; prints actionable hints).
- Changing default `SPECHATCH_INCUBATOR_AUTO_SYNC` (remains `false` by default).

## 3. Acceptance Criteria

- [x] **AC-1:** `spechatch doctor [--json] [--skip-remote] [--strict]` runs all 8 checks, exits `0` when no `error` checks fail (or `1` on `error` / `--strict` warnings), and never exposes secret values.
- [x] **AC-2:** `spechatch_doctor` MCP tool returns the structured diagnostic report.
- [x] **AC-3:** When `SPECHATCH_INCUBATOR_AUTO_SYNC=true`, `spechatch new`, `promote`, `roadmap sync`, `step`, and `test run` automatically sync with the Incubator without requiring `--remote`, and fall back gracefully with a warning if the server is offline.
- [x] **AC-4:** Passing `--local` to any of those commands suppresses auto-sync even when `SPECHATCH_INCUBATOR_AUTO_SYNC=true`, while explicit `--remote` still fails hard if unreachable.
- [x] **AC-5:** `tests/test_doctor_and_cli_auto_sync.py`, `tests/test_cli_help_and_man.py`, `tests/test_readme_docs.py`, and `spechatch verify` all pass with 0 issues.
