# 000053 — Architectural Plan

## Overview

1. **Core Audit Engine (`src/spechatch/security_audit.py`)**:
   - Define `Severity = Literal["critical", "high", "medium", "low"]`, `Category = Literal["secrets", "ai-rules", "workspace", "ci"]`, `SEVERITY_RANK`, `SecurityFinding`, and `SecurityAuditReport`.
   - Implement focused, composable scanners:
     - `_scan_secrets(cwd, files)` — compiled regex detectors with placeholder filtering and inline suppression support (`spechatch-security-ignore`).
     - `_scan_ai_rules(cwd, config)` — scans `.agents/`, `.cursor/`, `.claude/`, `.github/copilot-instructions.md`, `CLAUDE.md`, `AGENTS.md`, and `specs/` for invisible/bidi/tag Unicode characters and `curl|sh`/`wget|bash` shell pipes.
     - `_scan_workspace(cwd, config, global_env)` — checks `.gitignore` coverage for `.env`, git-tracked sensitive files via `git ls-files`, `spechatch.project.yml` plaintext secrets and non-HTTPS remote URLs, and POSIX file permissions (`os.name != "nt"`) on `.env` / global `.env`.
     - `_scan_ci_workflows(cwd)` — parses/scans `.github/workflows/*.{yml,yaml}` for unpinned `@main`/`@master`/`@HEAD` actions and `permissions: write-all`.
   - `run_security_audit()` aggregates findings, computes `summary_by_severity`, and sets `passed = not any(SEVERITY_RANK[f.severity] >= SEVERITY_RANK[fail_on] for f in findings)`.

2. **CLI, Completions & Manpage (`cli.py`, `completion.py`, `manpage.py`)**:
   - Add `"security"` to `LOCAL_COMMANDS` in `cli.py` with subcommand `audit` (`--category`, `--fail-on`, `--json`).
   - Add `"security": ["audit"]` to shell completions in `completion.py` and `COMMAND_DOCS["security"]` in `manpage.py`.

3. **Native MCP Server (`src/spechatch/mcp_server.py`)**:
   - Add `SpechatchMCPToolset.security_audit(category="all", fail_on="high")` and register `@mcp.tool() def spechatch_security_audit(...)` (17th MCP tool).

4. **Docs & Verification**:
   - Update `README.md`, `docs/ai-agents-and-mcp.md`, and regenerate `docs/cli-reference.md` via `spechatch man --markdown -o docs/cli-reference.md`.
   - Add comprehensive unit tests in `tests/test_security_audit.py` (including dogfooding on the `spechatch` repository itself) and update `tests/test_mcp_server.py`.
