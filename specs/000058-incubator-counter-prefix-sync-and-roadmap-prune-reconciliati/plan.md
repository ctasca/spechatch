# 000058 — Architectural Plan

## 1. Architecture & Modules

- **`src/spechatch/incubator/routes_ledger.py`**:
  - Update `allocate_id()` so when `counter is not None` and `(counter.prefix != payload.prefix or counter.pad != payload.pad)`, it updates `counter.prefix`, `counter.pad`, `counter.step`, recomputes `ledger_floor` with `payload.prefix`, and resets `issued_num = max(payload.start, ledger_floor)` on prefix change.
  - Add `ReconcileCounterSpec`, `ReconcileRequest`, `ReconcileResponse`, and `@router.post("/reconcile")` guarded by `assert_project_access(session, principal, slug, min_role="maintainer")`.
- **`src/spechatch/client.py`**:
  - Add `IncubatorClient.reconcile(slug, *, valid_spec_ids, counters, dry_run=False) -> dict[str, Any]`.
- **`src/spechatch/cli.py` & `src/spechatch/mcp_server.py`**:
  - Helper to build `counters` payload from `config.counters` + `next_local_counter_value()` for each effective counter.
  - Wire `--prune` into `spechatch roadmap sync` and `prune: bool = False` into `SpechatchMCPToolset.roadmap_sync()` + `spechatch_roadmap_sync`.

## 2. Data Contracts & Dependencies

- Reuses existing SQLModel tables (`SpecRecord`, `SpecCounter`, `SpecLease`, `SpecApproval`, `SpecRevision`, `IdempotencyRecord`) — zero database migrations required.
- Zero new external dependencies.

## 3. Test Strategy

- `tests/test_incubator_ledger.py`: Test `POST /ids` prefix/pad migration (`""` → `"NTH-"` allocates `NTH-0001`), `POST /reconcile` (`dry_run=True` + live prune of orphaned specs with leases/approvals/revisions + counter reset), and `403` RBAC check for `developer` role.
- `tests/test_cli_coordination_and_sync.py`: End-to-end test for `spechatch roadmap sync --remote --prune` (and `--dry-run`) reconciling orphaned Incubator rows and counters.
