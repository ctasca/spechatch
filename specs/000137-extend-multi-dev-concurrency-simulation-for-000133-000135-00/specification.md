---
id: '000137'
kind: spec
title: Extend Multi-Dev Concurrency Simulation for 000133, 000135, 000136 and Record
  DEC-0001
status: done
version: 0.125.1
created: 2026-12-24 10:37
updated: '2026-12-24 10:48'
tests:
  required: true
  files:
    - tests/test_concurrent_mcp_incubator_simulation.py
---

# 000137 — Extend Multi-Dev Concurrency Simulation for `000133`, `000135`, `000136` and Record `DEC-0001`

## 1. Intent & Problem

`tests/test_concurrent_mcp_incubator_simulation.py` (`000127`) already stress-tests 5 concurrent developers across SQLite, PostgreSQL 16, MySQL 8.4, and MariaDB 11.4 for spec allocation, soft-lease races, JUnit attribution, drift/scope-creep flags, Live Board SSE, and `LL-*` lessons sync (`000134`).

However, three newly shipped capabilities (`000133` `error_signature` JUnit matching, `000135` selective upstream invalidation + `spec.needs_revalidation` SSE, and `000136` bounded repair loop telemetry on `spechatch_verify` / `spechatch_context`) are not yet exercised inside the 5-developer multi-DB simulation, and there is no durable `DEC-*` architectural decision requiring future Incubator/MCP/Live Board features to be added to this concurrency simulation.

## 2. Scope & Non-Goals

### In Scope
- **Extend `tests/test_concurrent_mcp_incubator_simulation.py`:**
  - **`000133` (`error_signature` JUnit matching):** Add a failing-test JUnit run for one developer matching an active `LL-*` lesson's `error_signature` (before the final green test run) and assert `matched_lessons` returns the matching lesson in `spechatch_test_run`.
  - **`000135` (Selective Upstream Invalidation & `spec.needs_revalidation` SSE):** Have a developer link `depends_on: [shared_spec_id]` on their spec, trigger `spechatch_spec_lifecycle(action="revise", spec_id=shared_spec_id)` via MCP, and assert that `spec.needs_revalidation` arrives on the Live Board SSE watcher.
  - **`000136` (Bounded Repair Loop & `repair_loop` telemetry):** Assert that `spechatch_verify(spec_id=...)` records `.spechatch/runs/<spec_id>.json` and returns `repair_loop` (`verdict: "accepted"`, `needs_human: false`), and that `spechatch_context(spec_id=...)` surfaces the same `repair_loop` summary.
- **Record Architectural Decision `DEC-0001`:**
  - Run `spechatch decisions add` (synced to Incubator + Live Board **Decisions** tab via `decision.created` SSE) codifying that every new Incubator, MCP, or Live Spec Board feature MUST add concurrent multi-developer coverage to `tests/test_concurrent_mcp_incubator_simulation.py`, governed across `src/spechatch/incubator/**` and `src/spechatch/mcp_server.py`.

### Out of Scope
- Changing production behavior of `000133`, `000135`, or `000136`.
- Adding new MCP tools or CLI commands.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the 5-developer concurrent simulation in `tests/test_concurrent_mcp_incubator_simulation.py`, **WHEN** executed, **THEN** it verifies `000133` (`matched_lessons` on failing JUnit run), `000135` (`revise` emitting `spec.needs_revalidation` SSE on Live Board watcher), and `000136` (`repair_loop` telemetry returned by `spechatch_verify(spec_id=...)` and `spechatch_context(spec_id=...)`) alongside all existing checks with zero errors.
- [x] **AC-2:** **GIVEN** `DEC-0001` recorded via `spechatch decisions add`, **WHEN** synced to Incubator and `specs/ROADMAP.md`, **THEN** `specs/decisions/DEC-0001-*.md` exists, `DEC-0001` is persisted in Incubator Postgres and visible on the Live Spec Board **Decisions** tab, and `spechatch_context(touched_files=["src/spechatch/incubator/routes_ledger.py"])` surfaces it.
- [x] **AC-3:** **GIVEN** all changes for `000137`, **WHEN** `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)` execute, **THEN** all checks pass with zero errors and `000137` tests are attributed cleanly.

## 4. Edge Cases, Empty States & Error Handling

- **Final spec health after `000133` failing-test check:** The developer running the temporary failing test for `error_signature` matching MUST run the passing test afterward so final Live Board health assertions (`regressed == 0`, all 5 specs `healthy`) remain deterministic.
- **Multi-DB portability:** All added simulation checks run identically across SQLite, PostgreSQL 16, MySQL 8.4, and MariaDB 11.4.

## 5. Clarifications / Open Questions

- None.
