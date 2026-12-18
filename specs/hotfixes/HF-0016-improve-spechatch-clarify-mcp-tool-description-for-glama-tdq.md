---
id: HF-0016
kind: hotfix
title: Improve spechatch_clarify MCP tool description for Glama TDQS
status: done
version: 0.96.2
created: 2026-12-18 11:35
updated: 2026-12-18 11:46
tests:
  required: true
  links:
    - tests/test_mcp_server.py
---

# HF-0016 — Improve `spechatch_clarify` MCP Tool Description for Glama TDQS

## 1. Incident Summary & Impact

Glama's Tool Description Quality Score (TDQS) rated 10 of SpecHatch's 11 MCP tools **A**, while `spechatch_clarify` was rated **B (3.4/5)** because its compressed 133-character docstring omitted:
- **Usage guidelines & sibling differentiation:** when to use `spechatch_clarify` vs. `spechatch_verify` (drift/templates) or `spechatch_spec_lifecycle` (`step`/`claim`/`revise`/`promote`), and the two-step workflow (call read-only audit first before passing `answers`).
- **Mode & parameter interactions:** how `answers` (1-based string indices from a prior audit), `mark_clarified` (only promotes `status` to `clarified` when zero blockers remain), and `remote` (only syncs on promotion) interact.
- **Concrete side effects:** default read-only behavior, in-place spec edits when resolving, pre-write validation on invalid marker keys, and `specs/ROADMAP.md` / Incubator sync on promotion.

## 2. Root Cause & Immediate Fix

- **Root cause:** Spec `000094` compressed `spechatch_clarify`'s docstring to 133 characters and locked a hard `240`-character per-tool ceiling (`14,500` full / `6,500` core schema chars) in `tests/test_mcp_server.py`, leaving insufficient prose to document `spechatch_clarify`'s two-mode workflow and sibling routing.
- **Immediate fix:**
  - Expand `spechatch_clarify`'s docstring in `src/spechatch/mcp_server.py` (~544 chars) to explicitly document its audit-first workflow, parameter formats/interactions (`spec_id`, `answers`, `mark_clarified`, `remote`), concrete side effects / pre-write validation, and routing boundaries vs. `spechatch_verify` and `spechatch_spec_lifecycle`, without altering any tool name, parameter signature, runtime behavior, or `ToolAnnotations`.
  - Enrich all remaining 10 MCP tool docstrings (including `spechatch_doctor` and `spechatch_test_run`) with explicit **Parameter** interaction/format/default clauses and **Behavior** disclosures covering read-only vs. mutating side effects, secrets handling (no raw secret echoing / masked previews), Incubator auth requirements, and how failures surface.
  - Update the schema-guard assertions in `tests/test_mcp_server.py` to allow up to `600` chars per tool description and adjust the token-budget guard ceilings from `14,500` / `6,500` to `18,500` / `8,500` chars (preserving >32% overall reduction vs. the pre-`000094` baseline of `27,228` chars).

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** the FastMCP server created by `create_mcp_server()`, **WHEN** `spechatch_clarify`, `spechatch_doctor`, and `spechatch_test_run` metadata are inspected, **THEN** tool names, parameter names/types/defaults, and `ToolAnnotations` remain unchanged, `spechatch_clarify` documents its audit-first workflow, parameter interactions, side effects, and sibling differentiation (`spechatch_verify`, `spechatch_spec_lifecycle`), and all 11 tools explicitly disclose parameter relationships/defaults, side effects, secrets/auth handling, and failure surfacing.
- [x] **AC-2:** **GIVEN** all 11 registered MCP tools in `full` and 5 tools in `core`, **WHEN** `test_mcp_all_11_tools_have_rich_descriptions_and_parameter_schemas` and `test_mcp_schema_token_budget_stays_compact` execute, **THEN** every tool description is within `[120, 600]` characters, 100% of parameters have `>= 20`-character descriptions, and total serialized schema sizes remain `<= 18,500` (`full`) and `<= 8,500` (`core`) characters.
- [x] **AC-3:** **GIVEN** the updated `src/spechatch/mcp_server.py` and `tests/test_mcp_server.py`, **WHEN** `spechatch verify` and `make check` execute, **THEN** all checks and tests pass with `0` issues.
