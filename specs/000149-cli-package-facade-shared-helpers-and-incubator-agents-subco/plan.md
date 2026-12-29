# 000149 — Technical Plan

## 1. Architecture & Modules

Convert `src/spechatch/cli.py` into a Python package `src/spechatch/cli/`:

- `src/spechatch/cli/__init__.py` — Public facade preserving `main`, `run_cli`, `_dispatch_cli`, `build_parser`, `LOCAL_COMMANDS`, `INCUBATOR_COMMANDS`, `configure_windows_stdio`, `_ORIGINAL_STDOUT_ENCODING`, re-exported monkeypatch symbols (`run_mcp_server`, `_build_incubator_server`, `cli_spinner`, `getpass`), and remaining handlers pending `000150`/`000151`.
- `src/spechatch/cli/_common.py` — Shared CLI helpers (`_get_version`, `_resolve_config_path`, `_resolve_active_locale`, `_resolve_cli_remote`, `_print_sync_report`, `_print_asset_statuses`, `_print_config_mutation`, `_add_list_sync_subparsers`, `_GroupedCommandHelpFormatter`, `_attach_command_descriptions`, `_sort_subparsers_alphabetically`).
- `src/spechatch/cli/incubator.py` — Incubator, board, server, auth/admin, webhooks, secrets, healthcheck, and MCP handlers (`_build_incubator_server`, `_cmd_serve`, `_cmd_board`, `_cmd_admin`, `_cmd_incubator`, `_cmd_webhook`, `_cmd_secret`, `_resolve_secret_prefix`, `_cmd_mcp`, `_cmd_healthcheck`).
- `src/spechatch/cli/agents.py` — Init, setup, bootstrap, config, agents, marketplace, manpage, completion, ask, and hooks handlers (`_cmd_init`, `_cmd_setup`, `_cmd_bootstrap`, `_cmd_config`, `_print_market_entries`, `_cmd_agents_market`, `_cmd_agent_group`, `_cmd_man`, `_cmd_completion`, `_cmd_ask`, `_cmd_install_hooks`).

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero changes to CLI arguments, exit codes, JSON payloads, or `pyproject.toml` `[project.scripts]` (`spechatch = "spechatch.cli:main"`).
- Strict acyclic import graph: `_common.py` ← `incubator.py` / `agents.py` ← `__init__.py` (with lazy `import spechatch.cli as cli_facade` only inside `_cmd_serve` / `_cmd_mcp` for monkeypatch-compatible lookup).

## 3. Test Strategy

- Existing full 618-test suite (`tests/test_cli_help_and_man.py`, `tests/test_readme_docs.py`, `tests/test_mcp_server.py`, `tests/test_incubator_sse_shutdown.py`, `tests/test_cli_secret.py`, `tests/test_windows_compat.py`, `tests/test_spinner.py`, and all other CLI tests).
- Add a focused regression test in `tests/test_cli_help_and_man.py` verifying the `spechatch.cli` package structure (`_common`, `incubator`, `agents`), public facade exports, and `< 1,500`-line limit on each extracted submodule.
