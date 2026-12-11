---
id: '000074'
kind: spec
title: Incubator Decision Ledger, Atomic Counters, Auto-Sync, and Webhooks
status: done
epic_id: E-0004
depends_on:
  - '000073'
version: 0.69.0
authors:
  - ctasca
created: '2026-12-11 10:45'
updated: '2026-12-11 11:26'
files:
  - src/spechatch/incubator/models.py
  - src/spechatch/incubator/migrations/versions/0010_decisions_ledger.py
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/incubator/routes_coordination.py
  - src/spechatch/incubator/notifier.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_incubator_decisions.py
---

# 000074 — Incubator Decision Ledger, Atomic Counters, Auto-Sync, and Webhooks

## 1. Problem Statement

With Spec `000073`, teams have a local standalone decision registry (`specs/decisions/DEC-0001-*.md`) and configurable counters. However, in multi-developer or multi-agent repositories working across parallel Git branches:

1. Local counter scanning can mint duplicate IDs (`DEC-0001`) on concurrent branches before merge.
2. Fresh agent sessions calling `spechatch_context` on one branch cannot see active architectural decisions just recorded on another branch until merged.
3. Teams with Incubator Slack/Discord/Teams webhooks configured receive no notification when a new architectural decision is recorded, superseded, or deprecated.

## 2. Scope & Contracts

### 2.1. Database Schema & Migration (`0010_decisions_ledger.py`)

- **Atomic Counter Reuse:** Reuse the existing `spec_counters` table with `counter_name = "decision"` (zero new counter table required; respects `SPECHATCH_TABLE_PREFIX`, SQLite, PostgreSQL/Neon, and MySQL/MariaDB).
- **New Table (`<prefix>decisions`, SQLModel `DecisionLedgerRow`):**
  - `id` (PK int)
  - `project_id` (FK → `projects.id`, indexed)
  - `decision_id` (str, unique per `(project_id, decision_id)`)
  - `status` (`active | superseded | deprecated`, indexed)
  - `choice` (str)
  - `rejected_json` (str, JSON list)
  - `reason` (str)
  - `scope_json` (str, JSON list)
  - `specs_json` (str, JSON list)
  - `version` (str | None)
  - `authors_json` (str, JSON list)
  - `superseded_by` (str | None)
  - `source` (`standalone | inline`)
  - `file_path` (str | None)
  - `created_at` (datetime), `updated_at` (datetime)
- Reversible Alembic migration (`upgrade` + `downgrade`) dialect-safe across SQLite, PostgreSQL, and MySQL/MariaDB.

### 2.2. Incubator HTTP API Endpoints

Under `/api/spechatch/v1/projects/{slug}`:

1. `POST /decisions/allocate` (member+):
   - Request: `{ "prefix": "DEC-", "start": 1, "pad": 4, "step": 1, "local_floor": 0 }` (honors `Idempotency-Key` header if provided).
   - Atomically advances `spec_counters` (`counter_name="decision"`, ensuring `next_value >= max(start, local_floor + step)`) and returns `{ "decision_id": "DEC-0001", "counter_value": 1 }`.
2. `POST /decisions/sync` (member+):
   - Request: `{ "decisions": [ ... ], "prefix": "DEC-", "pad": 4, "step": 1 }`.
   - Upserts each decision by `(project_id, decision_id)`, advances the `decision` counter floor to at least the max synced numeric ID, and returns `{ "created": N, "updated": M, "unchanged": K }`.
   - **State-Transition-Only Webhooks:** Emits webhook events **only** when a row is newly created (`decision.created`) or its `status` changes (`decision.superseded`, `decision.deprecated`). Unchanged re-syncs emit **0** webhook events.
3. `GET /decisions` (viewer+):
   - Query param: `status=active|superseded|deprecated|all` (default: `active`).
   - Returns list of synced decision records for the project.
4. `GET /context` enrichment:
   - Includes `active_decisions` list from the `decisions` table alongside existing `active_specs`, `active_leases`, and `regressed_specs`.

### 2.3. Webhook Events (`notifier.py`)

- Add supported event types: `decision.created`, `decision.superseded`, `decision.deprecated`.
- Render crisp Slack, Discord, Microsoft Teams, and generic JSON payloads showing `decision_id`, `choice`, `rejected`, `reason`, `specs`, `version`, and `superseded_by` (when applicable).

### 2.4. CLI & MCP Piggybacked Auto-Sync (Zero New MCP Tools)

- **Zero new MCP tools** (MCP tool count remains strictly 19).
- `spechatch decisions add [--remote | --local]`:
  - When `--remote` or `SPECHATCH_INCUBATOR_AUTO_SYNC=true` (and not `--local`) and `--id` is omitted, calls `POST /decisions/allocate` for an atomic ID and `POST /decisions/sync` after writing the file.
  - If unreachable in auto-sync mode, warns on `stderr` and falls back cleanly to local ID allocation (exit `0`). If `--remote` was explicitly passed and unreachable, exits `1`.
- `spechatch decisions supersede` & `spechatch decisions deprecate` (`[--remote | --local]`):
  - Sync updated decision state to Incubator when auto-sync / `--remote` is active (graceful offline warning in auto-sync mode).
- `spechatch sync` & `spechatch roadmap sync` (when remote sync runs and not `--local` or `--dry-run`):
  - Automatically sync all local decisions via `POST /decisions/sync` and print a concise 1-line summary (e.g. `Synced 3 decision(s) to Incubator (1 created, 0 updated, 2 unchanged).`).
- MCP `spechatch_context`:
  - Merges remote `active_decisions` (for IDs not already present locally) into `active_decisions` when connected to the Incubator.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** an Incubator database migrated through `0010_decisions_ledger.py`, **WHEN** `POST /api/spechatch/v1/projects/{slug}/decisions/allocate` is called concurrently or sequentially, **THEN** it atomically increments `spec_counters` (`counter_name="decision"`) and returns unique monotonic `DEC-0001`, `DEC-0002`, ... IDs without collisions.
- [x] **AC-2:** **GIVEN** a project with a registered webhook subscribed to `decision.*` (or `*`), **WHEN** `POST /decisions/sync` creates a new decision, transitions it to `superseded`, transitions another to `deprecated`, and then re-syncs unchanged decisions, **THEN** `decision.created`, `decision.superseded`, and `decision.deprecated` fire once per actual state transition and **zero** events fire on unchanged re-syncs.
- [x] **AC-3:** **GIVEN** `SPECHATCH_INCUBATOR_AUTO_SYNC=true` (or `--remote`), **WHEN** a user runs `spechatch decisions add`, `supersede`, `deprecate`, `spechatch sync`, or `spechatch roadmap sync`, **THEN** decisions allocate/sync with the Incubator automatically, while `--local` and `--dry-run` make zero HTTP calls and offline auto-sync falls back locally with a warning.
- [x] **AC-4:** **GIVEN** an active decision synced to the Incubator from another branch, **WHEN** MCP `spechatch_context` runs with Incubator connectivity, **THEN** `active_decisions` includes both local and remote-only active decisions, and total MCP tool count remains strictly **19**.
- [x] **AC-5:** **GIVEN** Alembic upgrade and downgrade tests on SQLite (and MySQL/Postgres dialect compatibility checks), **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and tests pass with 0 issues.

## 4. Out of Scope

- Adding new MCP tools (MCP surface remains strictly 19 tools).
- `ROADMAP.md` Architectural Decisions table and `roadmap summarize` integration (Spec `000075`).
- Interactive `-i` wizard and `?keyword` scope picker (Spec `000076`).
