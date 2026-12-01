---
id: BS-0003
kind: brainstorm
title: Completing Actionable Webhooks and CLI Management
status: done
authors:
- ctasca
created: 2026-12-01 12:24
updated: 2026-12-01 13:22
tests:
  required: false
promoted_to: '000036'
---
# BS-0003 — Completing Actionable Webhooks and CLI Management

## 1. Problem

The Incubator already includes the core webhook foundation (`ProjectWebhook` model in `src/spechatch/incubator/models.py`, HMAC-SHA256 signing and event filtering in `src/spechatch/incubator/notifier.py`, REST CRUD routes `/api/spechatch/v1/projects/{slug}/webhooks` in `routes_coordination.py`, and `IncubatorClient` methods), **but three major gaps remain**:

1. **Only `spec.regressed` dispatches webhooks**: `dispatch_webhooks()` is currently invoked only during JUnit regression ingest (`routes_coordination.py:684`). Other lifecycle events (`spec.claimed`, `spec.released`, `spec.approved`, `spec.revised`, `spec.recovered`, `spec.abandoned`, `epic.unblocked`, `roadmap.upserted`) do not trigger webhooks.
2. **No CLI management commands**: There is no `spechatch webhook` CLI group — users must call the REST API directly to register, inspect, toggle, test, or delete webhooks.
3. **Synchronous, fire-and-forget delivery**: Webhook POSTs run inline during request handling with no `BackgroundTasks` isolation, no delivery audit log, no retry on transient `5xx`/timeouts, and no synthetic `webhook.ping` test command.

---

## 2. Options Considered

1. **Option A — Minimal Wiring Only (Dispatch + CLI CRUD)**
   - Wire `dispatch_webhooks()` into all lifecycle routes and add `spechatch webhook add|list|delete`.
   - *Pros*: Very small diff, zero DB migrations.
   - *Cons*: Slow webhook targets still block CLI/API requests; hard to debug failed deliveries without `webhook test` or a delivery log.

2. **Option B — Full Actionable Webhooks Pipeline (Recommended)**
   - **Event Coverage**: Subscribe `dispatch_webhooks()` to all lifecycle events (`spec.claimed`, `spec.released`, `spec.approved`, `spec.revised`, `spec.regressed`, `spec.recovered`, `spec.abandoned`, `epic.unblocked`, `roadmap.upserted`) via a single dispatch helper.
   - **CLI Group (`spechatch webhook`)**:
     - `spechatch webhook add <url> --events <csv> [--secret ...] [--format json|slack|discord|teams]`
     - `spechatch webhook list` (shows active status, events, masked secret indicator)
     - `spechatch webhook test <webhook-id>` (fires a signed `webhook.ping` event and prints HTTP status + latency)
     - `spechatch webhook toggle <webhook-id> --enable|--disable`
     - `spechatch webhook delete <webhook-id>`
   - **Non-Blocking Delivery & Diagnostics**:
     - Dispatch outbound HTTP POSTs via FastAPI `BackgroundTasks` with bounded retry (e.g., 2 retries with backoff on `5xx`/timeout) so slow endpoints never stall CLI or MCP calls.
     - Optional `WebhookDelivery` audit table (`status_code`, `latency_ms`, `error`, `delivered_at`) exposed via `GET /projects/{slug}/webhooks/{id}/deliveries`.
   - **Optional Payload Adapters**:
     - Default to the standard signed JSON envelope (`X-Spechatch-Event`, `X-Spechatch-Signature-256: sha256=<hex>`), with optional `slack` / `discord` / `teams` payload formatting so teams can paste incoming webhook URLs directly without middleware.
   - **Security Guardrails**:
     - Require HTTPS in production (permit `http://localhost` / `http://127.0.0.1` for local development) and guard against SSRF to link-local/metadata IPs (`169.254.169.254`).

3. **Option C — External Queue Worker (Celery / Redis)**
   - Offload webhook delivery to a dedicated background worker process.
   - *Pros*: Full durable queuing at high scale.
   - *Cons*: Breaks `spechatch`'s zero-broker single-process architecture (explicitly a non-goal in the blueprint).

---

## 3. Recommendation

Pursue **Option B (Full Actionable Webhooks Pipeline)** in a single-process FastAPI architecture using `BackgroundTasks`, keeping zero external broker dependencies. Start with event wiring + `spechatch webhook` CLI + `webhook.ping` test endpoint, and add payload adapters (`slack`/`discord`/`teams`) and delivery logs cleanly.

---

## 4. Open Questions

- ~~Should `roadmap.upserted` only fire webhooks when `status` or `version` actually changes (to avoid noisy sync loops)?~~ **Decided:** Yes — only fire `roadmap.upserted` webhooks on initial spec creation or when `status` or `version` actually changes.
- ~~Should `WebhookDelivery` logs be stored in the Incubator DB (requiring an Alembic migration) with a rolling retention cap (e.g., last 50 deliveries per webhook), or kept in-memory/structured logs first?~~ **Decided:** Store `WebhookDelivery` logs in the Incubator DB (via Alembic migration) with a rolling retention cap (e.g., last 50 deliveries per webhook).
- ~~Should payload format presets (`slack`, `discord`, `teams`) be included in v1 of this spec or deferred to a follow-up?~~ **Decided:** Yes — include `json` (default), `slack`, `discord`, and `teams` payload format presets in v1.

> Promoted to `000036` ([specs/000036-completing-actionable-webhooks-and-cli-management/specification.md](specs/000036-completing-actionable-webhooks-and-cli-management/specification.md)) on 2026-12-01 13:22.
