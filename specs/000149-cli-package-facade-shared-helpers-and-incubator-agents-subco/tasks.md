# 000149 — Atomic Tasks

- [x] **T1 — Create `src/spechatch/cli/` package & extract `_common.py`:** Move `src/spechatch/cli.py` to `src/spechatch/cli/__init__.py` and extract shared helpers into `src/spechatch/cli/_common.py`.
- [x] **T2 — Extract `src/spechatch/cli/incubator.py`:** Move Incubator, board, serve, admin, webhook, secret, mcp, and healthcheck handlers cleanly while preserving `spechatch.cli._build_incubator_server` and `spechatch.cli.run_mcp_server` monkeypatch seams.
- [x] **T3 — Extract `src/spechatch/cli/agents.py`:** Move init, setup, bootstrap, config, agents, marketplace, man, completion, ask, and install-hooks handlers cleanly.
- [x] **T4 — Add package-structure regression test & verify:** Add `000149` test in `tests/test_cli_help_and_man.py` and run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch verify`.
