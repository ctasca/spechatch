---
id: '000007'
kind: spec
title: Human Checkpoints, Living Revisions, Soft Leases, Epics DAG, Context, SSE,
  and Offline Sync
status: done
epic_id: E-0001
depends_on:
- '000006'
version: 0.8.0
authors:
- carlo.tasca
created: 2026-11-27 16:41
updated: 2026-11-27 16:51
tests:
  required: true
  pytest:
  - tests/test_incubator_coordination.py
  - tests/test_incubator_migrations.py
  - tests/test_cli_coordination_and_sync.py
---

# 000007 — Human Checkpoints, Living Revisions, Soft Leases, Epics DAG, Context, SSE, and Offline Sync

## 1. Intent & Problem

With Spec `000005` (Auth/RBAC/API keys) and Spec `000006` (Core Ledger API, atomic IDs, client, and Neon support) in place, teams and AI agents can allocate monotonic IDs and sync roadmap rows — but still lack the coordination primitives that prevent multi-agent collisions, enforce human-in-the-loop checkpoints, support post-merge living spec revisions, and reconcile offline `DRAFT-` specs upon reconnect.

This final child spec of Epic `E-0001` delivers the complete Phase 2 coordination layer across the incubator server, Alembic schema, HTTP client, and CLI.

## 2. Scope & Non-Goals

### In Scope
- **Alembic Migration `0003_coordination_and_events.py`:**
  - Extend `spec_ledger` with `depends_on_json`, `rev`, `claimed_by`, `lease_expires_at`, and `constitution_hash`.
  - Add prefixed tables `spec_approvals` and `spec_revisions` (reversible `upgrade`/`downgrade`, `render_as_batch=True`).
- **Human Checkpoints:** `POST/GET /api/spechatch/v1/projects/{slug}/specs/{spec_id}/approvals` enforcing `actor_type == "human"` (rejecting `agent` and `ci` API keys with `403 Forbidden`) and binding approvals to `phase`, `content_hash`, and `constitution_hash`.
- **Living Revisions & Change Deltas:** `POST/GET /api/spechatch/v1/projects/{slug}/specs/{spec_id}/revise` incrementing `rev`, recording structured Change Deltas (`added`, `modified`, `removed`), and reopening completed specs to `in_progress`.
- **Soft Advisory Leases:** `POST/DELETE /api/spechatch/v1/projects/{slug}/specs/{spec_id}/claim` with TTL auto-expiry, renewal by the same actor, and `409 Conflict` when actively leased by another actor (unless `force=true`).
- **Epics DAG & Progress Roll-Up:** Cycle detection on `depends_on` during roadmap upsert (`400 Bad Request` on cycle), `GET /api/spechatch/v1/projects/{slug}/epics/{epic_id}` dynamic roll-up, and `GET /api/spechatch/v1/projects/{slug}/epics/{epic_id}/next` returning unblocked, unleased child specs.
- **Agent Orientation Context:** `GET /api/spechatch/v1/projects/{slug}/context` returning active specs, active leases, optional `spec_id` epic/upstream/sibling context, and active constitution metadata.
- **Typed Server-Sent Events (SSE):** `GET /api/spechatch/v1/projects/{slug}/events` streaming actionable JSON events (`spec.claimed`, `spec.released`, `spec.approved`, `spec.revised`, `spec.abandoned`, `spec.tested`, `roadmap.upserted`).
- **CLI & Client Integration:** `spechatch approve`, `spechatch revise`, `spechatch claim`, `spechatch epic status|next`, `spechatch context`, and `spechatch sync` (offline `DRAFT-*` ID allocation, folder/frontmatter rewrite, and ledger upsert).

### Out of Scope
- Git pre-commit hooks (`spechatch install-hooks`, `spechatch verify --staged`) and JUnit CI regression ingestion (Phase 3).
- MCP server wrapper and React Web Board with JWT/MFA (Phase 4).
- Multi-replica PostgreSQL `LISTEN/NOTIFY` fan-out (in-process async `EventBus` covers single-instance Phase 2 deployments).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a `human` API key with `maintainer` or higher project role calls `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/approvals`, THE SYSTEM SHALL persist an immutable approval record bound to `phase`, `content_hash`, and `constitution_hash`, and emit a `spec.approved` event.
- [x] **AC-2:** WHEN an `agent` or `ci` API key calls `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/approvals` while `SPECHATCH_AUTH_ENABLED=true`, THE SYSTEM SHALL reject the request with `403 Forbidden`.
- [x] **AC-3:** WHEN a `developer` calls `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/revise`, THE SYSTEM SHALL increment `rev`, store the Change Delta (`added`, `modified`, `removed`), move a `done` spec back to `in_progress`, and emit a `spec.revised` event.
- [x] **AC-4:** WHEN a `developer` calls `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/claim`, THE SYSTEM SHALL record `claimed_by` and `lease_expires_at`, return `409 Conflict` if another actor holds an active unexpired lease without `force=true`, allow expired leases to be reclaimed automatically, and support explicit release via `DELETE .../claim`.
- [x] **AC-5:** WHEN `POST /roadmap` receives `depends_on` edges that form a cycle, THE SYSTEM SHALL reject the request with `400 Bad Request`; WHEN `GET /epics/{epic_id}` or `GET /epics/{epic_id}/next` is called, THE SYSTEM SHALL return dynamically computed child roll-up progress and only unblocked, unleased child specs.
- [x] **AC-6:** WHEN `GET /api/spechatch/v1/projects/{slug}/context` is called (optionally with `spec_id`), THE SYSTEM SHALL return active specs, active leases, epic/upstream/sibling context for `spec_id`, and constitution metadata.
- [x] **AC-7:** WHEN a client subscribes to `GET /api/spechatch/v1/projects/{slug}/events`, THE SYSTEM SHALL stream typed SSE frames (`event:` + `data:` JSON) for project coordination mutations.
- [x] **AC-8:** WHEN `spechatch sync` runs in a repository containing offline `DRAFT-*` specs, THE SYSTEM SHALL atomically allocate sequential IDs from the incubator (with deterministic `Idempotency-Key`), rename the draft paths, rewrite frontmatter IDs and cross-references, upsert to `/roadmap`, and sync `specs/ROADMAP.md`.
- [x] **AC-9:** WHEN Alembic upgrades to `0003_coordination_and_events` and downgrades back to `0002_ledger_and_counters` (with default and custom `SPECHATCH_TABLE_PREFIX`), THE SYSTEM SHALL succeed cleanly on SQLite and remain PostgreSQL-compatible.

## 4. Edge Cases, Empty States & Error Handling

- **Missing spec on approval/revise/claim:** Return `404 Not Found` if `spec_id` does not exist in the project's `spec_ledger`.
- **Invalid approval phase:** Return `422 Unprocessable Entity` via Pydantic literal validation (`specify | clarify | plan | tasks | implement`).
- **Expired lease:** Treat `lease_expires_at <= now` as unleased across `claim`, `epics/{id}/next`, and `context`.
- **Self-dependency or multi-hop cycle in `depends_on`:** Return `400 Bad Request` naming the cycle.
- **No `DRAFT-*` specs during `spechatch sync`:** Exit `0` with a clear message (`No offline DRAFT specs found to reconcile.`).
- **Open mode (`SPECHATCH_AUTH_ENABLED=false`):** Anonymous principal is permitted on all coordination endpoints (including `approvals`) for zero-friction solo local usage.

## 5. Clarifications / Open Questions

- None. All contracts align with `specs/constitution.md`, `specs/epics/E-0001-.../EPIC.md`, and `spechatch-incubator-blueprint.md`.
