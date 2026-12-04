# 000059 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/incubator/routes_ledger.py`**
   - Add Pydantic schemas `BulkUpsertRoadmapRequest` and `BulkUpsertRoadmapResponse`.
   - Extract `_validate_bulk_acyclic_dependencies(existing_deps_map, incoming_specs)` to validate the merged adjacency graph in memory in $O(V + E)$ without per-spec DB queries.
   - Add `POST /roadmap/bulk` (`developer+` RBAC) to load project ledger rows & counters once, diff-skip unchanged rows, stage inserts/updates + in-memory `SpecCounter.next_value` advances, commit once, and publish events/webhooks only for created or status/version-changed specs.
2. **`src/spechatch/client.py`**
   - Extract `_spec_to_roadmap_payload(spec, *, owner=None, constitution_hash=None)` shared by `upsert_roadmap()` and `upsert_roadmap_bulk()`.
   - Add `upsert_roadmap_bulk(project_slug, *, specs, constitution_hash=None)` with `404`/`405` fallback to per-spec `upsert_roadmap()`.
3. **`src/spechatch/cli.py` & `src/spechatch/mcp_server.py`**
   - Switch `spechatch roadmap sync --remote` and `SpechatchMCPToolset.roadmap_sync()` from per-spec loop to `client.upsert_roadmap_bulk()`.

## 2. Data Contracts & Dependencies

- **Request (`BulkUpsertRoadmapRequest`):** `specs: list[UpsertRoadmapRequest]`
- **Response (`BulkUpsertRoadmapResponse`):** `project_slug: str`, `total: int`, `created: int`, `updated: int`, `unchanged: int`
- **No schema migration required:** Operates purely on existing `SpecLedgerRow` and `SpecCounter` tables.

## 3. Test Strategy

- `tests/test_incubator_ledger.py`: bulk create, idempotent diff-skip (`unchanged` + `updated_at` preserved), partial update, cycle rejection (`400` atomic rollback), and viewer RBAC (`403`).
- `tests/test_cli_coordination_and_sync.py`: CLI `roadmap sync --remote` bulk summary output and client `404` fallback to per-spec `POST /roadmap`.
