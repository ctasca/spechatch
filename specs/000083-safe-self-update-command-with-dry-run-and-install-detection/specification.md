---
id: '000083'
kind: spec
title: Safe Self-Update Command with Dry-Run and Install Detection (spechatch setup
  self-update)
status: done
version: 0.76.0
epic_id: E-0005
depends_on:
  - '000081'
authors:
  - ctasca
created: '2026-12-14 09:33'
updated: '2026-12-14 09:55'
files:
  - src/spechatch/self_update.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_setup_self_update.py
    - tests/test_readme_docs.py
---

# 000083 — Safe Self-Update Command with Dry-Run and Install Detection (spechatch setup self-update)

## 1. Intent & Problem

Developers who install `spechatch` globally (via `uv tool`, `pipx`, or `pip`) often stay on older versions without noticing, causing stale MCP server binaries or drifted managed skills/rules. `spechatch setup self-update` checks PyPI for a newer release, auto-detects how `spechatch` was installed, safely refuses to overwrite editable local development checkouts, previews the exact upgrade command with `--dry-run`, executes the upgrade on confirmation, and reminds users to run `spechatch agents sync` and restart any running `spechatch mcp` server.

## 2. Scope & Non-Goals

### In Scope
- Add `self-update` subcommand under `spechatch setup` in `src/spechatch/cli.py`:
  - `spechatch setup self-update [--dry-run] [--yes] [--check] [--json]`
- Create `src/spechatch/self_update.py` containing:
  - `SelfUpdateError` exception and `SelfUpdatePlan` Pydantic model (`current_version`, `latest_version`, `update_available`, `install_method`, `upgrade_command`, `editable_checkout`, `executed`, `dry_run`, `post_upgrade_hints`).
  - `detect_install_method(...)` detecting `editable` (via PEP 610 `direct_url.json`), `uv_tool` (`uv tool upgrade spechatch`), `pipx` (`pipx upgrade spechatch`), or `pip` (`<python> -m pip install --upgrade spechatch`).
  - `fetch_latest_pypi_version(...)` querying `https://pypi.org/pypi/spechatch/json` using stdlib `urllib.request` and honoring `get_settings().timeout` (or CLI `--timeout`).
  - `compare_versions(current, latest)` comparing SemVer release tuples without external dependencies.
  - `run_self_update(...)` executing safely (`subprocess.run(argv, shell=False)`) only when confirmed (`--yes` or interactive confirm), never executing on `--dry-run`, `--check`, up-to-date, or editable dev checkouts.
- Always surface post-upgrade guidance (`spechatch agents sync` to refresh managed skills/rules, and restarting any running `spechatch mcp` server process).
- Update `src/spechatch/manpage.py` and regenerate `docs/cli-reference.md`.

### Out of Scope
- Adding new core dependencies (uses Python stdlib `urllib.request`, `importlib.metadata`, `subprocess`).
- Auto-restarting external IDE MCP server processes (prints a clear reminder instead).
- Updating editable local Git checkouts via `git pull` automatically (refuses cleanly and instructs the developer).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** an installed `spechatch` version older than the mocked PyPI latest version, **WHEN** `spechatch setup self-update --dry-run` is executed, **THEN** the command exits with code `0`, displays current vs. latest version, detected install method, exact upgrade command, and post-upgrade `spechatch agents sync` / MCP restart hints without executing any subprocess.
- [x] **AC-2:** **GIVEN** an installed `spechatch` version equal to or newer than PyPI's latest version, **WHEN** `spechatch setup self-update --check` or `spechatch setup self-update` is executed, **THEN** the command exits with code `0` and reports that `spechatch` is already up to date without executing any subprocess.
- [x] **AC-3:** **GIVEN** a newer version is available on PyPI, **WHEN** `spechatch setup self-update --check` is executed, **THEN** the command exits with code `2` without executing any subprocess (and emits valid JSON when `--json` is also passed).
- [x] **AC-4:** **GIVEN** an editable local development installation (`direct_url.json` with `dir_info.editable = true`) and a newer PyPI version, **WHEN** `spechatch setup self-update --yes` is executed, **THEN** the command refuses to overwrite the editable checkout, executes zero subprocesses, exits with code `1`, and suggests `git pull` + `uv sync`.
- [x] **AC-5:** **GIVEN** a non-editable `uv_tool`, `pipx`, or `pip` installation and a newer PyPI version, **WHEN** `spechatch setup self-update --yes` is executed, **THEN** the command invokes the corresponding upgrade command (`uv tool upgrade spechatch`, `pipx upgrade spechatch`, or `<python> -m pip install --upgrade spechatch`) with `shell=False`, exits with code `0` on success, and prints post-upgrade reminders.

## 4. Edge Cases, Empty States & Error Handling

- **Network / PyPI unreachable or timeout:** Catches `URLError` / `TimeoutError` / `JSONDecodeError`, raises `SelfUpdateError`, prints a clear error to `stderr`, and exits with code `1`.
- **Non-TTY without `--yes` / `--dry-run` / `--check`:** Exits immediately with code `1` and instructs the user to pass `--yes` or `--dry-run`.
- **Upgrader subprocess fails (non-zero return code):** Propagates failure with exit code `1` and clear error message.
- **Docs & CLI reference sync:** Regenerate `docs/cli-reference.md` via `uv run --all-extras spechatch man --markdown -o docs/cli-reference.md`.

## 5. Clarifications / Open Questions

- None — install detection, `--dry-run`, `--check`, editable refusal, and post-upgrade hints are defined in `E-0005`.
