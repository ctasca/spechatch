---
id: '000053'
kind: spec
title: SDD and AI-Agent Security Audit Command and MCP Tool (spechatch security audit)
status: done
version: 0.52.0
authors:
- ctasca
created: '2026-12-03 14:58'
updated: '2026-12-03 15:08'
files:
  - src/spechatch/security_audit.py
  - src/spechatch/cli.py
  - src/spechatch/completion.py
  - src/spechatch/manpage.py
  - src/spechatch/mcp_server.py
  - README.md
  - docs/ai-agents-and-mcp.md
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_security_audit.py
    - tests/test_mcp_server.py
---

# 000053 — SDD and AI-Agent Security Audit Command and MCP Tool (`spechatch security audit`)

## 1. Intent & Problem

Spec-Driven Development repositories combine specifications, AI coding agent rules/skills (`.agents/`, `.cursor/rules/`, `CLAUDE.md`, `AGENTS.md`), CI workflows, and workspace configuration (`spechatch.project.yml`, `.env`). General-purpose code linters rarely inspect these surfaces, leaving teams exposed to:

1. Accidental secret/credential leaks inside specs, configs, or tracked files (`shk_` keys, cloud/LLM tokens, live DB URLs, webhook URLs, private keys).
2. AI-agent "Rules File Backdoor" attacks using hidden Unicode bidirectional overrides, zero-width characters, or Unicode Tag characters inside `.agents/`, `.cursor/rules/`, `CLAUDE.md`, `AGENTS.md`, or `specs/`.
3. Workspace & Incubator misconfigurations (unignored `.env`, tracked `.env`/`.pem`/`.key`, non-TLS remote Incubator URLs, plaintext secrets in `spechatch.project.yml`, world-readable `.env` permissions on POSIX).
4. Unsafe GitHub Actions workflow patterns (unpinned `@main`/`@master` actions, `permissions: write-all`).

`spechatch security audit` (and native MCP tool `spechatch_security_audit`) provides a fast, offline, zero-dependency Layer 1 security audit tailored to SDD and AI-agent workspaces.

## 2. Scope & Non-Goals

### In Scope
- New module `src/spechatch/security_audit.py`:
  - Pydantic models `SecurityFinding` (`code`, `category`, `severity`, `message`, `file`, `line`, `remediation`) and `SecurityAuditReport` (`project`, `passed`, `fail_on`, `scanned_files`, `summary_by_severity`, `findings`).
  - `run_security_audit(config, cwd, *, categories=None, fail_on="high", global_env=None) -> SecurityAuditReport` covering four deterministic categories:
    1. `secrets`: High-precision patterns for `shk_` spechatch keys, PEM private keys, AWS `AKIA` keys, GitHub `ghp_`/`github_pat_` tokens, OpenAI/Anthropic `sk-` keys, non-localhost DB URLs with embedded passwords (ignoring placeholder values like `user:pass`, `changeme`, `${...}`), and live Slack/Discord/Teams webhook URLs. Skips binary files, `.git/`, `.venv/`, `node_modules/`, `dist/`, `uv.lock`, and test fixtures under `tests/`.
    2. `ai-rules`: Hidden Unicode detection (bidi overrides `U+202A`–`U+202E`/`U+2066`–`U+2069`, zero-width chars `U+200B`–`U+200F`, Unicode Tag block `U+E0000`–`U+E007F`) across `.agents/`, `.cursor/`, `.claude/`, `.github/copilot-instructions.md`, `CLAUDE.md`, `AGENTS.md`, and `specs/`; plus `curl|sh` / `wget|bash` patterns inside agent rules/skills.
    3. `workspace`: Unignored `.env`, git-tracked sensitive files (`.env`, `.spechatch/`, `*.pem`, `*.key`), non-HTTPS remote Incubator URLs, plaintext secrets in `spechatch.project.yml`, and overly permissive POSIX file modes (`mode & 0o077 != 0`) on `.env` / global `.env`.
    4. `ci`: Unpinned GitHub Actions (`uses: owner/repo@main|master|HEAD`) and `permissions: write-all` in `.github/workflows/*.{yml,yaml}`.
  - Inline suppression via `# spechatch-security-ignore` or `<!-- spechatch-security-ignore -->` on the same line.
  - Severity gating via `fail_on` (`critical`, `high`, `medium`, `low`; default `high`).
- CLI command `spechatch security audit [--category all|secrets|ai-rules|workspace|ci] [--fail-on critical|high|medium|low] [--json]` wired in `src/spechatch/cli.py` (added to `LOCAL_COMMANDS`), `src/spechatch/completion.py`, and `src/spechatch/manpage.py`.
- Native 17th MCP tool `spechatch_security_audit` in `src/spechatch/mcp_server.py`.
- Documentation updates in `README.md`, `docs/ai-agents-and-mcp.md`, and regenerated `docs/cli-reference.md`.
- Unit tests in `tests/test_security_audit.py` and updated `tests/test_mcp_server.py`.

### Out of Scope
- General-purpose multi-language SAST taint analysis (SQLi, XSS, SSRF) or live online CVE database lookups.
- Orchestrating external third-party scanners (`pip-audit`, `bandit`, `gitleaks`, `osv-scanner`) or SARIF export (reserved for a future Layer 2 spec).
- Auto-remediating or rewriting files on disk (`spechatch security audit` is strictly read-only).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a workspace containing a leaked secret (e.g. `shk_` key, AWS `AKIA` key, PEM private key, or live Slack webhook URL) in a spec or config file, **WHEN** `spechatch security audit` (or `--json`) runs, **THEN** it reports a `secrets` finding with file, line, severity, and remediation, sets `passed: false`, and exits `1`.
- [x] **AC-2:** **GIVEN** an AI-agent rule or spec file containing hidden Unicode bidi/zero-width/tag characters or a `curl ... | sh` snippet, **WHEN** `spechatch security audit --category ai-rules` runs, **THEN** it flags the `ai-rules` finding with exact file and line coordinates (and respects `# spechatch-security-ignore` / `<!-- spechatch-security-ignore -->` inline suppressions).
- [x] **AC-3:** **GIVEN** a workspace with an unignored `.env`, non-HTTPS remote Incubator URL, plaintext secret in `spechatch.project.yml`, or an unpinned `@main` GitHub Action / `permissions: write-all` in `.github/workflows/`, **WHEN** `spechatch security audit` runs, **THEN** it reports the corresponding `workspace` and `ci` findings and evaluates exit status strictly against `--fail-on`.
- [x] **AC-4:** **GIVEN** a clean workspace (including the `spechatch` repository itself) and the native MCP server, **WHEN** `spechatch security audit` and `spechatch_security_audit` are invoked, **THEN** both return `passed: true` with 0 findings at or above `high`, and `make check` + `spechatch verify` pass with 0 issues.
