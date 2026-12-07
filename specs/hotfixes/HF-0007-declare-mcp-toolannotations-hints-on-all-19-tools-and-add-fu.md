---
id: HF-0007
kind: hotfix
title: Declare MCP ToolAnnotations hints on all 19 tools and add full 19-tool test coverage
status: done
version: 0.61.2
authors:
- ctasca
created: '2026-12-07 09:05'
updated: '2026-12-07 09:13'
files:
  - src/spechatch/mcp_server.py
tests:
  required: true
  files:
    - tests/test_mcp_server.py
---

# HF-0007 — Declare MCP `ToolAnnotations` Hints on All 19 Tools & Add Full 19-Tool Test Coverage

## 1. Incident & Root Cause

External MCP security/directory verification (M8ven Trust Index / OpenAI MCP directory requirements) flagged two quality gaps on `spechatch`'s 19-tool MCP server (`src/spechatch/mcp_server.py`):

1. **Missing `ToolAnnotations` hints:** All 19 `@mcp.tool()` registrations omitted `annotations=ToolAnnotations(...)`, leaving `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint` unset. Modern MCP hosts and OpenAI's directory require all four boolean hints to be explicitly declared so hosts can accurately warn users before mutating or destructive tool calls.
2. **Incomplete per-tool test references:** `tests/test_mcp_server.py` only referenced a subset of the 19 MCP tool names directly.

## 2. Fix

- Add a helper `_tool_annotations(*, read_only, destructive, idempotent, open_world)` in `src/spechatch/mcp_server.py` returning a `ToolAnnotations` instance (compatible with both `mcp` 1.x and `mcp` 2.x) with explicit boolean values for all four hints (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`), accurately matching each of the 19 tools' behavior.
- Add comprehensive tests in `tests/test_mcp_server.py` that:
  1. Inspect every registered tool on `create_mcp_server()` and assert all 19 tools exist and declare explicit boolean `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint` annotations.
  2. Reference and exercise all 19 MCP tools by exact tool name (`spechatch_context`, `spechatch_list_specs`, `spechatch_new_spec`, `spechatch_step`, `spechatch_verify`, `spechatch_roadmap_sync`, `spechatch_claim`, `spechatch_revise`, `spechatch_epic_status`, `spechatch_epic_next`, `spechatch_healthcheck`, `spechatch_test_run`, `spechatch_promote`, `spechatch_doctor`, `spechatch_version`, `spechatch_clarify`, `spechatch_security_audit`, `spechatch_security_scan`, `spechatch_inspect`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `create_mcp_server(cwd)` registers all 19 tools, **WHEN** the tool catalog is inspected via MCP `list_tools()`, **THEN** all 19 tools declare non-null boolean values for `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint`.
- [x] **AC-2:** **GIVEN** the 10 read-only query/audit tools (`spechatch_context`, `spechatch_list_specs`, `spechatch_verify`, `spechatch_epic_status`, `spechatch_epic_next`, `spechatch_healthcheck`, `spechatch_doctor`, `spechatch_security_audit`, `spechatch_security_scan`, `spechatch_inspect`), **WHEN** their annotations are inspected, **THEN** all 10 report `readOnlyHint=True` and `destructiveHint=False`; and `spechatch_roadmap_sync` (which supports `prune=True`) reports `readOnlyHint=False` and `destructiveHint=True`.
- [x] **AC-3:** **GIVEN** `tests/test_mcp_server.py`, **WHEN** `make test` runs, **THEN** every single one of the 19 MCP tools is explicitly referenced and verified by name, and `make check` + `spechatch verify` pass with 0 issues.
