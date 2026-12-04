---
id: '000058'
kind: spec
title: Incubator Counter Prefix Sync and Roadmap Prune Reconciliation (spechatch roadmap sync --prune)
status: done
version: 0.56.0
authors:
- ctasca
created: '2026-12-04 13:21'
updated: '2026-12-04 13:35'
files:
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - src/spechatch/manpage.py
  - README.md
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_incubator_ledger.py
    - tests/test_cli_coordination_and_sync.py
---

# 000058 — Incubator Counter Prefix Sync and Roadmap Prune Reconciliation (`spechatch roadmap sync --prune`)

## 1. Intent & Problem

Two issues occur when a project's `spechatch.project.yml` counters evolve or when specs are renamed/deleted locally:

1. **Stale counter prefixes in `POST /ids`:** If a `SpecCounter` row already exists in the Incubator database with an older `prefix` or `pad` (for example `prefix=""`, `pad=6`), `allocate_id()` in `routes_ledger.py` currently ignores the updated `payload.prefix` (`"NTH-"`) and `payload.pad` (`4`) from `spechatch.project.yml`, causing new `nice-to-have` or `brainstorm` specs to be allocated with global-style IDs (`000058` instead of `NTH-0001`).
2. **Orphaned ledger rows after local rename/delete:** `POST /roadmap` only upserts specs, so renamed or deleted specs remain in the Incubator database indefinitely with no authenticated CLI/API way to prune them or reconcile `SpecCounter` values back to Git's source of truth.

This spec fixes `POST /ids` so counter prefix/pad changes take effect immediately, adds a `maintainer+` `POST /api/spechatch/v1/projects/{slug}/reconcile` endpoint, and wires `--prune` into `spechatch roadmap sync` (and `spechatch_roadmap_sync` MCP tool) so Git remains the authoritative source of truth without manual SQL.

## 2. Scope & Non-Goals

### In Scope
- **Fix `allocate_id()` (`POST /api/spechatch/v1/projects/{slug}/ids`) in `src/spechatch/incubator/routes_ledger.py`:**
  - When an existing `SpecCounter` row has `counter.prefix != payload.prefix` or `counter.pad != payload.pad`, update `counter.prefix`, `counter.pad`, and `counter.step` to match the request payload, recompute `ledger_floor` using `payload.prefix`, and when `prefix` changed reset `issued_num = max(payload.start, ledger_floor)` rather than carrying over the old prefix's `next_value`.
- **New Incubator endpoint `POST /api/spechatch/v1/projects/{slug}/reconcile` in `src/spechatch/incubator/routes_ledger.py`:**
  - Requires `maintainer+` role.
  - Accepts `ReconcileRequest(valid_spec_ids: list[str], counters: list[ReconcileCounterSpec], dry_run: bool = False)`.
  - Identifies all `SpecRecord` rows in the project not in `valid_spec_ids` and all `SpecCounter` rows whose `prefix`, `pad`, `step`, or `next_value` differ from `counters`.
  - When `dry_run=False`: deletes orphaned `SpecRecord` rows (cleaning up related `SpecLease`, `SpecApproval`, `SpecRevision`, and stale `IdempotencyRecord` rows safely under FK constraints) and upserts/resets each `SpecCounter` row to match `counters`.
  - Returns `ReconcileResponse(project_slug, dry_run, pruned_spec_ids, counters_updated)`.
- **Client (`src/spechatch/client.py`):** Add `IncubatorClient.reconcile(slug, *, valid_spec_ids, counters, dry_run=False)`.
- **CLI & MCP (`src/spechatch/cli.py`, `src/spechatch/mcp_server.py`, `src/spechatch/manpage.py`):**
  - Add `--prune` flag to `spechatch roadmap sync` (works with `--remote` or `SPECHATCH_INCUBATOR_AUTO_SYNC=true`, honors `--dry-run`).
  - Add `prune: bool = False` parameter to `SpechatchMCPToolset.roadmap_sync()` and `spechatch_roadmap_sync`.
  - Update `README.md`, `manpage.py`, and regenerate `docs/cli-reference.md`.
- **Tests:** Add unit/integration tests in `tests/test_incubator_ledger.py` and `tests/test_cli_coordination_and_sync.py`.

### Out of Scope
- Deleting local spec files on disk (`--prune` only reconciles the remote Incubator ledger & counters against local Git state).
- Purging historical `AuthAuditEvent` or `WebhookDelivery` audit logs.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** an existing `SpecCounter` row in the Incubator DB with stale `prefix=""` and `pad=6`, **WHEN** `POST /ids` is called for that counter with `prefix="NTH-"`, `pad=4`, `start=1`, **THEN** the counter updates to `prefix="NTH-"`, `pad=4` and allocates `NTH-0001` (not a global-numbered ID).
- [x] **AC-2:** **GIVEN** an Incubator project containing an orphaned spec row (e.g. `000058`) and a stale counter row, **WHEN** `POST /reconcile` is called with `dry_run=True`, **THEN** it reports `pruned_spec_ids=["000058"]` and `counters_updated` without mutating the database.
- [x] **AC-3:** **GIVEN** the same Incubator state, **WHEN** `spechatch roadmap sync --remote --prune` (or `spechatch_roadmap_sync(prune=True)`) runs, **THEN** orphaned ledger rows and stale idempotency records are deleted, all `SpecCounter` rows match `spechatch.project.yml` + local disk floors, and subsequent `GET /roadmap` returns only valid specs.
- [x] **AC-4:** **GIVEN** a `developer`-role principal when `SPECHATCH_AUTH_ENABLED=true`, **WHEN** `POST /reconcile` is called, **THEN** the server rejects the request with `403 Forbidden`, and `make check` + `spechatch verify` pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Foreign-key cleanup:** Before deleting an orphaned `SpecRecord`, delete any referencing `SpecLease`, `SpecApproval`, `SpecRevision`, and `IdempotencyRecord` rows in the same transaction so PostgreSQL and MySQL FK constraints succeed cleanly.
- **`--prune` without remote sync:** If `--prune` is passed with `--local` (or without `--remote` and `SPECHATCH_INCUBATOR_AUTO_SYNC=false`), emit a clear warning/error that `--prune` requires Incubator sync.
- **Empty `valid_spec_ids` safety:** When `specs/` has zero specs on disk, `reconcile` still works predictably in `--dry-run` and live mode.

## 5. Clarifications / Open Questions

None — all requirements and edge cases are clearly defined.
