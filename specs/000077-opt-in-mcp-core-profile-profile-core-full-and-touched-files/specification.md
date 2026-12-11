---
id: '000077'
kind: spec
title: Opt-in MCP core profile (--profile core|full) and touched_files prioritization
  in spechatch_context
status: done
version: 0.72.0
created: 2026-12-11 13:53
updated: '2026-12-11 14:03'
completed: '2026-12-11 14:03'
files:
  - src/spechatch/settings.py
  - src/spechatch/mcp_server.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - .env.example
  - README.md
  - docs/cli-reference.md
  - tests/test_mcp_server.py
tests:
  required: true
  targets:
    - tests/test_mcp_server.py
    - tests/test_settings.py
    - tests/test_readme_docs.py
---

# 000077 — Opt-in MCP core profile (--profile core|full) and touched_files prioritization in spechatch_context

## 1. Intent & Problem

Two practical friction points arise when teams adopt SpecHatch's MCP server across smaller/faster models and larger repositories:

1. **MCP Tool-Budget Footprint:** Exposing all 19 MCP tools at once can crowd tool-selection accuracy and prompt context on smaller or latency-sensitive models. New adopters and lighter IDE profiles benefit from an opt-in minimal **core profile** exposing only the 5 essential day-one SDD lifecycle tools (`spechatch_context`, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_verify`, `spechatch_roadmap_sync`) while keeping the full 19-tool surface as the default so existing MCP clients, CI integrations, and MCP directories (Glama, M8ven) experience zero breaking changes.
2. **File-Scoped Decision Prioritization Without a Spec ID:** Today, `spechatch_context` only prioritizes `active_decisions` by file scope (`matches_spec_scope: true`) when `spec_id` is passed and that spec declares `files:` or `contracts:` in frontmatter. When an agent is exploring or editing specific files before allocating a spec—or working outside a spec's declared file list—it cannot pass the paths it is about to touch to surface the most relevant architectural decisions first.

## 2. Scope & Non-Goals

### In Scope
- Add `mcp_profile: Literal["full", "core"] = "full"` to `SpechatchSettings` (`SPECHATCH_MCP_PROFILE`) and `_OptionalSettingsFields` in `src/spechatch/settings.py`.
- Add `--profile {full,core}` to `spechatch mcp` in `src/spechatch/cli.py` (defaulting to `None` so it falls back to `SPECHATCH_MCP_PROFILE`, which defaults to `"full"`).
- Support `profile: Literal["full", "core"] | None = None` in `create_mcp_server(...)` and `run_mcp_server(...)` in `src/spechatch/mcp_server.py`:
  - `"full"` (default): registers all 19 MCP tools and all 3 MCP resources (`spechatch://constitution`, `spechatch://roadmap`, `spechatch://config`).
  - `"core"`: registers strictly the 5 core MCP tools (`spechatch_context`, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_verify`, `spechatch_roadmap_sync`) and all 3 MCP resources.
- Add optional `touched_files: list[str] | None = None` parameter to `SpechatchMCPToolset.context(...)` and the `spechatch_context` MCP tool (with explicit `Annotated[..., Field(description=...)]` metadata) that merges with any `spec_id` `files:`/`contracts:` to compute `matches_spec_scope` and sort scope-matching active decisions first.
- Keep `.env.example`, `README.md`, `src/spechatch/manpage.py`, and `docs/cli-reference.md` in sync with `SPECHATCH_MCP_PROFILE` and `--profile`.
- Add unit and MCP schema tests covering profile selection, env precedence, invalid profile errors, and `touched_files` decision prioritization.

### Out of Scope
- Adding any new MCP tools (total tool count remains strictly 19 in `full` and 5 in `core`).
- Changing the default MCP profile away from `full` (bare `spechatch mcp` MUST continue exposing all 19 tools for backward compatibility with existing MCP client configs and public registries).
- Custom per-tool allowlists/denylists beyond the two named profiles (`full` and `core`).
- Truncating or omitting non-matching `active_decisions` from `spechatch_context` (decisions remain ordered with matches first, not dropped).
- Changing `spechatch agents sync` or staged secret/Unicode scanning (already covered by `spechatch security audit` and `spechatch verify --staged`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a valid spechatch repository with `SPECHATCH_MCP_PROFILE` unset, **WHEN** the MCP server is created via `create_mcp_server(cwd)` or started via `spechatch mcp` without `--profile`, **THEN** all 19 MCP tools and all 3 MCP resources are registered.
- [x] **AC-2:** **GIVEN** a valid spechatch repository, **WHEN** the MCP server is created with `profile="core"` (via `spechatch mcp --profile core`, `create_mcp_server(cwd, profile="core")`, or `SPECHATCH_MCP_PROFILE=core`), **THEN** exactly the 5 core tools (`spechatch_context`, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_verify`, `spechatch_roadmap_sync`) and all 3 MCP resources are registered, and the other 14 tools are not registered.
- [x] **AC-3:** **GIVEN** `SPECHATCH_MCP_PROFILE=core` is set in the environment, **WHEN** `spechatch mcp --profile full` is invoked (or `create_mcp_server(cwd, profile="full")` is called), **THEN** the explicit `--profile` argument takes precedence over `SPECHATCH_MCP_PROFILE` and all 19 tools are registered.
- [x] **AC-4:** **GIVEN** a repository with multiple active architectural decisions spanning different file globs (e.g. `src/auth/**` and `src/billing/**`), **WHEN** `spechatch_context(touched_files=["src/billing/invoice.py"])` is called without `spec_id`, **THEN** active decisions matching `src/billing/invoice.py` are annotated with `matches_spec_scope: true` and sorted ahead of non-matching decisions (`matches_spec_scope: false`).
- [x] **AC-5:** **GIVEN** a repository with a spec declaring `files: ["src/auth/login.py"]` and active decisions for both `src/auth/**` and `src/billing/**`, **WHEN** `spechatch_context(spec_id="<id>", touched_files=["src/billing/invoice.py"])` is called, **THEN** both path sets are merged so decisions matching either the spec's declared files or `touched_files` are annotated with `matches_spec_scope: true` and sorted first.
- [x] **AC-6:** **GIVEN** `SPECHATCH_MCP_PROFILE` is added to `SpechatchSettings`, **WHEN** documentation and schema tests run (`tests/test_readme_docs.py`, `tests/test_mcp_server.py`, `tests/test_settings.py`), **THEN** `SPECHATCH_MCP_PROFILE` is documented in `.env.example` and `README.md`, `touched_files` carries a non-empty JSON Schema `description`, and all quality gates pass.

## 4. Edge Cases, Empty States & Error Handling

- **Empty or whitespace-only `touched_files`:** Passing `touched_files=[]` or `touched_files=["  ", ""]` without `spec_id` behaves identically to `touched_files=None` (`target_spec_files=None`, `matches_spec_scope` omitted from returned decisions).
- **Duplicate paths across `spec.files`, `spec.contracts`, and `touched_files`:** Paths are deduplicated while preserving order before passing to `collect_decisions(...)`.
- **Invalid `profile` value:**
  - CLI `--profile invalid` is rejected by `argparse` with exit code 2 and valid choices `full, core`.
  - Programmatic `create_mcp_server(cwd, profile="invalid")` raises `MCPServerError` with a clear message listing valid profiles (`full`, `core`).
  - Invalid `SPECHATCH_MCP_PROFILE` value raises a Pydantic `ValidationError` surfaced cleanly as `MCPServerError` (exit code 1 in `spechatch mcp`).
- **Missing MCP extra:** Behavior is unchanged—`create_mcp_server` raises `MCPServerError` instructing the user to install `spechatch[mcp]`.
- **No active decisions in repository:** `spechatch_context(touched_files=["src/app.py"])` returns `"active_decisions": []` without error.

## 5. Clarifications / Open Questions

- None. All design choices (default `full`, 5-tool `core` subset, CLI > env precedence, additive `touched_files` merging) are resolved and unambiguous.
