---
id: '000036'
kind: spec
title: Completing Actionable Webhooks and CLI Management
status: done
version: 0.35.0
authors:
- ctasca
created: '2026-12-01 13:22'
updated: '2026-12-01 14:02'
promoted_from: BS-0003
files:
  - migrations/versions/0006_webhook_deliveries.py
  - src/spechatch/incubator/models.py
  - src/spechatch/incubator/notifier.py
  - src/spechatch/incubator/routes_coordination.py
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - README.md
tests:
  required: true
  files:
    - tests/test_junit_ingest_and_webhooks.py
    - tests/test_incubator_migrations.py
---

# 000036 — Completing Actionable Webhooks and CLI Management

## 1. Intent & Problem

The Incubator already has the foundational webhook table (`ProjectWebhook`), HMAC-SHA256 signing (`notifier.py`), and REST CRUD endpoints (`/api/spechatch/v1/projects/{slug}/webhooks`), but webhooks are currently incomplete in practice:
1. Only `spec.regressed` (during JUnit ingest) invokes `dispatch_webhooks()`. All other lifecycle events (`spec.claimed`, `spec.released`, `spec.approved`, `spec.revised`, `spec.recovered`, `spec.abandoned`, `roadmap.upserted`) do not trigger webhooks.
2. There is no `spechatch webhook` CLI group for registering, listing, toggling, testing (`webhook.ping`), inspecting deliveries, or deleting webhooks.
3. Deliveries run inline synchronously with no retry on transient `5xx`/timeouts, no persistent delivery log in the Incubator DB, no payload format presets (`slack`, `discord`, `teams`), and no SSRF/URL validation guardrails.

## 2. Scope & Non-Goals

### In Scope
1. **Database Schema & Alembic Migration (`0006_webhook_deliveries.py`)**
   - Add `payload_format` column (`"json"` | `"slack"` | `"discord"` | `"teams"`, default `"json"`) to `ProjectWebhook` (`project_webhooks`).
   - Add `WebhookDelivery` (`webhook_deliveries`) table recording `id`, `webhook_id`, `project_id`, `event`, `spec_id`, `status_code`, `success`, `latency_ms`, `attempts`, `error`, and `delivered_at`, with a rolling retention cap of the **last 50 deliveries per webhook**.
   - Support full upgrade and downgrade across SQLite, PostgreSQL (Neon), and MySQL/MariaDB with dynamic `SPECHATCH_TABLE_PREFIX`.
2. **Payload Presets, Non-Blocking Delivery, Retries & Security (`notifier.py`)**
   - Support payload formats: `json` (default signed `IncubatorEvent` envelope), `slack` (`{"text": ...}`), `discord` (`{"content": ...}`), and `teams` (`{"text": ...}`), all signed with `X-Spechatch-Signature: sha256=<hex>` when a secret is configured.
   - Add URL validation (`http://` or `https://` only; block link-local cloud metadata host `169.254.169.254` and non-HTTP schemes).
   - Deliver with bounded retry (up to 2 retries on `5xx` or network timeout) and record every attempt outcome in `WebhookDelivery` (pruning entries beyond the newest 50 per webhook).
   - Schedule webhook delivery via FastAPI `BackgroundTasks` on lifecycle routes so slow/down endpoints never block CLI or API responses.
3. **Full Lifecycle Event Dispatch (`routes_coordination.py`, `routes_ledger.py`)**
   - Dispatch webhooks on:
     - `spec.claimed` and `spec.released`
     - `spec.approved`
     - `spec.revised`
     - `spec.regressed` and `spec.recovered` (when a previously regressed spec passes JUnit ingest)
     - `spec.abandoned`
     - `roadmap.upserted` — **only** on initial spec creation or when `status` or `version` actually changes (preventing noisy sync loops).
4. **REST Endpoints & Python Client (`routes_coordination.py`, `client.py`)**
   - Extend `POST /projects/{slug}/webhooks` to accept `payload_format` (default `"json"`).
   - Add `PATCH /projects/{slug}/webhooks/{webhook_id}` to toggle `is_active` and/or update `events`/`payload_format`.
   - Add `POST /projects/{slug}/webhooks/{webhook_id}/test` to send a synchronous `webhook.ping` delivery and return the `WebhookDeliveryView` (`status_code`, `success`, `latency_ms`, `error`).
   - Add `GET /projects/{slug}/webhooks/{webhook_id}/deliveries` to list recent delivery logs (newest first).
   - Add matching `IncubatorClient` methods (`update_webhook`, `test_webhook`, `list_webhook_deliveries`).
5. **CLI Group (`spechatch webhook ...`) & Docs (`cli.py`, `README.md`)**
   - `spechatch webhook add <url> [--events CSV] [--secret STR] [--format json|slack|discord|teams] [--project SLUG]`
   - `spechatch webhook list [--project SLUG] [--json]`
   - `spechatch webhook test <webhook-id> [--project SLUG]`
   - `spechatch webhook toggle <webhook-id> --enable|--disable [--project SLUG]`
   - `spechatch webhook deliveries <webhook-id> [--project SLUG] [--json]`
   - `spechatch webhook delete <webhook-id> [--project SLUG]`
   - Document `spechatch webhook` and new endpoints in `README.md`.

### Out of Scope
- User email addresses and per-user notification preferences (tracked separately in `BS-0004`).
- External message brokers (Redis/Celery/RabbitMQ).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a fresh or existing Incubator database, **WHEN** Alembic upgrades to `head` (`0006_webhook_deliveries`) and downgrades cleanly, **THEN** `project_webhooks.payload_format` and the `webhook_deliveries` table are created and removed without error under both default and custom `SPECHATCH_TABLE_PREFIX`.
- [x] **AC-2:** **GIVEN** an active project webhook with `payload_format` set to `json`, `slack`, `discord`, or `teams`, **WHEN** a matching event is dispatched, **THEN** the outbound HTTP POST body matches the selected preset format, includes `X-Spechatch-Event` and (when secret is set) valid `X-Spechatch-Signature: sha256=<hex>`, and records a `WebhookDelivery` row in the DB.
- [x] **AC-3:** **GIVEN** a project webhook subscribed to `roadmap.upserted`, **WHEN** an unchanged spec is re-upserted with identical `status` and `version`, **THEN** no webhook is dispatched; **WHEN** a new spec is created or its `status` or `version` changes, **THEN** a `roadmap.upserted` webhook is dispatched.
- [x] **AC-4:** **GIVEN** active project webhooks subscribed to lifecycle events (`spec.claimed`, `spec.released`, `spec.approved`, `spec.revised`, `spec.regressed`, `spec.recovered`, `spec.abandoned`), **WHEN** each corresponding Incubator endpoint succeeds, **THEN** matching webhooks are dispatched without blocking the triggering response on endpoint failure.
- [x] **AC-5:** **GIVEN** a webhook endpoint that returns `5xx` transiently before succeeding or exceeds 50 total deliveries, **WHEN** deliveries are executed, **THEN** transient failures are retried up to 2 times and `webhook_deliveries` retains at most the 50 most recent rows per webhook.
- [x] **AC-6:** **GIVEN** a registered webhook, **WHEN** a user invokes `POST /projects/{slug}/webhooks/{id}/test` or `spechatch webhook test <id>`, **THEN** a `webhook.ping` delivery is sent immediately, persisted to `webhook_deliveries`, and its `status_code`, `success`, and `latency_ms` are returned.
- [x] **AC-7:** **GIVEN** invalid or SSRF-risky webhook URLs (e.g. `file:///etc/passwd` or `http://169.254.169.254/latest/meta-data/`), **WHEN** creating a webhook, **THEN** the API rejects the request with HTTP `400`/`422`.
- [x] **AC-8:** **GIVEN** the `spechatch webhook` CLI group (`add`, `list`, `test`, `toggle`, `deliveries`, `delete`) and `README.md`, **WHEN** tested via `pytest`, `ruff`, `mypy`, and `spechatch verify`, **THEN** all CLI commands, API routes, migration tests, and documentation checks pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Empty events list**: `events=[]` or `["*"]` matches all project events (preserving existing behavior).
- **Disabled webhook**: `is_active=False` skips event dispatch, while `webhook test` still allows maintainers to verify connectivity explicitly (or reports disabled status cleanly — we'll allow `webhook test` even when disabled so users can test before enabling!).
- **Missing webhook ID**: `PATCH`, `DELETE`, `POST /test`, and `GET /deliveries` return HTTP `404` when the webhook does not belong to `{slug}`.
- **Secret redaction**: `WebhookView` never exposes raw `secret`, only `has_secret: bool`.

## 5. Clarifications / Open Questions

- All open questions from `BS-0003` were resolved prior to promotion:
  1. `roadmap.upserted` fires only on initial creation or when `status`/`version` changes.
  2. `WebhookDelivery` logs are stored in the Incubator DB (Alembic migration) with a rolling cap of 50 deliveries per webhook.
  3. Payload format presets (`json`, `slack`, `discord`, `teams`) are included in v1.

## Origin

> Promoted from `BS-0003` ([specs/brainstorms/BS-0003-completing-actionable-webhooks-and-cli-management.md](specs/brainstorms/BS-0003-completing-actionable-webhooks-and-cli-management.md)) on 2026-12-01 13:22.
