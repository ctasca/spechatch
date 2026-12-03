---
id: '000054'
kind: spec
title: Configurable Security Scanner Orchestrator and SARIF Export (spechatch security scan)
status: done
version: 0.53.0
authors:
- ctasca
created: '2026-12-03 15:44'
updated: '2026-12-03 15:58'
files:
  - src/spechatch/config.py
  - src/spechatch/security_audit.py
  - src/spechatch/security_scan.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - src/spechatch/mcp_server.py
  - README.md
  - docs/ai-agents-and-mcp.md
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_security_scan.py
    - tests/test_security_audit.py
    - tests/test_mcp_server.py
---

# 000054 — Configurable Security Scanner Orchestrator and SARIF Export (`spechatch security scan`)

## 1. Intent & Problem

Layer 1 (`spechatch security audit`, spec `000053`) provides fast, zero-dependency checks for SDD and AI-agent workspaces. Teams also rely on ecosystem-specific SAST, secret, and dependency vulnerability scanners (`ruff --select S`, `pip-audit`, `npm audit`, `bandit`, `gitleaks`, `semgrep`, `trivy`, `cargo-audit`). Without a unified orchestrator, every repository runs ad-hoc commands with incompatible output formats, and AI agents cannot inspect external scanner findings through a single normalized schema or export SARIF 2.1.0 reports for GitHub Code Scanning.

`spechatch security scan` (Layer 2) mirrors `spechatch test` by executing scanners declared under `security.scanners:` in `spechatch.project.yml`, normalizing findings into the shared `SecurityFinding` schema, optionally merging Layer 1 `security audit` findings, and exporting human-readable text, `--json`, or `--sarif` (SARIF 2.1.0).

## 2. Scope & Non-Goals

### In Scope
- Schema extension in `src/spechatch/config.py`:
  - `SecurityScannerConfig` (`command: str`, `format: Literal["ruff-json", "pip-audit-json", "npm-audit-json", "bandit-json", "sarif", "exit-code"] = "exit-code"`, `severity: Literal["critical", "high", "medium", "low"] = "high"`, `timeout_seconds: int = 300`).
  - `SecurityConfig` (`fail_on: Literal["critical", "high", "medium", "low"] = "high"`, `scanners: dict[str, SecurityScannerConfig] = Field(default_factory=dict)`).
  - Add optional `security: SecurityConfig = Field(default_factory=SecurityConfig)` field to `ProjectConfig` (fully backward-compatible with existing `spechatch.project.yml` files).
- Extend `Category` in `src/spechatch/security_audit.py` to include `"scanner"` so Layer 1 and Layer 2 share `SecurityFinding`.
- New module `src/spechatch/security_scan.py`:
  - `ScannerRunResult` (`name`, `command`, `format`, `exit_code`, `status: Literal["passed", "failed", "missing", "error"]`, `findings_count`, `error`) and `SecurityScanReport` (`project`, `passed`, `fail_on`, `include_audit`, `scanners_run`, `summary_by_severity`, `findings`).
  - Deterministic structured output parsers for `ruff-json`, `pip-audit-json`, `npm-audit-json`, `bandit-json`, `sarif`, and universal `exit-code` fallback.
  - `run_security_scan(config, cwd, *, scanner_names=None, include_audit=False, fail_on=None, allow_missing=False, global_env=None) -> SecurityScanReport`.
  - Graceful missing-binary detection (`FileNotFoundError` / exit code `127`) with remediation guidance; treated as failure unless `allow_missing=True`.
  - `render_sarif(report) -> dict[str, Any]` generating a valid SARIF 2.1.0 document (`$schema`, `version: "2.1.0"`, `runs[0].tool.driver`, `runs[0].results`) for both `SecurityAuditReport` and `SecurityScanReport`.
- CLI updates in `src/spechatch/cli.py` and `src/spechatch/manpage.py`:
  - `spechatch security scan [--scanner NAME ...] [--include-audit] [--fail-on critical|high|medium|low] [--allow-missing] [--json | --sarif] [-o/--output PATH]`.
  - Add `--sarif` and `-o/--output PATH` to `spechatch security audit` as well.
- Native 18th MCP tool `spechatch_security_scan` in `src/spechatch/mcp_server.py`.
- Documentation updates in `README.md`, `docs/ai-agents-and-mcp.md`, and regenerated `docs/cli-reference.md`.
- Unit tests in `tests/test_security_scan.py`, plus SARIF test coverage in `tests/test_security_audit.py` and MCP coverage in `tests/test_mcp_server.py`.

### Out of Scope
- Bundling or auto-installing third-party security binaries (`pip-audit`, `gitleaks`, `semgrep`, `trivy`) inside `spechatch`.
- Uploading SARIF files directly to the GitHub Code Scanning API (CI workflows upload the generated `.sarif` file using `github/codeql-action/upload-sarif`).
- Persisting external security scan runs in the Incubator database (reserved for a future Incubator ledger extension).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a `spechatch.project.yml` with `security.scanners` configured for `ruff-json`, `pip-audit-json`, `npm-audit-json`, `bandit-json`, `sarif`, or `exit-code`, **WHEN** `spechatch security scan` runs, **THEN** each scanner executes and its output is normalized into `SecurityFinding` items with accurate severity, file/line, and summary counts, exiting `1` when findings meet or exceed `fail_on` and `0` otherwise.
- [x] **AC-2:** **GIVEN** `spechatch security scan --include-audit --sarif -o security.sarif` (or `spechatch security audit --sarif`), **WHEN** executed, **THEN** Layer 1 and Layer 2 findings are merged and a valid SARIF 2.1.0 JSON payload (`version == "2.1.0"`, `runs[0].tool.driver.name == "spechatch"`, `runs[0].results`) is written to the output path or stdout.
- [x] **AC-3:** **GIVEN** a configured scanner whose executable is missing or an unknown `--scanner` name, **WHEN** `spechatch security scan` runs, **THEN** unknown scanner names fail cleanly with an error, and missing executables report `status: "missing"` (failing by default and succeeding when `--allow-missing` is passed).
- [x] **AC-4:** **GIVEN** the native MCP server, **WHEN** `spechatch_security_scan` is invoked, **THEN** it returns the structured JSON scan report (honoring `scanners`, `include_audit`, `fail_on`, and `allow_missing`), and `make check` + `spechatch verify` pass with 0 issues.
