---
id: '000149'
kind: spec
title: CLI Package Facade, Shared Helpers, and Incubator & Agents Subcommand Modules
status: done
epic_id: E-0013
version: 0.135.2
estimate: 5
created: 2026-12-29 13:03
updated: '2026-12-29 13:19'
scope:
  - src/spechatch/cli.py
  - src/spechatch/cli/**
  - tests/test_cli_help_and_man.py
tests:
  required: true
  paths:
    - tests/test_cli_help_and_man.py
    - tests/test_mcp_server.py
    - tests/test_incubator_sse_shutdown.py
    - tests/test_cli_secret.py
    - tests/test_windows_compat.py
    - tests/test_spinner.py
---

# 000149 — CLI Package Facade, Shared Helpers, and Incubator & Agents Subcommand Modules

## 1. Intent & Problem

Part 1 of Epic `E-0013` (origin: `CR-0001`). `src/spechatch/cli.py` is currently 9,804 lines with 56 `_cmd_*` handlers and 81 importing test/source files. Converting `src/spechatch/cli.py` into a backward-compatible `src/spechatch/cli/` package and extracting shared helpers (`_common.py`), Incubator/server/auth commands (`incubator.py`), and Agent/setup/docs commands (`agents.py`) establishes the modular architecture while keeping every public import and test monkeypatch target 100% intact.

## 2. Scope & Non-Goals

### In Scope
- Convert `src/spechatch/cli.py` into `src/spechatch/cli/__init__.py` preserving all public entrypoints (`main`, `run_cli`, `build_parser`, `LOCAL_COMMANDS`, `INCUBATOR_COMMANDS`, `configure_windows_stdio`) and existing monkeypatch targets (`run_mcp_server`, `_build_incubator_server`, `cli_spinner`, `getpass`, `_ORIGINAL_STDOUT_ENCODING`).
- Extract **`src/spechatch/cli/_common.py`** containing shared CLI helpers (`_get_version`, `_resolve_config_path`, `_resolve_active_locale`, `_resolve_cli_remote`, `_print_sync_report`, `_print_asset_statuses`, `_print_config_mutation`, `_add_list_sync_subparsers`, `_GroupedCommandHelpFormatter`, `_attach_command_descriptions`, `_sort_subparsers_alphabetically`).
- Extract **`src/spechatch/cli/incubator.py`** containing Incubator, server, auth, secrets, webhooks, board, healthcheck, and MCP command handlers (`_build_incubator_server`, `_cmd_serve`, `_cmd_board`, `_cmd_admin`, `_cmd_incubator`, `_cmd_webhook`, `_cmd_secret`, `_resolve_secret_prefix`, `_cmd_mcp`, `_cmd_healthcheck`).
- Extract **`src/spechatch/cli/agents.py`** containing project setup, config, agents, marketplace, manpage, completion, ask, and hooks command handlers (`_cmd_init`, `_cmd_setup`, `_cmd_bootstrap`, `_cmd_config`, `_print_market_entries`, `_cmd_agents_market`, `_cmd_agent_group`, `_cmd_man`, `_cmd_completion`, `_cmd_ask`, `_cmd_install_hooks`).
- Keep `000149` strictly behavior-preserving (zero CLI flag, help output, exit code, or MCP behavior changes).

### Out of Scope
- Extracting `specs`, `memory`, `roadmap`, or `quality` handlers (covered by `000150` and `000151`).
- Splitting `build_parser()` subparser registration for commands still in `__init__.py` (completed across `000150` and `000151`).
- Changing any CLI flags, output text, or exit codes.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the converted `src/spechatch/cli/` package (`__init__.py`, `_common.py`, `incubator.py`, `agents.py`), **WHEN** importing `main`, `run_cli`, `build_parser`, `LOCAL_COMMANDS`, `INCUBATOR_COMMANDS`, or `configure_windows_stdio` from `spechatch.cli`, **THEN** all imports succeed identically to the previous single-file `cli.py` and `pyproject.toml`'s `spechatch.cli:main` entrypoint works unchanged.
- [x] **AC-2:** **GIVEN** the extracted modules `src/spechatch/cli/_common.py`, `src/spechatch/cli/incubator.py`, and `src/spechatch/cli/agents.py`, **WHEN** inspecting their structure and line counts, **THEN** each extracted module is `< 1,500` lines, owns its cohesive domain handlers cleanly, and preserves monkeypatch compatibility (`spechatch.cli.run_mcp_server`, `spechatch.cli._build_incubator_server`, `spechatch.cli.cli_spinner`, `spechatch.cli.getpass.getpass`, `spechatch.cli._ORIGINAL_STDOUT_ENCODING`).
- [x] **AC-3:** **GIVEN** the full test suite and quality gates, **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all 618+ tests (including `test_cli_help_and_man.py`, `test_readme_docs.py`, `test_mcp_server.py`, `test_incubator_sse_shutdown.py`, `test_cli_secret.py`, `test_windows_compat.py`, and `test_spinner.py`) pass with zero regressions and `docs/cli-reference.md` matches `render_markdown_reference()` byte-for-byte.

## 4. Edge Cases, Empty States & Error Handling

- **Monkeypatch indirection:** `_cmd_serve` and `_cmd_mcp` must resolve `_build_incubator_server` and `run_mcp_server` through `spechatch.cli` (the package facade) so `monkeypatch.setattr("spechatch.cli._build_incubator_server", ...)` and `monkeypatch.setattr("spechatch.cli.run_mcp_server", ...)` continue intercepting calls cleanly.
- **No circular imports:** `_common.py` must depend only on core non-CLI `spechatch.*` modules; `incubator.py` and `agents.py` import helpers from `_common.py`, and `__init__.py` imports handlers from `incubator.py` and `agents.py`.
- **Windows stdio compatibility:** `configure_windows_stdio` and `_ORIGINAL_STDOUT_ENCODING` remain on `spechatch.cli` (`__init__.py`) so `tests/test_windows_compat.py` stays 100% compatible.

## 5. Clarifications / Open Questions

- None.
