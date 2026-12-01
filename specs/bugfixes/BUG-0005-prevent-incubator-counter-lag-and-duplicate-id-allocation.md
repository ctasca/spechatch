---
id: BUG-0005
kind: bugfix
title: Prevent Incubator counter lag and duplicate ID allocation
status: done
version: 0.32.3
authors:
- ctasca
created: '2026-12-01 10:59'
updated: '2026-12-01 11:04'
files:
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/specs.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
tests:
  required: true
  files:
    - tests/test_incubator_ledger.py
    - tests/test_promote.py
---

# BUG-0005 — Prevent Incubator counter lag and duplicate ID allocation

## 1. Symptoms & Root Cause

Running `spechatch promote BS-0002 --to spec` (or `spechatch new spec ...`) with `SPECHATCH_INCUBATOR_AUTO_SYNC=true` failed with:

```text
Error: Spec ID '000029' already exists.
```

**Root cause:**
1. Specs created locally/offline (`000029`–`000033`) and later synced via `spechatch roadmap sync` (`POST /api/spechatch/v1/projects/{slug}/roadmap`) upserted rows into `SpecLedgerRow` without advancing `SpecCounter.next_value`.
2. `allocate_id()` (`POST /api/spechatch/v1/projects/{slug}/ids`) only checked `SpecCounter.next_value` and `payload.start` without checking existing `SpecLedgerRow` IDs for that project/prefix.
3. CLI (`cmd_new`, `cmd_promote`, `cmd_sync`) and MCP (`spechatch_new_spec`, `spechatch_promote`) callers passed `counter_cfg.start` (`1`) instead of the local high-water mark from `discover_specs()`.

## 2. Fix Plan

1. **Server (`_upsert_roadmap_row` in `src/spechatch/incubator/routes_ledger.py`)**: Advance any matching `SpecCounter.next_value` (`max(counter.next_value, num + counter.step)`) whenever a spec is upserted to the roadmap ledger.
2. **Server (`allocate_id` in `src/spechatch/incubator/routes_ledger.py`)**:
   - Compute the max numeric ID already present in `SpecLedgerRow` for `(project.id, counter.prefix)` and floor `issued_num` at `max(counter.next_value, payload.start, max_existing + counter.step)`.
   - If an existing `IdempotencyRecord` cached a stale colliding ID whose numeric value is `< payload.start`, heal it by allocating a fresh non-colliding ID and updating the idempotency record.
3. **Client (`src/spechatch/specs.py`, `src/spechatch/cli.py`, `src/spechatch/mcp_server.py`)**: Add `next_local_counter_value()` in `specs.py` and pass `start = next_local_counter_value(...)` into all `allocate_id()` calls.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project with a `SpecCounter` behind locally created specs, **WHEN** a spec (e.g. `000099`) is upserted via `POST /api/spechatch/v1/projects/{slug}/roadmap`, **THEN** the matching `SpecCounter.next_value` advances past that spec's numeric ID (`100`).
- [x] **AC-2:** **GIVEN** existing `SpecLedgerRow` entries for a project and prefix (even before a `SpecCounter` row exists), **WHEN** a client calls `POST /api/spechatch/v1/projects/{slug}/ids`, **THEN** the Incubator allocates a numeric ID strictly greater than all existing ledger IDs and never collides.
- [x] **AC-3:** **GIVEN** a stale `IdempotencyRecord` whose cached `allocated_id` is below `payload.start`, **WHEN** the client retries `POST /api/spechatch/v1/projects/{slug}/ids` with a higher `start` floor, **THEN** the Incubator heals the idempotency record by allocating and persisting a fresh non-colliding ID (`reused: false`).
- [x] **AC-4:** **GIVEN** local specs on disk, **WHEN** CLI (`new`, `promote`, `sync`) or MCP (`spechatch_new_spec`, `spechatch_promote`) requests a remote ID, **THEN** it passes the local counter high-water mark (`next_local_counter_value()`) as `start`, and all regression tests in `tests/test_incubator_ledger.py` and `tests/test_promote.py` pass.
