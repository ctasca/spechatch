---
id: 000094
kind: spec
title: Compact MCP Tool Descriptions and Schema Token Budget Guard
status: done
version: 0.86.0
created: 2026-12-15 17:01
updated: 2026-12-15 17:12
tests:
  required: true
  links:
    - tests/test_mcp_server.py
    - tests/test_inspect.py
    - tests/test_security_audit.py
    - tests/test_agent_catalog.py
---

# 000094 — Compact MCP Tool Descriptions and Schema Token Budget Guard

## 1. Intent & Problem

In IDEs that eagerly inject all registered MCP tool schemas into every prompt turn (e.g., Cursor, Windsurf, VS Code Copilot, Cline), SpecHatch's 19-tool `full` MCP profile currently serializes **27,228 characters (~6,807 estimated tokens)** per turn (`~2,202` tokens on `--profile core`), as measured by `spechatch doctor --tokens`.

Additionally, external directory reviews (Glama) specifically flagged the 19-tool surface as heavy due to overlapping read-only pairs (`verify` vs `inspect`, `security_audit` vs `security_scan`, `healthcheck` vs `doctor`) and broad discovery cost.

We want to consolidate the MCP surface from **19 tools to 11 cohesive tools** AND tighten all tool docstrings and `Field(description=...)` metadata so that:
1. **100% of functionality is preserved** — every existing `SpechatchMCPToolset` capability remains accessible through MCP without creating an overloaded 20-parameter "god tool".
2. **All 5 `core` tool names remain 100% unchanged** (`spechatch_context`, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_verify`, `spechatch_roadmap_sync`) so existing skills, rules, and `--profile core` users continue working seamlessly.
3. **Read-only vs. mutating MCP annotations stay strictly separated** (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) across all 11 tools, preserving safety classification for IDEs and MCP firewalls.
4. **Glama / HF-0009 schema quality invariants remain intact:** every tool description stays between `120` and `240` chars and every parameter description stays `>= 20` chars (100% parameter description coverage).
5. **Over 50% token reduction on `full` (`~6,807` → `<= ~3,400` tokens) and ~35%+ on `core` (`~2,202` → `<= ~1,500` tokens)** is achieved, dynamically reflected in `spechatch doctor --tokens`, and locked in with an automated regression test.

## 2. Scope & Non-Goals

### In Scope
- Consolidating the 19 MCP tools in `src/spechatch/mcp_server.py` into **11 tools** while keeping all underlying `SpechatchMCPToolset` Python methods intact:
  1. `spechatch_context` *(core, read-only)* — absorbs `list_specs` via `list_only: bool = False` (plus optional `kind` / `status` filters when listing).
  2. `spechatch_new_spec` *(core, mutating)* — unchanged tool name, tightened descriptions.
  3. `spechatch_clarify` *(core, mutating)* — unchanged tool name, tightened descriptions.
  4. `spechatch_verify` *(core, read-only)* — absorbs `inspect` via `mode: Literal["verify", "inspect", "all"] = "verify"` (plus optional `spec_id`, `kind`, `active_only`, `strict`, `locale` for template conformance inspection).
  5. `spechatch_roadmap_sync` *(core, mutating)* — unchanged tool name, tightened descriptions.
  6. `spechatch_spec_lifecycle` *(full, mutating)* — absorbs `step`, `claim`, `revise`, and `promote` via `action: Literal["step", "claim", "release", "revise", "promote"]` with concise action-tagged parameters.
  7. `spechatch_epic` *(full, read-only)* — absorbs `epic_status` and `epic_next` via `action: Literal["status", "next"] = "status"`.
  8. `spechatch_doctor` *(full, read-only)* — absorbs `healthcheck` via `remote_only: bool = False` (returning `healthcheck` payload when `remote_only=True`, full doctor report otherwise).
  9. `spechatch_security` *(full, read-only)* — absorbs `security_audit` and `security_scan` via `mode: Literal["audit", "scan", "all"] = "audit"`.
  10. `spechatch_test_run` *(full, exec/sync)* — unchanged tool name, tightened descriptions.
  11. `spechatch_version` *(full, read/mutating)* — unchanged tool name (`show` | `bump`), tightened descriptions.
- Tightening all 11 tool docstrings (`120–240` chars) and all parameter `Field(description=...)` strings (`>= 20` chars) to eliminate boilerplate and redundant return-key lists.
- Updating agent skill templates (`src/spechatch/agents.py`, `src/spechatch/locales/*.json`), synced workspace skill (`.agents/skills/spechatch-driven-development/SKILL.md`), docs (`README.md`, `docs/ai-agents-and-mcp.md`, `docs/project-config-reference.md`, `docs/step-by-step-guide.md`), and tests (`tests/test_mcp_server.py`, `tests/test_inspect.py`, `tests/test_security_audit.py`, `tests/test_agent_catalog.py`) to reflect the 11-tool surface.
- Adding an automated MCP schema token-budget regression test in `tests/test_mcp_server.py`.

### Out of Scope
- Changing any CLI subcommand names or behavior (all CLI commands like `spechatch inspect`, `spechatch security audit`, `spechatch healthcheck`, `spechatch epic next`, `spechatch step`, `spechatch promote` remain 100% unchanged).
- Removing underlying Python methods on `SpechatchMCPToolset` (existing Python callers continue to work).
- Adding a third MCP profile (`--profile compact`).
- Changing `spechatch doctor --tokens` measurement logic (it already measures live serialized MCP schemas dynamically).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** the SpecHatch MCP server initialized with the `full` profile, **WHEN** `list_tools()` is called, **THEN** it registers exactly **11 tools** (`spechatch_context`, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_verify`, `spechatch_roadmap_sync`, `spechatch_spec_lifecycle`, `spechatch_epic`, `spechatch_doctor`, `spechatch_security`, `spechatch_test_run`, `spechatch_version`), and `--profile core` continues to register the exact same **5 core tools** plus **3 MCP resources**.
- [x] **AC-2:** **GIVEN** each of the 11 registered MCP tools, **WHEN** its metadata and annotations are inspected, **THEN** every tool declares all 4 boolean `ToolAnnotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), every tool description is between `120` and `240` characters (inclusive), and 100% of parameters in `inputSchema.properties` have a non-empty `description` of at least `20` characters.
- [x] **AC-3:** **GIVEN** the consolidated MCP tools (`spechatch_context`, `spechatch_verify`, `spechatch_spec_lifecycle`, `spechatch_epic`, `spechatch_doctor`, `spechatch_security`), **WHEN** each absorbed action/mode is invoked (`list_only=True`, `mode="inspect"`/`"all"`, `action="step"|"claim"|"release"|"revise"|"promote"`, `action="status"|"next"`, `remote_only=True`, `mode="audit"|"scan"|"all"`), **THEN** each delegates to the corresponding `SpechatchMCPToolset` handler and returns the expected structured JSON payload, while invalid action/mode values or missing required action parameters raise a clear `ValueError` / `MCPServerError`.
- [x] **AC-4:** **GIVEN** the SpecHatch MCP server measured via `_measure_mcp_profile_chars` (used by `spechatch doctor --tokens`), **WHEN** the `full` and `core` profiles are inspected, **THEN** the `full` profile schema size is `<= 14,500` characters (`<= ~3,625` estimated tokens, down from `27,228` chars / `~6,807` tokens — at least a 46% reduction) and the `core` profile schema size is `<= 6,500` characters (`<= ~1,625` estimated tokens, down from `~8,808` chars / `~2,202` tokens).
- [x] **AC-5:** **GIVEN** the updated `src/spechatch/mcp_server.py`, agent templates, locales, docs, and tests, **WHEN** `spechatch doctor --tokens --skip-remote`, `spechatch verify`, and `make test` are executed, **THEN** `doctor --tokens` dynamically reports 11 `full` tools / 5 `core` tools with the reduced token counts, agent files are in sync (`0` findings), and all tests pass.

## 4. Edge Cases, Empty States & Error Handling

- **Action-specific required arguments in `spechatch_spec_lifecycle`:**
  - `action="revise"` requires non-empty `summary`; `action="promote"` uses `to_kind` (default `'spec'`); missing required fields or unsupported action/mode values raise a clear `ValueError`.
- **Combined `"all"` modes (`spechatch_verify(mode="all")` and `spechatch_security(mode="all")`):**
  - `spechatch_verify(mode="all")` runs both static `verify` and template `inspect` and returns `{"mode": "all", "passed": verify_res["passed"] and inspect_res["passed"], "verify": verify_res, "inspect": inspect_res}`.
  - `spechatch_security(mode="all")` delegates to `toolset.security_scan(..., include_audit=True)` so Layer 1 audit and Layer 2 scan results are combined cleanly without duplicating logic.
- **Glama / `HF-0009` bounds:** Every tool docstring stays within `[120, 240]` chars and every parameter description stays `>= 20` chars so directory quality checks never regress.
- **Synced agent files:** Updating `src/spechatch/agents.py` and `src/spechatch/locales/*.json` must be followed by `spechatch agents sync` so `.agents/skills/spechatch-driven-development/SKILL.md` stays in sync with zero compiler drift.

## 5. Clarifications / Open Questions

- None. The 11-tool consolidation + compact descriptions scope is confirmed.
