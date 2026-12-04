# 000059 — Tasks

- [x] **T1:** Add `BulkUpsertRoadmapRequest`, `BulkUpsertRoadmapResponse`, in-memory cycle validation, and `POST /projects/{slug}/roadmap/bulk` in `src/spechatch/incubator/routes_ledger.py`.
- [x] **T2:** Add `IncubatorClient.upsert_roadmap_bulk()` (with `404`/`405` fallback) in `src/spechatch/client.py` and wire it into `src/spechatch/cli.py` and `src/spechatch/mcp_server.py`.
- [x] **T3:** Add unit and CLI integration tests in `tests/test_incubator_ledger.py` and `tests/test_cli_coordination_and_sync.py`.
