---
id: HF-0035
kind: hotfix
title: Auto-Discover Project Root in spechatch mcp From Subdirectories and Workspace
  Plugins
status: done
version: 0.139.2
created: 2026-12-31 10:23
updated: '2026-12-31 10:33'
tests:
  required: true
  files:
  - tests/test_mcp_server.py
  - tests/test_concurrent_mcp_incubator_simulation.py
scope:
- src/spechatch/mcp_server.py
---

# HF-0035 — Auto-Discover Project Root in spechatch mcp From Subdirectories and Workspace Plugins

## 1. Incident Summary & Impact

When Antigravity (or another IDE) launches a workspace plugin MCP server configured at `.agents/plugins/spechatch/mcp_config.json` with `"command": "spechatch", "args": ["mcp"]` (as documented in `docs/ai-agents-and-mcp.md`), the IDE sets the subprocess working directory to the plugin directory (`.agents/plugins/spechatch/`) rather than the repository root.

Because `SpechatchMCPToolset` only inspects `cwd / "spechatch.project.yml"`, every MCP tool call fails with:
`Configuration file not found: <repo>/.agents/plugins/spechatch/spechatch.project.yml`
and `spechatch_doctor` reports missing config, missing Git repo, and missing `.spechatch/.env` secrets. The same failure occurs when launching `spechatch mcp` from any subdirectory (e.g., a monorepo package) or with `--config /path/to/spechatch.project.yml` from outside the repo.

## 2. Root Cause & Immediate Fix

`SpechatchMCPToolset.__init__` in `src/spechatch/mcp_server.py` stores `self.cwd = cwd.resolve()` directly without:
1. Deriving the project root from an explicit `--config` / `SPECHATCH_CONFIG` file path when provided, or
2. Walking up parent directories from `cwd` to locate `spechatch.project.yml`.

**Fix:** Add a bounded, read-only `_resolve_mcp_project_root(cwd, config_path=..., global_env=...)` helper invoked by `SpechatchMCPToolset.__init__`:
- If an explicit `config_path` (or absolute `SPECHATCH_CONFIG`) resolves to an existing file, set `self.cwd = cfg_path.parent`.
- Otherwise, walk upward from `cwd.resolve()` checking `(candidate / settings.config).is_file()`. Stop walking at the first `.git` repository root boundary (if no config is found there) or filesystem root so the server never escapes into `$HOME` or `/` outside the repository.
- If no `spechatch.project.yml` is found (e.g., Glama container inspection in an empty directory), fall back to `cwd.resolve()` with zero change to MCP tool count, schemas, or descriptions.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a Git repository with `spechatch.project.yml` at the repo root and a workspace plugin subdirectory `.agents/plugins/spechatch/`, **WHEN** `SpechatchMCPToolset(cwd=repo / ".agents/plugins/spechatch")` initializes and executes `context()` / `doctor()`, **THEN** `toolset.cwd` resolves to the repository root and `spechatch.project.yml`, `specs/`, and Git state are discovered cleanly.
- [x] **AC-2:** **GIVEN** a directory outside the repository and an explicit `config_path` pointing to `<repo>/spechatch.project.yml`, **WHEN** `SpechatchMCPToolset(cwd=outside_dir, config_path=repo / "spechatch.project.yml")` initializes, **THEN** `toolset.cwd` resolves to `<repo>` and tool calls succeed against `<repo>`.
- [x] **AC-3:** **GIVEN** a Git repository without `spechatch.project.yml` nested inside a parent directory that DOES contain a `spechatch.project.yml` (or an empty non-Git container directory without any config), **WHEN** `SpechatchMCPToolset(cwd=nested_subdir)` initializes, **THEN** walk-up stops at the `.git` boundary (never escaping the repo) and falls back to `nested_subdir.resolve()` without raising on init.
- [x] **AC-4:** **GIVEN** multi-developer concurrent MCP sessions in `tests/test_concurrent_mcp_incubator_simulation.py` (per `DEC-0001`), **WHEN** a simulated developer invokes `spechatch_context` / `spechatch_doctor` via a workspace plugin subdirectory, **THEN** all concurrent operations succeed across SQLite, PostgreSQL, MySQL, and MariaDB with zero MCP surface budget regressions.
