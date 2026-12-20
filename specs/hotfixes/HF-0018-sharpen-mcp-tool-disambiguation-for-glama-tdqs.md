---
id: HF-0018
kind: hotfix
title: Sharpen MCP Tool Disambiguation for Glama TDQS
status: done
version: 0.102.1
created: 2026-12-20 13:18
updated: 2026-12-20 13:21
tests:
  required: true
  paths:
    - tests/test_mcp_server.py
    - tests/test_search.py
---

# HF-0018 — Sharpen MCP Tool Disambiguation for Glama TDQS

## 1. Incident & Root Cause

Glama's Tool Description Quality Score (TDQS) scored SpecHatch **A (3.9/5.0)** overall (`Naming Consistency 4/5`, `Tool Count 4/5`, `Completeness 4/5`), but scored **Disambiguation 3/5** with three specific boundary overlaps noted in the tool descriptions in `src/spechatch/mcp_server.py`:

1. **`spechatch_context` vs `spechatch_clarify` vs `spechatch_verify`:** Descriptions blur read-only orientation/search (`context`), interactive draft-ambiguity editing (`clarify`), and pre-commit/CI pass-fail validation (`verify`).
2. **`spechatch_spec_lifecycle` vs `spechatch_roadmap_sync`:** `spechatch_spec_lifecycle` explicitly highlights mutating `ROADMAP.md`, creating perceived overlap with `spechatch_roadmap_sync` (which handles repository-wide roadmap regeneration and bulk Incubator sync/prune).
3. **`spechatch_doctor` vs `spechatch_security`:** `spechatch_doctor` mentions probing `secrets` alongside `Incubator`, creating perceived overlap with `spechatch_security` (`category=secrets` vulnerability scanning).

## 2. Fix Scope

- Tighten the docstrings (and clarify orthogonal primary responsibilities + non-overlap boundaries) of `spechatch_context`, `spechatch_clarify`, `spechatch_verify`, `spechatch_roadmap_sync`, `spechatch_spec_lifecycle`, `spechatch_doctor`, and `spechatch_security` in `src/spechatch/mcp_server.py`:
  - **`spechatch_context`:** Strictly read-only session orientation, spec listing, and BM25 keyword search (never checks drift, templates, or ambiguities).
  - **`spechatch_clarify`:** Drafting-phase ambiguity editor for one spec (locates/resolves `[NEEDS CLARIFICATION]`/`TBD` blockers and marks `clarified`).
  - **`spechatch_verify`:** Read-only pre-commit/CI pass-fail gate for repo-wide drift, scope-creep, and template conformance (never edits specs or resolves ambiguities).
  - **`spechatch_spec_lifecycle`:** Single-spec state transitions (`step`, `claim`, `release`, `revise`, `promote`) for one `spec_id`.
  - **`spechatch_roadmap_sync`:** Repository-wide `ROADMAP.md` regeneration and bulk Incubator sync/prune (`dry_run`, `prune`, `locale`).
  - **`spechatch_doctor`:** Operational setup, environment configuration, and Incubator/DB connectivity diagnostics (never scans code for vulnerabilities or leaked credentials).
  - **`spechatch_security`:** Threat and vulnerability scanning across repo files (leaked credentials, AI-rule prompt injection, CI workflow risks, external SARIF/CVE scanners; never checks setup or Incubator connectivity).
- Keep all tool names, parameter schemas, and tool counts (`11` full / `5` core) unchanged, and preserve Glama TDQS description length (`120–600` chars per tool, `>= 20` chars per parameter) and schema character budgets (`<= 18,500` full, `<= 8,500` core).

### Out of Scope
- Renaming, splitting, or removing any MCP tool or changing any runtime behavior.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the updated MCP tool docstrings in `src/spechatch/mcp_server.py`, **WHEN** inspected via `list_tools()`, **THEN** `spechatch_doctor` frames operational setup/connectivity without claiming secret-leak scanning, `spechatch_security` frames vulnerability/leak scanning without operational setup checks, `spechatch_spec_lifecycle` frames single-spec transitions distinct from `spechatch_roadmap_sync` repo-wide sync, and `spechatch_context`/`spechatch_clarify`/`spechatch_verify` state orthogonal read/edit/gate boundaries.
- [x] **AC-2:** **GIVEN** the `full` (11 tools) and `core` (5 tools) MCP server profiles, **WHEN** `tests/test_mcp_server.py` and `tests/test_search.py` run, **THEN** every tool description stays within `120–600` chars, every parameter description stays `>= 20` chars, and schema budgets remain `<= 18,500` (`full`) and `<= 8,500` (`core`).
- [x] **AC-3:** **GIVEN** the full quality gate, **WHEN** `make check` and `spechatch verify --staged` run, **THEN** all tests, lint, type checks, and strict spec verification pass with zero issues.
