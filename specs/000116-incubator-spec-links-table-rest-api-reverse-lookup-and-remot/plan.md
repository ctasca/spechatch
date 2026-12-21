# 000116 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/incubator/models.py`**:
  - Add `SpecLink(SQLModel, table=True)` with `__tablename__ = prefixed_table_name("spec_links")`, unique `(project_id, spec_id, url)` (`url` max_length 512), and `(project_id, provider, ref)` composite index.
- **`src/spechatch/incubator/migrations/versions/0012_spec_links.py`**:
  - Alembic migration (`down_revision = "0011_spec_closed_reason"`) creating `prefixed_table_name("spec_links")` with FK `ondelete="CASCADE"`, unique constraint, and indexes compatible with PostgreSQL, MySQL/MariaDB (`utf8mb4`), and SQLite.
- **`src/spechatch/incubator/routes_links.py` (new module)**:
  - Pydantic request/response contracts: `SpecLinkUpsertRequest`, `SpecLinkQueryRequest`, `SpecLinkResponse`, `SpecLinkListResponse`.
  - Endpoints registered in `src/spechatch/incubator/app.py`:
    - `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` (`developer+`)
    - `GET /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` (`viewer+`)
    - `DELETE /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links/{link_id}` (`developer+`)
    - `GET /api/spechatch/v1/projects/{slug}/links` (`viewer+`)
    - `POST /api/spechatch/v1/projects/{slug}/links/query` (`viewer+`, JSON body only)
  - Helper `reconcile_spec_links(session, project_id, spec_id, links, *, actor)` reused by `routes_ledger.py` during roadmap upsert/bulk sync.
- **`src/spechatch/incubator/routes_ledger.py` & `routes_coordination.py`**:
  - Extend `RoadmapUpsertRequest` with optional `links: list[SpecLinkUpsertRequest] | None = None`; when non-None, call `reconcile_spec_links()` atomically inside the same DB transaction.
  - Include `links` on `focus_spec` in `GET /projects/{slug}/context`.
- **`src/spechatch/client.py`, `src/spechatch/cli.py`, `src/spechatch/mcp_server.py`**:
  - Add `upsert_spec_link`, `list_spec_links`, `delete_spec_link`, `list_project_links`, `query_project_links` to `IncubatorClient`.
  - Add `--remote` / `--local` mutually exclusive flags to `spechatch link add|remove|list` and wire auto-sync + graceful offline fallback.
  - Include `links` in roadmap bulk sync payloads (`_build_roadmap_payload` in `cli.py` and `mcp_server.py`).
- **Docs**: Update `docs/incubator-setup.md` and regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- **Zero new dependencies:** Uses existing `[incubator]` (`fastapi`, `sqlmodel`, `alembic`) and core `pydantic` / `httpx`.
- **Reverse-Lookup Request (`POST /api/spechatch/v1/projects/{slug}/links/query`):**
  ```json
  {
    "ref": "PROJ-123",
    "provider": "jira",
    "kind": "issue",
    "spec_id": null,
    "url": null
  }
  ```
- **MCP Surface:** Unchanged (`11` `full` / `5` `core` tools within `<= 18,500` / `<= 8,500` chars).

## 3. Test Strategy

- `tests/test_incubator_spec_links.py`: End-to-end FastAPI TestClient & CLI tests covering CRUD, idempotent upsert, unsafe URL `422`, RBAC (`viewer` `403` on write/delete, `200` on read/query), JSON-body `POST .../links/query` reverse lookup, atomic `POST /roadmap/bulk` link reconciliation, `GET /context` focus_spec links, and CLI `spechatch link add|remove|list --remote` + auto-sync fallback.
- `tests/test_incubator_migrations.py` & `tests/test_mysql_support.py`: Verify `0012_spec_links` upgrade/downgrade and MySQL/MariaDB DDL safety.
- `tests/test_mcp_server.py`: Verify MCP tool count & token budgets remain strictly unchanged.
