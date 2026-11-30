---
id: '000024'
kind: spec
title: Add spechatch_test_run Tool to Native MCP Server
status: done
version: 0.23.0
authors:
- ctasca
created: '2026-11-30 13:29'
updated: '2026-11-30 13:32'
files:
  - src/spechatch/mcp_server.py
  - README.md
tests:
  required: true
  files:
    - tests/test_mcp_server.py
    - tests/test_mcp_auto_sync.py
---

# 000024 — Add `spechatch_test_run` Tool to Native MCP Server

## 1. Intent & Problem

Currently, AI agents using the `spechatch` MCP server can scaffold specs (`spechatch_new_spec`), verify drift (`spechatch_verify`), and sync roadmaps (`spechatch_roadmap_sync`), but updating live spec `health` (`healthy` / `regressed`) in the Incubator still requires shelling out to `spechatch test run --remote`.

Adding a dedicated `spechatch_test_run` MCP tool completes the end-to-end MCP workflow: agents can execute the project's configured language-agnostic `tests.runners`, receive structured per-spec pass/fail attribution, and automatically ingest live health results to the Incubator when `remote=True` or `SPECHATCH_INCUBATOR_AUTO_SYNC=true`.

## 2. Scope & Non-Goals

### In Scope
- Add `test_run(runner=None, commit=None, branch=None, remote=None)` on `SpechatchMCPToolset` in `src/spechatch/mcp_server.py` and register `@mcp.tool() def spechatch_test_run(...)`.
- Reuse `run_configured_runners()`, `attribute_cases_to_specs()`, and `detect_git_commit_and_branch()` from `src/spechatch/junit.py` (identical behavior to `spechatch test run`).
- Honor `SPECHATCH_INCUBATOR_AUTO_SYNC` via `_resolve_remote(remote)`:
  - `remote=True` → strict remote ingestion (returns `{"error": ...}` if Incubator is unreachable).
  - `remote=False` → local execution & attribution only.
  - `remote=None` + `SPECHATCH_INCUBATOR_AUTO_SYNC=true` → ingests to Incubator when reachable, or returns local attribution with a non-fatal `"warning"` and `"auto_synced": false` if unreachable.
- Return structured JSON containing: `passed`, `cases_executed`, `specs_attributed`, `regressed_spec_ids`, `healthy_spec_ids`, `attributions`, `runner_errors`, and optional `ingested` / `auto_synced` / `warning`.
- Update `README.md` MCP tool notes and add tests in `tests/test_mcp_server.py` / `tests/test_mcp_auto_sync.py`.

### Out of Scope
- Running arbitrary shell commands outside configured `tests.runners` in `spechatch.project.yml`.
- Auto-triggering tests inside `spechatch_roadmap_sync`.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `spechatch_test_run` is invoked with `remote=False` (or `SPECHATCH_INCUBATOR_AUTO_SYNC=false` and `remote=None`), THE SYSTEM SHALL execute configured `tests.runners`, attribute JUnit results to linked specs, and return structured pass/fail counts without calling the Incubator.
- [x] **AC-2:** WHEN `spechatch_test_run` is invoked with `remote=True` (or `remote=None` with `SPECHATCH_INCUBATOR_AUTO_SYNC=true`) against a reachable Incubator, THE SYSTEM SHALL auto-detect Git commit/branch (unless explicitly passed) and ingest spec health (`healthy` / `regressed`) via `POST /tests/ingest`.
- [x] **AC-3:** WHEN `spechatch_test_run` is invoked with `remote=None` and `SPECHATCH_INCUBATOR_AUTO_SYNC=true` while the Incubator is unreachable, THE SYSTEM SHALL return the local test attribution along with `auto_synced=False` and a non-fatal `"warning"` (whereas explicit `remote=True` SHALL return `{"error": ...}`).
- [x] **AC-4:** WHEN `runner` filter names an unknown runner or no runners are configured, THE SYSTEM SHALL return `{"error": ...}` cleanly without raising an unhandled exception.

## 4. Edge Cases, Empty States & Error Handling

- **Zero attributed specs:** Still returns `passed` (reflecting `not any_failed and not runner_errors`), `cases_executed`, and skips empty `/tests/ingest` call.
- **Failed tests:** Returns `passed: False`, populates `regressed_spec_ids`, and (when remote/auto-sync is active) still ingests the regression to the Incubator so `health` flips to `regressed`!

## 5. Clarifications / Open Questions

- None.
