# 000054 — Architectural Plan

## Overview

1. **Configuration Schema (`src/spechatch/config.py`)**:
   - Add `SecurityScannerFormat = Literal["ruff-json", "pip-audit-json", "npm-audit-json", "bandit-json", "sarif", "exit-code"]`.
   - Add `SecurityScannerConfig(BaseModel)` with `command`, `format`, `severity`, `timeout_seconds`.
   - Add `SecurityConfig(BaseModel)` with `fail_on` (default `"high"`) and `scanners: dict[str, SecurityScannerConfig]`.
   - Attach `security: SecurityConfig = Field(default_factory=SecurityConfig)` to `ProjectConfig`.

2. **Scanner Orchestrator & SARIF Renderer (`src/spechatch/security_scan.py`)**:
   - Extend `Category` in `src/spechatch/security_audit.py` to `Literal["secrets", "ai-rules", "workspace", "ci", "scanner"]`.
   - Implement parser functions:
     - `_parse_ruff_json(name, stdout, default_severity)`
     - `_parse_pip_audit_json(name, stdout, default_severity)`
     - `_parse_npm_audit_json(name, stdout, default_severity)`
     - `_parse_bandit_json(name, stdout, default_severity)`
     - `_parse_sarif_json(name, stdout, default_severity)`
     - `_parse_exit_code(name, exit_code, stdout, stderr, default_severity)`
   - Implement `run_security_scan()` using `subprocess.run(..., shell=True)` with timeout handling, missing-binary detection (`exit_code == 127` / `FileNotFoundError`), optional `run_security_audit()` merge (`include_audit=True`), and `fail_on` gating.
   - Implement `render_sarif(report)` mapping `critical`/`high` → `"error"`, `medium` → `"warning"`, `low` → `"note"` in SARIF 2.1.0 format.

3. **CLI, Manpage & MCP Server (`cli.py`, `manpage.py`, `mcp_server.py`)**:
   - Add `scan` subcommand under `spechatch security` (`--scanner`, `--include-audit`, `--fail-on`, `--allow-missing`, `--json`, `--sarif`, `-o/--output`).
   - Add `--sarif` and `-o/--output` to `spechatch security audit`.
   - Update `COMMAND_DOCS["security"]` in `src/spechatch/manpage.py`.
   - Add `SpechatchMCPToolset.security_scan(...)` and `@mcp.tool() def spechatch_security_scan(...)` (18th MCP tool).

4. **Docs & Tests**:
   - Update `README.md`, `docs/ai-agents-and-mcp.md`, regenerate `docs/cli-reference.md`.
   - Add `tests/test_security_scan.py` testing all 6 formats (`ruff-json`, `pip-audit-json`, `npm-audit-json`, `bandit-json`, `sarif`, `exit-code`), `--include-audit`, `--sarif -o`, missing binary + `--allow-missing`, unknown scanner error, and MCP `security_scan`.
