# 000098 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/security_audit.py`:**
  - Import `json` and `tomllib` (stdlib, zero new dependencies).
  - Define `_CORE_SANDBOX_DENY_READ = (".env", "~/.config/spechatch/secrets.env", "~/.ssh", "~/.aws")` and `_JUNIE_WILDCARD_PATTERNS = {"*", ".*", "^.*$", ".+", "^.+$"}`.
  - Implement `_scan_sandbox_configs(cwd: Path) -> tuple[list[SecurityFinding], int]`:
    - Inspects `.claude/settings.json`, `.cursor/sandbox.json`, `.codex/config.toml`, `.aiignore`, and `.junie/allowlist.json` if present under `cwd`.
    - Emits typed `SecurityFinding` objects with `category="workspace"` and actionable remediation strings.
    - Handles JSON/TOML decode errors cleanly via `sandbox_malformed_config` (`low`).
  - Invoke `_scan_sandbox_configs(cwd)` inside `_scan_workspace()` and merge findings + scanned file count.

## 2. Data Contracts & Dependencies

- **Finding codes (all `category="workspace"`):**
  - `sandbox_disabled_claude` (`high`), `sandbox_fail_open_claude` (`medium`), `sandbox_missing_secret_deny_claude` (`medium`)
  - `sandbox_disabled_cursor` (`high`), `sandbox_wide_read_boundary_cursor` (`medium`)
  - `sandbox_disabled_codex` (`critical`), `sandbox_open_network_codex` (`medium`)
  - `sandbox_aiignore_missing_env` (`medium`), `sandbox_junie_default_allow` (`high`), `sandbox_junie_secret_read_allowed` (`high`), `sandbox_junie_wildcard_executable` (`high`)
  - `sandbox_malformed_config` (`low`)
- **MCP surface:** Unchanged (`spechatch_security(mode="audit", category="workspace")` automatically includes all new findings with zero token-budget impact).
- **Dependencies:** Zero new dependencies.

## 3. Test Strategy

- **`tests/test_security_audit.py`:**
  - Add unit + CLI + MCP tests covering `AC-1` through `AC-6`:
    - Unsafe Claude Code, Cursor, Codex, `.aiignore`, and `.junie/allowlist.json` fixtures verifying exact codes, severities, and exit codes.
    - Clean compiled workspace (`compile_sandbox_policies` across all 5 targets) verifying `0` sandbox findings via both CLI and `SpechatchMCPToolset.security_audit()`.
    - Malformed JSON/TOML resilience (`sandbox_malformed_config`, no crash).
- **Quality Gate:** Run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
