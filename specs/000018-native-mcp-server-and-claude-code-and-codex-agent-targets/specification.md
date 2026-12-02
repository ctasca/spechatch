---
id: '000018'
kind: spec
title: Native MCP Server and Claude Code and Codex Agent Targets
status: done
version: 0.18.0
created: '2026-11-30 10:36'
updated: '2026-11-30 10:48'
files:
  - pyproject.toml
  - src/spechatch/agents.py
  - src/spechatch/mcp_server.py
  - src/spechatch/cli.py
  - README.md
tests:
  required: true
  files:
    - tests/test_agents_claude_codex.py
    - tests/test_mcp_server.py
    - tests/test_cli_help_and_man.py
    - tests/test_readme_docs.py
---

# 000018 — Native MCP Server and Claude Code / Codex Agent Targets

## 1. Intent & Problem

Currently, `spechatch` supports AI coding agents in two limited ways:
1. `spechatch agents sync` only targets Antigravity (`.agents/skills/`, `.agents/rules/`) and Cursor (`.cursor/rules/*.mdc`), leaving teams using **Claude Code** (`.claude/skills/`, `CLAUDE.md`) and **OpenAI Codex** (`AGENTS.md`) without managed SDD skills and consolidated rule synchronization.
2. AI agents must shell out to CLI subcommands and parse terminal stdout to inspect `constitution.md`, list/create specs, verify drift, or coordinate leases/revisions with the Incubator.

This specification delivers Phase 4a from `spechatch-incubator-blueprint.md`:
- Expanded `spechatch agents|skills|rules sync|list` targets for `claude` (`.claude/skills/<name>/SKILL.md` + consolidated `CLAUDE.md`) and `codex` (consolidated `AGENTS.md`).
- A native Model Context Protocol (MCP) server (`src/spechatch/mcp_server.py`, optional `[mcp]` extra, launched via `spechatch mcp`) exposing structured SDD tools and resources that work standalone locally and seamlessly connect to the optional Incubator server when configured.

## 2. Scope & Non-Goals

### In Scope
- **Expanded Agent Targets (`src/spechatch/agents.py`):**
  - Support `"claude"` in `config.agents.targets`:
    - `sync_skills` mirrors configured skills into `.claude/skills/<skill>/SKILL.md` using managed-file semantics (`MANAGED_MARKER`, `--dry-run`, `--diff`, `--force`).
    - `sync_rules` generates a consolidated managed `CLAUDE.md` at the repository root containing project SDD pointers (`constitution.md`, `ROADMAP.md`, canonical commands) and all projected rules (with YAML frontmatter stripped cleanly into Markdown sections).
  - Support `"codex"` in `config.agents.targets`:
    - `sync_rules` generates a consolidated managed `AGENTS.md` at the repository root with `MANAGED_MARKER`, SDD pointers, canonical commands, and all projected rules.
  - `list_skills` / `list_rules` report sync statuses (`synced | drifted | missing | unmanaged`) for `claude` and `codex` artifacts when those targets are enabled.
  - Non-destructive safety: never overwrite an unmanaged `CLAUDE.md`, `AGENTS.md`, or `.claude/skills/*/SKILL.md` without `--force`.
  - Backward compatibility: default `agents.targets` remains `["antigravity", "cursor"]` so existing projects opt in explicitly.
- **Native MCP Server (`src/spechatch/mcp_server.py` + `pyproject.toml` `[mcp]` extra):**
  - Add optional extra `mcp = ["mcp>=1.0.0"]` to `pyproject.toml` (lazy-imported only when starting the MCP transport, keeping base `spechatch` lightweight).
  - Implement a pure-Python `SpechatchMCPToolset` class encapsulating all MCP tool and resource handlers (fully testable without requiring the optional `mcp` SDK to be installed).
  - Expose **MCP Resources**:
    - `spechatch://constitution` — current `specs/constitution.md`
    - `spechatch://roadmap` — current `specs/ROADMAP.md` (or rendered on demand)
    - `spechatch://config` — validated `spechatch.project.yml` JSON
  - Expose **MCP Tools** (local-first, with optional remote Incubator support):
    - `spechatch_context(spec_id=None, remote=False)`
    - `spechatch_list_specs(kind=None, status=None)`
    - `spechatch_new_spec(kind, title, epic_id=None, depends_on=None, version=None, author=None, offline=False, remote=False, locale=None)`
    - `spechatch_step(spec_id, remote=False)`
    - `spechatch_verify(staged=False, run_linked=False, check_roadmap=True)`
    - `spechatch_roadmap_sync(dry_run=False, remote=False, locale=None)`
    - `spechatch_claim(spec_id, ttl_seconds=1800, force=False, release=False)`
    - `spechatch_revise(spec_id, summary, added=None, modified=None, removed=None, no_local_delta=False)`
    - `spechatch_epic_status(epic_id)` and `spechatch_epic_next(epic_id)`
  - Wire `create_mcp_server(cwd, config_path=None, global_env=None)` using `mcp.server.fastmcp.FastMCP` to register all tools and resources.
- **CLI Command (`src/spechatch/cli.py`):**
  - Add `spechatch mcp [--transport stdio|streamable-http] [--host 127.0.0.1] [--port 8788]` under `LOCAL_COMMANDS`.
  - If `[mcp]` dependencies are missing, exit with code `1` and print an actionable install hint (`uv sync --extra mcp` / `pip install spechatch[mcp]`).
- **Documentation & Tests:**
  - Document `claude`/`codex` targets and `spechatch mcp` (including sample MCP client config JSON) in `README.md`.
  - Add `tests/test_agents_claude_codex.py` and `tests/test_mcp_server.py`.

### Out of Scope
- `SPECHATCH_AUTHOR` default author setting (tracked separately as Phase 4b).
- React Web Board with JWT + MFA (tracked separately as Phase 4c).
- Exposing `spechatch_approve` as an unrestricted agent tool (human checkpoint approvals remain strictly human-gated via `human` API keys on the Incubator).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `agents.targets` includes `"claude"`, THE SYSTEM SHALL sync bundled skills to `.claude/skills/<skill>/SKILL.md` and render a consolidated managed `CLAUDE.md` at the repo root, skipping unmanaged files unless `--force` is passed.
- [x] **AC-2:** WHEN `agents.targets` includes `"codex"`, THE SYSTEM SHALL render a consolidated managed `AGENTS.md` at the repo root containing SDD guardrails, canonical commands, and all projected rules, skipping unmanaged files unless `--force` is passed.
- [x] **AC-3:** WHEN `spechatch agents list` / `skills list` / `rules list` runs with `"claude"` or `"codex"` enabled, THE SYSTEM SHALL report accurate sync statuses (`synced`, `drifted`, `missing`, `unmanaged`) for their generated files.
- [x] **AC-4:** WHEN `SpechatchMCPToolset` local tools (`spechatch_context`, `spechatch_list_specs`, `spechatch_new_spec`, `spechatch_step`, `spechatch_verify`, `spechatch_roadmap_sync`) and resources (`constitution`, `roadmap`, `config`) are invoked without an Incubator server, THE SYSTEM SHALL succeed locally and return structured JSON payloads.
- [x] **AC-5:** WHEN `SpechatchMCPToolset` remote tools (`spechatch_claim`, `spechatch_revise`, `spechatch_epic_status`, `spechatch_epic_next`, or `remote=True` on `spechatch_context` / `spechatch_new_spec` / `spechatch_step` / `spechatch_roadmap_sync`) are invoked against an Incubator server, THE SYSTEM SHALL delegate cleanly via `IncubatorClient` and return structured JSON responses (or structured error payloads on client failure).
- [x] **AC-6:** WHEN a user runs `spechatch mcp` without the optional `[mcp]` extra installed, THE SYSTEM SHALL exit with code `1` and print an actionable installation hint (`uv sync --extra mcp` or `pip install spechatch[mcp]`).
- [x] **AC-7:** WHEN `spechatch --help` or `spechatch man --raw mcp` runs, THE SYSTEM SHALL classify `mcp` under **Local SDD Commands** and render its man page cleanly, and `README.md` SHALL document `spechatch mcp` and the `claude`/`codex` targets.

## 4. Edge Cases, Empty States & Error Handling

- **Unmanaged `CLAUDE.md` or `AGENTS.md`:** If a repo already has a hand-authored `CLAUDE.md` or `AGENTS.md` without `<!-- managed-by: spechatch -->`, `sync_rules` reports `skipped_unmanaged` and leaves the file untouched unless `--force` is explicitly passed.
- **Dry-run / diff mode:** `--dry-run` and `--diff` preview `CLAUDE.md`, `AGENTS.md`, and `.claude/skills/*/SKILL.md` without writing any files.
- **Missing `constitution.md` or `ROADMAP.md` in MCP resources:** Return a clear descriptive fallback message (or dynamically rendered roadmap) rather than raising an unhandled `FileNotFoundError`.
- **Unreachable Incubator in MCP remote tool:** Catch `IncubatorClientError` and return a structured error dict (`{"error": ...}`) or raise `MCPToolError` cleanly without crashing the MCP server loop.

## 5. Clarifications / Open Questions

- Resolved with user:
  - Phase 4 split into 4a (Native MCP Server + Claude Code & Codex targets), 4b (`SPECHATCH_AUTHOR`), and 4c (Web Board).
  - Note: Adding the optional `mcp` dependency to `pyproject.toml` (`uv add --optional mcp mcp`) will be confirmed with the user before running `uv add` per repo rules (`always-uv-add.md`).
