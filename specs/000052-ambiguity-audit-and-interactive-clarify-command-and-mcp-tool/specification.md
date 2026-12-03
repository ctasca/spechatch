---
id: '000052'
kind: spec
title: Ambiguity Audit and Interactive Clarify Command and MCP Tool (spechatch clarify)
status: done
version: 0.51.0
authors:
- ctasca
created: '2026-12-03 14:02'
updated: '2026-12-03 14:13'
files:
  - src/spechatch/clarify.py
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
    - tests/test_clarify.py
    - tests/test_mcp_server.py
---

# 000052 — Ambiguity Audit and Interactive Clarify Command and MCP Tool (`spechatch clarify`)

## 1. Intent & Problem

The **CLARIFY** phase of Spec-Driven Development (`specdriven.ai`) eliminates the "Ambiguity Tax" before planning and coding begin. While `spechatch test` and `spechatch verify` already reject unresolved `[NEEDS CLARIFICATION]` markers on `clarified` specs, developers and AI agents lack a dedicated `spechatch clarify <spec_id>` workflow to audit ambiguities, interactively (or programmatically) resolve markers with a persistent Q&A log, and cleanly promote a spec to `status: clarified`.

## 2. Scope & Non-Goals

### In Scope
- New module `src/spechatch/clarify.py`:
  - `audit_spec_clarity(config, cwd, spec_id) -> ClarifyReport`:
    - Scans `specification.md` (and sibling `plan.md` when present) for numbered `[NEEDS CLARIFICATION...]` markers (blocking), standalone `TBD`/`TODO` tokens (warning), `AC-*` presence (blocking for test-required kinds), `GIVEN / WHEN / THEN` structure (warning), vague/untestable terms inside `AC-*` lines (warning), and missing `Out of Scope` / `Non-Goals` section (warning).
  - `apply_clarifications(config, cwd, spec_id, *, answers=None, mark_clarified=False) -> ClarifyReport`:
    - Resolves numbered `[NEEDS CLARIFICATION...]` markers in-place, records dated Q&A entries under `## Clarifications` in the primary spec file, re-audits, and when `mark_clarified=True` (and `ready_for_clarified` is true) transitions frontmatter `status:` → `clarified` and updates `updated:`.
- CLI command `spechatch clarify <spec_id>` in `src/spechatch/cli.py` (added to `LOCAL_COMMANDS` and `_SPEC_ID_COMMANDS` in `completion.py`):
  - Flags: `--interactive`, `--answer N=TEXT` (repeatable), `--mark-clarified`, `--remote` / `--local`, `--json`.
  - Syncs `specs/ROADMAP.md` (and upserts to the Incubator when `--remote` or `SPECHATCH_INCUBATOR_AUTO_SYNC=true`) upon transitioning to `clarified`.
- Manpage & help registry (`COMMAND_DOCS["clarify"]` in `src/spechatch/manpage.py`), `README.md`, `docs/ai-agents-and-mcp.md`, and regenerated `docs/cli-reference.md` via `spechatch man --markdown -o docs/cli-reference.md`.
- Native 16th MCP tool `spechatch_clarify` in `src/spechatch/mcp_server.py`.
- Unit tests in `tests/test_clarify.py` and updated tool count in `tests/test_mcp_server.py`.

### Out of Scope
- Calling external LLM APIs from inside the `spechatch` CLI (the audit stays 100% deterministic and offline; AI agents orchestrate Q&A via `spechatch_clarify`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a spec containing `[NEEDS CLARIFICATION: ...]`, vague `AC-*` terms, or missing `GIVEN / WHEN / THEN` clauses, **WHEN** `spechatch clarify <spec_id>` (or `--json`) runs, **THEN** it lists every numbered marker and finding with file/line info, sets `ready_for_clarified: false`, and exits `1`.
- [x] **AC-2:** **GIVEN** a spec with numbered `[NEEDS CLARIFICATION: ...]` markers, **WHEN** `spechatch clarify <spec_id> --answer 1="..." --mark-clarified` runs, **THEN** marker `#1` is replaced, a dated Q&A entry is recorded under `## Clarifications`, frontmatter `status` transitions to `clarified`, `specs/ROADMAP.md` is synced, and exit code is `0`.
- [x] **AC-3:** **GIVEN** a spec that still has unresolved `[NEEDS CLARIFICATION]` markers, **WHEN** `spechatch clarify <spec_id> --mark-clarified` runs without resolving them, **THEN** it refuses to transition `status` to `clarified` and exits `1`.
- [x] **AC-4:** **GIVEN** the native MCP server, **WHEN** `spechatch_clarify` is invoked, **THEN** it returns structured JSON audit results (and applies `answers` / `mark_clarified` + roadmap sync when provided), and `make check` + `spechatch verify` pass with 0 issues.
