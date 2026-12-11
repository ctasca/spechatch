# 000077 — Atomic Tasks

- [x] **T1 — Settings (`SPECHATCH_MCP_PROFILE`):** Add `mcp_profile: Literal["full", "core"] = "full"` to `SpechatchSettings` and `_OptionalSettingsFields` in `src/spechatch/settings.py`.
- [x] **T2 — MCP server profile gating & `touched_files`:** Add `MCP_CORE_TOOLS`, `_resolve_mcp_profile`, conditional tool registration in `create_mcp_server`/`run_mcp_server`, and `touched_files` merging in `SpechatchMCPToolset.context` + `spechatch_context` in `src/spechatch/mcp_server.py`.
- [x] **T3 — CLI `--profile` flag:** Add `--profile {full,core}` to `spechatch mcp` and forward it in `_cmd_mcp` in `src/spechatch/cli.py`.
- [x] **T4 — Docs & manpage sync:** Document `SPECHATCH_MCP_PROFILE` and `--profile core|full` in `.env.example`, `README.md`, `src/spechatch/manpage.py`, and regenerate `docs/cli-reference.md`.
- [x] **T5 — Tests & verification:** Add unit/integration tests in `tests/test_mcp_server.py` and `tests/test_settings.py`, run `make format`, `make typecheck`, `make test`, and verify all acceptance criteria (`AC-1`–`AC-6`).
