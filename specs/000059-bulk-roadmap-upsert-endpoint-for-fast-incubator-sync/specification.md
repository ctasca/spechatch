---
id: '000059'
kind: spec
title: Bulk Roadmap Upsert Endpoint for Fast Incubator Sync
status: done
version: 0.57.0
authors:
- ctasca
created: '2026-12-04 13:59'
updated: '2026-12-04 14:14'
files:
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
tests:
  required: true
  files:
    - tests/test_incubator_ledger.py
    - tests/test_cli_coordination_and_sync.py
---

# 000059 — Bulk Roadmap Upsert Endpoint for Fast Incubator Sync

## 1. Intent & Problem

`spechatch roadmap sync --remote` (and the `spechatch_roadmap_sync` MCP tool) currently loops over every spec on disk and sends one `POST /api/spechatch/v1/projects/{slug}/roadmap` HTTP request per spec. Because each request opens a fresh HTTP/TLS connection (`urllib.request`) and executes a full database transaction — including loading all project specs for cycle validation and all project counters for floor advancement — syncing ~80 specs against a remote PostgreSQL/Neon Incubator takes ~50+ seconds (~400+ SQL round-trips).

This spec introduces a single-request, single-transaction bulk upsert endpoint `POST /api/spechatch/v1/projects/{slug}/roadmap/bulk` that loads existing project rows and counters once, validates dependencies in memory, diff-skips unchanged rows, commits in a single transaction, and automatically falls back to per-spec `POST /roadmap` when talking to older Incubator servers.

## 2. Scope & Non-Goals

### In Scope
- **Server (`src/spechatch/incubator/routes_ledger.py`):**
  - Add `BulkUpsertRoadmapRequest(specs: list[UpsertRoadmapRequest])` and `BulkUpsertRoadmapResponse(project_slug, total, created, updated, unchanged)`.
  - Add `POST /api/spechatch/v1/projects/{slug}/roadmap/bulk` (`developer+` RBAC):
    - Loads all existing `SpecLedgerRow`s and `SpecCounter`s for the project in 2 `SELECT` queries.
    - Deduplicates incoming `specs` by `spec_id` (last-write-wins within payload) and validates dependency acyclicity against the merged graph once in memory (raising HTTP `400` on cycle without mutating the DB).
    - Diffs each incoming spec against its existing `SpecLedgerRow`; skips unchanged rows without bumping `updated_at` or emitting events.
    - Inserts new rows, updates changed rows, advances matching `SpecCounter.next_value` floors in memory once, and commits in a single transaction.
    - Publishes `roadmap.upserted` events and schedules webhooks only for newly created rows or rows whose `status` or `version` changed.
- **Client (`src/spechatch/client.py`):**
  - Add `IncubatorClient.upsert_roadmap_bulk(project_slug, *, specs, constitution_hash=None)` calling `POST /api/spechatch/v1/projects/{slug}/roadmap/bulk`.
  - Automatically fall back to per-spec `upsert_roadmap()` if the remote server responds with HTTP `404` or `405` (backward compatibility with pre-`0.57.0` Incubator servers).
- **CLI & MCP (`src/spechatch/cli.py`, `src/spechatch/mcp_server.py`):**
  - Update `spechatch roadmap sync --remote` and `SpechatchMCPToolset.roadmap_sync()` to call `upsert_roadmap_bulk()` and report created/updated/unchanged counts cleanly.
- **Tests (`tests/test_incubator_ledger.py`, `tests/test_cli_coordination_and_sync.py`):**
  - Test bulk create, diff-skip on repeat sync (verifying `unchanged` count and preserved `updated_at`), partial update, cycle detection (`400` atomic rollback), RBAC (`403` for `viewer`), and client `404` fallback.

### Out of Scope
- Deleting orphaned specs in `/roadmap/bulk` (handled by `POST /reconcile` from `000058`).
- Changing the existing single-spec `POST /roadmap` contract.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a project in the Incubator with existing and new specs, **WHEN** `POST /api/spechatch/v1/projects/{slug}/roadmap/bulk` is called by a `developer+` principal, **THEN** all specs are upserted in a single transaction, counters advance to the highest numeric suffix, and the response accurately reports `total`, `created`, `updated`, and `unchanged`.
- [x] **AC-2:** **GIVEN** the same payload is submitted a second time with no field changes, **WHEN** `POST /roadmap/bulk` runs, **THEN** it returns `created=0`, `updated=0`, `unchanged=N` and does not modify `updated_at` on unchanged rows.
- [x] **AC-3:** **GIVEN** a bulk payload containing a dependency cycle (e.g., `A -> B -> A`), **WHEN** `POST /roadmap/bulk` is called, **THEN** the server rejects the request with HTTP `400` and writes zero partial changes to the database.
- [x] **AC-4:** **GIVEN** a `viewer`-role principal when `SPECHATCH_AUTH_ENABLED=true`, **WHEN** `POST /roadmap/bulk` is called, **THEN** the server returns `403 Forbidden`; and when `IncubatorClient.upsert_roadmap_bulk()` encounters a `404`/`405` from an older server, it transparently falls back to per-spec `POST /roadmap`.

## 4. Edge Cases, Empty States & Error Handling

- **Empty `specs` list:** Returns `200 OK` with `total=0, created=0, updated=0, unchanged=0` without error.
- **Duplicate `spec_id` within one payload:** Deduplicated deterministically (last entry wins) before cycle validation and upsert.
- **Anonymous owner upgrade:** Same behavior as single-spec `_upsert_roadmap_row` — an existing `anonymous` owner is upgraded to the authenticated `principal.username` when `payload.owner` is omitted.
- **Mixed client/server versions:** Client catches `IncubatorClientError` with HTTP `404`/`405` on `/roadmap/bulk` and falls back to per-spec `POST /roadmap`.

## 5. Clarifications / Open Questions

None — all requirements and edge cases are clearly defined.
