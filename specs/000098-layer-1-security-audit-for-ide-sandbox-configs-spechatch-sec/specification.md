---
id: 000098
kind: spec
title: Layer 1 Security Audit for IDE Sandbox Configs (spechatch security audit)
status: done
epic_id: E-0007
version: 0.90.0
depends_on:
- 000096
created: 2026-12-16 16:25
updated: 2026-12-16 16:39
tests:
  required: true
  links:
    - tests/test_security_audit.py
---

# 000098 — Layer 1 Security Audit for IDE Sandbox Configs (spechatch security audit)

## 1. Intent & Problem

Specs `000096` and `000097` enable teams to declare and compile canonical IDE sandbox configs across Claude Code, Cursor, OpenAI Codex CLI, JetBrains / IntelliJ, and VS Code. However, developers or contributors can still accidentally commit overly permissive or broken sandbox files (for example, `insecure_none` in `.cursor/sandbox.json`, `danger-full-access` in `.codex/config.toml`, `sandbox.enabled: false` in `.claude/settings.json`, or a `.junie/allowlist.json` that auto-allows reading secrets or running arbitrary commands).

As Child Spec 3 of Epic `E-0007`, this specification extends SpecHatch's deterministic, offline Layer 1 security audit (`spechatch security audit` and `spechatch_security(mode="audit")`) under the `workspace` category to inspect committed IDE sandbox and ignore files, flag unsafe configurations with structured severities and remediation guidance, and export them cleanly via JSON and SARIF 2.1.0.

## 2. Scope & Non-Goals

### In Scope
- Adding `_scan_sandbox_configs(cwd: Path) -> tuple[list[SecurityFinding], int]` in `src/spechatch/security_audit.py`, invoked as part of `_scan_workspace()` (so it runs under `category="all"` and `category="workspace"` in CLI, `spechatch security scan --include-audit`, SARIF export, and `spechatch_security` MCP tool).
- Auditing the following repo-local IDE sandbox and ignore files when present:
  - **Claude Code (`.claude/settings.json`):**
    - `sandbox.enabled is False` → `sandbox_disabled_claude` (`high`)
    - `sandbox.failIfUnavailable is False` → `sandbox_fail_open_claude` (`medium`)
    - `sandbox.filesystem.denyRead` missing core secret paths (`.env`, `~/.config/spechatch/secrets.env`, `~/.ssh`, `~/.aws`) → `sandbox_missing_secret_deny_claude` (`medium`)
  - **Cursor (`.cursor/sandbox.json`):**
    - `type == "insecure_none"` → `sandbox_disabled_cursor` (`high`)
    - `readBoundary` missing or not `"workspace"` → `sandbox_wide_read_boundary_cursor` (`medium`)
  - **OpenAI Codex CLI (`.codex/config.toml`):**
    - `sandbox_mode == "danger-full-access"` → `sandbox_disabled_codex` (`critical`)
    - `sandbox_workspace_write.network_access is True` → `sandbox_open_network_codex` (`medium`)
  - **JetBrains / IntelliJ (`.aiignore` and repo-local `.junie/allowlist.json`):**
    - `.aiignore` exists without ignoring `.env` → `sandbox_aiignore_missing_env` (`medium`)
    - `.junie/allowlist.json` has `defaultBehavior == "allow"` → `sandbox_junie_default_allow` (`high`)
    - `.junie/allowlist.json` has any `rules.readSecretFile.rules` entry with `action == "allow"` → `sandbox_junie_secret_read_allowed` (`high`)
    - `.junie/allowlist.json` has a wildcard `rules.executables.rules` pattern (`.*`, `.+`, `*`) with `action == "allow"` → `sandbox_junie_wildcard_executable` (`high`)
  - **Malformed sandbox configs:** Invalid JSON/TOML in any of the above files → `sandbox_malformed_config` (`low`) without crashing the audit.
- Ensuring zero findings on clean workspaces (no sandbox files present) and on workspaces freshly compiled by `spechatch sandbox compile` with safe defaults (`network.mode: none` or `allowlist`, `fail_if_unavailable: true`, default `deny_read`).
- Adding comprehensive unit, CLI, and MCP tests in `tests/test_security_audit.py`.

### Out of Scope
- Scanning user-global home directory files (`~/.claude/settings.json`, `~/.cursor/sandbox.json`, `~/.codex/config.toml`, `~/.junie/allowlist.json`, `~/.gemini/antigravity-cli/settings.json`).
- Adding a new top-level security audit category (reusing `workspace` keeps CLI flags and the `spechatch_security` MCP tool schema 100% unchanged and within the `000094` token budget).
- `spechatch doctor` OS sandbox prerequisite checks and drift detection (`E-0007` Child Spec 4).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a repository containing `.claude/settings.json` with `sandbox.enabled: false`, `sandbox.failIfUnavailable: false`, or missing core `denyRead` secret paths, **WHEN** `spechatch security audit --category workspace --json` runs, **THEN** it reports `sandbox_disabled_claude` (`high`), `sandbox_fail_open_claude` (`medium`), and/or `sandbox_missing_secret_deny_claude` (`medium`) with actionable remediation text.
- [x] **AC-2:** **GIVEN** a repository containing `.cursor/sandbox.json` with `type: "insecure_none"` or without `readBoundary: "workspace"`, **WHEN** `spechatch security audit --category workspace --json` runs, **THEN** it reports `sandbox_disabled_cursor` (`high`) and/or `sandbox_wide_read_boundary_cursor` (`medium`).
- [x] **AC-3:** **GIVEN** a repository containing `.codex/config.toml` with `sandbox_mode = "danger-full-access"` or `sandbox_workspace_write.network_access = true`, **WHEN** `spechatch security audit --category workspace --json` runs, **THEN** it reports `sandbox_disabled_codex` (`critical`) and/or `sandbox_open_network_codex` (`medium`).
- [x] **AC-4:** **GIVEN** a repository containing `.aiignore` missing `.env`, or `.junie/allowlist.json` with `defaultBehavior: "allow"`, an allowed `readSecretFile` rule, or a wildcard `executables` rule (`.*`), **WHEN** `spechatch security audit --category workspace --json` runs, **THEN** it reports `sandbox_aiignore_missing_env` (`medium`), `sandbox_junie_default_allow` (`high`), `sandbox_junie_secret_read_allowed` (`high`), and/or `sandbox_junie_wildcard_executable` (`high`).
- [x] **AC-5:** **GIVEN** a workspace freshly compiled by `spechatch sandbox compile` across all 5 targets with safe defaults (`fail_if_unavailable: true`, default `deny_read`, `network.mode: allowlist` or `none`), **WHEN** `spechatch security audit --category workspace` and `spechatch_security(mode="audit", category="workspace")` run, **THEN** `0` sandbox audit findings are reported and the audit passes (`passed: true`).
- [x] **AC-6:** **GIVEN** malformed JSON/TOML in a committed sandbox config file (`.claude/settings.json`, `.cursor/sandbox.json`, `.codex/config.toml`, `.junie/allowlist.json`), **WHEN** `spechatch security audit --category workspace --json` runs, **THEN** it reports `sandbox_malformed_config` (`low`) without raising an unhandled exception or exposing any secret values.

## 4. Edge Cases, Empty States & Error Handling

- **No sandbox files present:** `_scan_sandbox_configs` returns `([], 0)` with zero false positives.
- **`.claude/settings.json` without a `sandbox` key:** Treated as a non-sandbox Claude settings file (0 sandbox findings; does not falsely complain about disabled sandbox).
- **Comments and blank lines in `.aiignore`:** Ignore `#`-prefixed comments and whitespace when checking whether `.env` (or `.env*`) is covered.
- **Wildcard detection in `.junie/allowlist.json`:** Normalize pattern strings and flag overly permissive regexes (`.*`, `^.*$`, `.+`, `^.+$`, `*`) when `action == "allow"`.
- **SARIF & MCP compatibility:** All findings use `SecurityFinding` with `category="workspace"` so existing SARIF 2.1.0 export (`--sarif`) and `spechatch_security(mode="audit"|"all")` work automatically with zero schema changes.

## 5. Clarifications / Open Questions

- None. All findings integrate cleanly into `security_audit.py`'s existing `workspace` category and `SecurityFinding` model.
