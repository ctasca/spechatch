# 000007 — Technical Plan

## 1. Architecture & Modules

- **`migrations/versions/0003_coordination_and_events.py`**:
  - Adds columns `depends_on_json`, `rev`, `claimed_by`, `lease_expires_at`, and `constitution_hash` to `<prefix>spec_ledger` using `batch_alter_table`.
  - Creates `<prefix>spec_approvals` and `<prefix>spec_revisions` tables with indexes on `(project_id, spec_id)`.
- **`src/spechatch/incubator/models.py`**:
  - Updates `SpecLedgerRow` with the new coordination columns and registers `SpecApproval` and `SpecRevision` in `_PREFIXED_MODELS`.
  - Adds Pydantic I/O schemas: `ApprovalCreateRequest`, `ApprovalView`, `ReviseRequest`, `RevisionView`, `ClaimRequest`, `ClaimView`, `EpicProgressView`, `EpicNextResponse`, `ContextResponse`, `IncubatorEvent`.
  - Updates `UpsertRoadmapRequest` and `RoadmapRowView` to carry `depends_on`, `rev`, `claimed_by`, `lease_expires_at`, and `constitution_hash`.
- **`src/spechatch/incubator/events.py`**:
  - Lightweight thread-safe / async-compatible `ProjectEventBus` storing per-project subscriber queues and publishing typed `IncubatorEvent` payloads (`spec.claimed`, `spec.released`, `spec.approved`, `spec.revised`, `spec.abandoned`, `spec.tested`, `roadmap.upserted`).
- **`src/spechatch/incubator/routes_coordination.py`** (mounted in `src/spechatch/incubator/app.py`):
  - `POST/GET /api/spechatch/v1/projects/{slug}/specs/{spec_id}/approvals`
  - `POST/GET /api/spechatch/v1/projects/{slug}/specs/{spec_id}/revise` (and `GET .../revisions`)
  - `POST/DELETE /api/spechatch/v1/projects/{slug}/specs/{spec_id}/claim`
  - `GET /api/spechatch/v1/projects/{slug}/epics/{epic_id}` and `GET .../epics/{epic_id}/next`
  - `GET /api/spechatch/v1/projects/{slug}/context`
  - `GET /api/spechatch/v1/projects/{slug}/events` (FastAPI `StreamingResponse` with `text/event-stream`, optional `max_events` for bounded/test reads)
- **`src/spechatch/incubator/routes_ledger.py`**:
  - Validates acyclic `depends_on` graph on `POST /roadmap` and `POST /bootstrap`, and publishes SSE events on upsert/test/abandon.
- **`src/spechatch/client.py` & `src/spechatch/cli.py`**:
  - Adds client methods (`approve_spec`, `revise_spec`, `claim_spec`, `release_claim`, `get_epic_status`, `get_epic_next`, `get_context`) and CLI subcommands (`approve`, `revise`, `claim`, `epic status|next`, `context`, `sync`).
  - `sync` helper in `src/spechatch/specs.py` reconciles offline `DRAFT-*` folders/files atomically against `POST /ids`, rewrites frontmatter & cross-references, upserts to `/roadmap`, and refreshes `specs/ROADMAP.md`.

## 2. Data Contracts & Dependencies

- **RBAC Enforcement:**
  - `approvals` (`POST`): `maintainer+` AND (`not auth_enabled` OR `principal.actor_type == "human"`).
  - `revise`, `claim`, `DELETE claim`: `developer+`.
  - `GET approvals`, `GET revisions`, `GET epics/{id}`, `GET epics/{id}/next`, `GET context`, `GET events`: `viewer+`.
- **Dependencies:** Zero new third-party dependencies required (uses existing `fastapi`, `sqlmodel`, `alembic`, `pydantic`, and stdlib `asyncio`/`json`/`queue`).

## 3. Test Strategy

- `tests/test_incubator_migrations.py`: Verify `0003_coordination_and_events` upgrade & downgrade with default and custom `SPECHATCH_TABLE_PREFIX`.
- `tests/test_incubator_coordination.py`: End-to-end API tests covering human-only approvals (`403` for `agent`/`ci`, `201` for `human`), open mode, living revisions & Change Deltas, soft leases (`409` conflict, TTL expiry, renewal, release), DAG cycle rejection (`400`), epic progress roll-up & `/next` unblocked/unleased filtering, `GET /context`, and `GET /events` SSE streaming.
- `tests/test_cli_coordination_and_sync.py`: CLI tests covering `approve`, `revise`, `claim`, `epic status|next`, `context`, and `spechatch sync` offline `DRAFT-*` reconciliation (including folder rename, frontmatter rewrite, and `depends_on` reference rewrite).
