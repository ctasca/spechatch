---
id: '000116'
kind: spec
title: Incubator spec_links Table, REST API, Reverse Lookup, and Remote Sync
status: done
version: '0.105.0'
epic_id: E-0008
depends_on:
  - '000115'
created: 2026-12-21 13:11
updated: '2026-12-21 13:11'
files:
  - src/spechatch/incubator/models.py
  - src/spechatch/incubator/migrations/versions/0012_spec_links.py
  - src/spechatch/incubator/routes_links.py
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/incubator/routes_coordination.py
  - src/spechatch/incubator/app.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - docs/incubator-setup.md
  - docs/cli-reference.md
scope:
  - src/spechatch/incubator/models.py
  - src/spechatch/incubator/migrations/versions/0012_spec_links.py
  - src/spechatch/incubator/routes_links.py
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/incubator/routes_coordination.py
  - src/spechatch/incubator/app.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - docs/incubator-setup.md
  - docs/cli-reference.md
tests:
  required: true
  paths:
    - tests/test_incubator_spec_links.py
    - tests/test_incubator_migrations.py
    - tests/test_mysql_support.py
    - tests/test_mcp_server.py
---

# 000116 — Incubator spec_links Table, REST API, Reverse Lookup, and Remote Sync

## 1. Intent & Problem

Child Spec 2 of approved Epic **E-0008** (depends on `000115`). Local external spec linking (`links:` frontmatter + `spechatch link`) works 100% offline in Git, but multi-developer teams running a shared **SpecHatch Incubator** server need cross-branch persistence, RBAC-protected CRUD, and reverse lookup (e.g., "which specs across all branches implement Jira `PROJ-123` or GitHub PR `#42`?") without cloning every branch locally.

This specification adds the normalized `<table_prefix>spec_links` SQLModel table and Alembic migration `0012_spec_links.py` (PostgreSQL, MySQL/MariaDB, SQLite), dedicated FastAPI endpoints with zero query parameters (using JSON-body `POST .../links/query`), automatic link reconciliation during `POST /roadmap` and `POST /roadmap/bulk`, Incubator client/CLI `--remote` & `--local` / auto-sync support on `spechatch link`, and remote link surfacing in Incubator context responses.

## 2. Scope & Non-Goals

### In Scope
- **Database Schema & Migration (`0012_spec_links.py`):**
  - SQLModel table `SpecLink` mapped to `prefixed_table_name("spec_links")` (`id`, `project_id` FK → `projects.id` CASCADE, `spec_id`, `provider`, `kind`, `ref`, `url` bounded to `512` chars for MySQL/MariaDB InnoDB `utf8mb4` index safety, `title`, `relation`, `created_by`, `created_at`).
  - Unique constraint `uq_spec_links_project_spec_url` on `(project_id, spec_id, url)` and composite index on `(project_id, provider, ref)` plus `project_id` and `spec_id`.
  - Clean `upgrade()` and `downgrade()` verified on SQLite, PostgreSQL, and MySQL/MariaDB DDL tests.
- **Dedicated FastAPI Router (`src/spechatch/incubator/routes_links.py`):**
  - `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` (`developer+`): idempotent upsert on `(project_id, spec_id, normalized_url)` with URL safety validation (`find_unsafe_link_issues`).
  - `GET /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` (`viewer+`): list links for a spec.
  - `DELETE /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links/{link_id}` (`developer+`): delete a link by ID (returns `404` if not found in that project/spec).
  - `GET /api/spechatch/v1/projects/{slug}/links` (`viewer+`): list all project links (zero query parameters).
  - `POST /api/spechatch/v1/projects/{slug}/links/query` (`viewer+`): cross-branch reverse lookup & filtering via JSON request body (`ref`, `provider`, `kind`, `spec_id`, `url`) — zero query parameters.
- **Atomic Roadmap Bulk Reconciliation (`routes_ledger.py` & `routes_coordination.py`):**
  - `POST /projects/{slug}/roadmap` and `POST /projects/{slug}/roadmap/bulk` accept optional `links: list[ExternalLink]` per spec row and atomically reconcile `<table_prefix>spec_links` for synced specs (when `links` is explicitly provided on a row).
  - `GET /projects/{slug}/context` includes `links` on `focus_spec` when present.
- **Client & CLI Integration (`src/spechatch/client.py`, `src/spechatch/cli.py`, `src/spechatch/mcp_server.py`):**
  - `IncubatorClient` methods: `upsert_spec_link`, `list_spec_links`, `delete_spec_link`, `list_project_links`, `query_project_links`.
  - `spechatch link add|remove|list` accept mutually exclusive `--remote` / `--local` flags:
    - Local-only default (when `SPECHATCH_INCUBATOR_AUTO_SYNC=false`) runs zero network calls.
    - When `SPECHATCH_INCUBATOR_AUTO_SYNC=true` (unless `--local`), `link add|remove` updates local frontmatter first, then syncs to Incubator (gracefully warning and continuing locally if unreachable).
    - Explicit `--remote` forces Incubator sync or cross-branch query (`spechatch link list --remote --ref PROJ-123` calls `POST .../links/query`) and fails fast if unconfigured or unreachable.
  - `spechatch roadmap sync --remote` and `spechatch_roadmap_sync` include `links` per spec in bulk sync payloads.
- **Docs:** Document the 5 new Incubator link endpoints in `docs/incubator-setup.md` and regenerate `docs/cli-reference.md`.

### Out of Scope
- Webhook event dispatch (`spec.linked`, `spec.unlinked`) — deferred to **Child Spec 3** of `E-0008`.
- Adding a 12th MCP tool (MCP server remains strictly at `11` `full` / `5` `core` tools within schema character budgets).
- Live outbound API calls to Jira, GitHub, Linear, or third-party trackers.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the Incubator database on SQLite (and MySQL/PostgreSQL DDL), **WHEN** Alembic migrates to `head` (`0012_spec_links`), **THEN** `<table_prefix>spec_links` is created with unique `(project_id, spec_id, url)` and `(project_id, provider, ref)` index, and downgrades cleanly to `0011_spec_closed_reason`.
- [x] **AC-2:** **GIVEN** an authenticated Incubator server with `viewer` and `developer` API keys, **WHEN** a `developer` calls `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links`, **THEN** the link is upserted idempotently (and unsafe URLs return `422`), `GET .../links` returns all project links with zero query parameters, `DELETE .../links/{link_id}` removes it, and a `viewer` receives `403` on write/delete while succeeding on read/query.
- [x] **AC-3:** **GIVEN** specs linked across multiple branches in the Incubator, **WHEN** a client sends a JSON body `{ "ref": "PROJ-123", "provider": "jira" }` to `POST /api/spechatch/v1/projects/{slug}/links/query` (or runs `spechatch link list --remote --ref PROJ-123`), **THEN** every matching spec link is returned cleanly without using URL query parameters.
- [x] **AC-4:** **GIVEN** local specs with `links:`, **WHEN** `spechatch roadmap sync --remote` (or `POST /projects/{slug}/roadmap/bulk`) executes, **THEN** `<table_prefix>spec_links` is reconciled atomically to match the synced specs' links (adding new links and pruning removed ones).
- [x] **AC-5:** **GIVEN** `SPECHATCH_INCUBATOR_AUTO_SYNC=true`, **WHEN** a user runs `spechatch link add` or `spechatch link remove` while the Incubator is reachable, **THEN** both local frontmatter and Incubator are updated; and **WHEN** the Incubator is unreachable (or `--local` is passed), **THEN** local frontmatter still succeeds cleanly without failing.
- [x] **AC-6:** **GIVEN** updated docs and tests, **WHEN** `spechatch_test_run(remote=True)`, `spechatch verify`, and `make check` run, **THEN** all tests pass, MCP tool count/budgets remain unchanged, and zero regressions occur.

## 4. Edge Cases, Empty States & Error Handling

- **Duplicate upsert on `POST .../specs/{spec_id}/links`:** Updates `title`, `relation`, `provider`, `kind`, `ref` idempotently and returns `200` with the existing row ID instead of raising a DB integrity error.
- **Unsafe URL sent to Incubator API (`javascript:...`, embedded credentials, `?token=...`):** Rejected with HTTP `422` and descriptive error detail before touching the database.
- **Deleting a link from another project or spec:** Returns HTTP `404` (never leaks or deletes cross-project records).
- **`POST .../links/query` with empty JSON `{}`:** Returns all links for the project (same as `GET .../links`).
- **`spechatch link remove --remote`:** Looks up matching remote links for the spec (by `ref` or normalized URL) and deletes each matching `link_id` via `DELETE .../specs/{spec_id}/links/{link_id}`.
- **Backward compatibility for older clients sending `POST /roadmap/bulk` without a `links` field:** When `links` is `None` (omitted), existing remote links for that spec are preserved untouched; when `links` is an explicit list (including `[]`), remote links for that spec are reconciled to match.

## 5. Clarifications / Open Questions

- None — all table columns, JSON-body reverse-lookup endpoints, RBAC levels, and dual-mode sync semantics were approved in Epic `E-0008`.
