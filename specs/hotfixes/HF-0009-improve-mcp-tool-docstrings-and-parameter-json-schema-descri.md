---
id: HF-0009
kind: hotfix
title: Improve MCP tool docstrings and parameter JSON Schema descriptions (Glama TDQS)
status: done
version: 0.66.2
authors:
  - ctasca
created: '2026-12-10 11:40'
updated: '2026-12-10 11:47'
files:
  - src/spechatch/mcp_server.py
tests:
  required: true
  files:
    - tests/test_mcp_server.py
---

# HF-0009 — Improve MCP Tool Docstrings & Parameter JSON Schema Descriptions (Glama TDQS)

## 1. Incident Summary

Glama's Tool Description Quality Score (TDQS) rated the 19 `spechatch` MCP tools at **3.0/5 average (lowest 2.1/5)** because:

1. **Zero parameter descriptions:** None of the 19 `@mcp.tool` functions in `src/spechatch/mcp_server.py` annotate parameters with `Annotated[..., Field(description="...")]`, causing FastMCP to emit bare JSON Schema `properties` without `"description"` strings.
2. **Terse one-line tool docstrings:** Each tool's docstring is a single sentence (59–114 characters) without explaining when to use the tool, its side effects/prerequisites (local vs. Incubator), or what structured JSON fields it returns.

## 2. Scope & Constraints

- Upgrade all **19** `@mcp.tool` wrappers in `src/spechatch/mcp_server.py`:
  - Annotate **every** parameter across all 19 tools with `Annotated[<type>, Field(description="...")]` providing clear meaning, format examples (e.g. `000001`, `E-0001`, `BS-0001`, `{"1": "..."}`), and default/remote-fallback semantics.
  - Expand every tool docstring to clearly state: (a) what the tool does and when an agent should call it, (b) local vs. Incubator side effects or prerequisites, and (c) key fields returned in the JSON payload (including `active_decisions` on `spechatch_context`).
- **Zero breaking changes:** Preserve all 19 exact tool names, exact parameter names, exact parameter types/defaults, exact `ToolAnnotations`, and exact runtime behavior (100% compatible with existing MCP clients and external policy descriptors such as HOL Guard `mcp.spechatch.json`).
- Add an automated regression test in `tests/test_mcp_server.py` asserting that every registered MCP tool has a substantive docstring and that **100% of parameters** in every tool's generated MCP `inputSchema` carry a non-empty `"description"`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the FastMCP server created by `create_mcp_server()`, **WHEN** all 19 registered tools are inspected, **THEN** every tool name, parameter name, default, and `ToolAnnotations` remains identical to `v0.66.1` (zero breaking changes).
- [x] **AC-2:** **GIVEN** each tool's generated JSON Schema (`inputSchema.properties`), **WHEN** inspected across all 19 tools, **THEN** 100% of parameters define a non-empty `"description"` string.
- [x] **AC-3:** **GIVEN** each tool's description/docstring across all 19 tools, **WHEN** inspected, **THEN** every tool provides clear usage guidance, side-effect/prerequisite context, and return summary (>= 120 characters).
- [x] **AC-4:** **GIVEN** the updated `src/spechatch/mcp_server.py` and new schema-quality regression test in `tests/test_mcp_server.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and tests pass with 0 issues.

## 4. Out of Scope

- Adding, renaming, or removing MCP tools or changing tool runtime behavior.
- Modifying `ToolAnnotations` values or HOL Guard `mcp.spechatch.json`.
