# 000018 — Atomic Tasks

- [x] **T1 — Claude Code & Codex agent targets (`src/spechatch/agents.py`):** Support `claude` (`.claude/skills/*/SKILL.md` + consolidated `CLAUDE.md`) and `codex` (consolidated `AGENTS.md`) in `sync_skills`, `sync_rules`, `list_skills`, and `list_rules` with non-destructive managed-file guards.
- [x] **T2 — Native MCP toolset & server (`src/spechatch/mcp_server.py`):** Implement `SpechatchMCPToolset` (3 resources + 10 local/remote tools), lazy `FastMCP` registration (`create_mcp_server`, `run_mcp_server`), and `[mcp]` optional extra in `pyproject.toml`.
- [x] **T3 — Wire `spechatch mcp` CLI command (`src/spechatch/cli.py`):** Add `mcp` to `LOCAL_COMMANDS`, register `spechatch mcp [--transport stdio|streamable-http] [--host] [--port]`, and handle missing `[mcp]` extra gracefully.
- [x] **T4 — Tests & docs:** Add `tests/test_agents_claude_codex.py` and `tests/test_mcp_server.py`, update `README.md` with `claude`/`codex` targets and `spechatch mcp` configuration, and verify with `spechatch test` and `spechatch verify`.
