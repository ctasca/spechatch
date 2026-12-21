---
id: '000117'
kind: spec
title: Webhook Notifications for External Spec Linking (spec.linked and spec.unlinked)
status: done
version: '0.106.0'
epic_id: E-0008
depends_on:
  - '000116'
created: 2026-12-21 13:35
updated: '2026-12-21 13:35'
files:
  - src/spechatch/incubator/routes_links.py
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/incubator/notifier.py
  - docs/webhooks-and-notifications.md
scope:
  - src/spechatch/incubator/routes_links.py
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/incubator/notifier.py
  - docs/webhooks-and-notifications.md
tests:
  required: true
  paths:
    - tests/test_spec_link_webhooks.py
    - tests/test_junit_ingest_and_webhooks.py
---

# 000117 — Webhook Notifications for External Spec Linking (`spec.linked` and `spec.unlinked`)

## 1. Intent & Problem

Child Spec 3 (final child spec) of approved Epic **E-0008** (depends on `000116`). When developers link or unlink external tracker tickets, PRs, GitHub Projects, or docs on a shared Incubator project, teammates in Slack, Discord, Microsoft Teams, or custom automation pipelines should be notified automatically if they subscribe to `spec.linked`, `spec.unlinked`, or wildcard `*` webhooks — while webhooks subscribed only to unrelated events (e.g., `spec.regressed`) are skipped cleanly.

## 2. Scope & Non-Goals

### In Scope
- **Webhook Events (`spec.linked` & `spec.unlinked`):**
  - Emit `spec.linked` via `get_event_bus().publish(...)` + `schedule_webhook_dispatch(...)` when a link is newly attached or updated via `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` (or added during `reconcile_spec_links()` in `POST /roadmap` / `POST /roadmap/bulk`).
  - Emit `spec.unlinked` when a link is removed via `DELETE /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links/{link_id}` (or removed during `reconcile_spec_links()` in `POST /roadmap` / `POST /roadmap/bulk`).
  - Event payload `data` includes: `link_id`, `provider`, `kind`, `ref`, `url`, `relation`, `link_title`, `title` (spec title from `SpecLedgerRow` when available, falling back to `link_title` or `ref`).
- **Rich Multi-Format Rendering (`src/spechatch/incubator/notifier.py`):**
  - Support `json`, `slack`, `discord`, `teams` (Adaptive Card `FactSet` with Provider, Ref, Relation, Link URL, Actor), and custom payload templates (`{{provider}}`, `{{ref}}`, `{{url}}`, `{{relation}}`).
  - HMAC-SHA256 signing (`X-SpecHatch-Signature`) and `WebhookDelivery` audit logging reuse the existing Incubator dispatcher.
- **Documentation:**
  - Document `spec.linked` and `spec.unlinked` events, payload fields, and subscription examples in `docs/webhooks-and-notifications.md`.

### Out of Scope
- Inbound webhooks from Jira, GitHub, or Linear back into SpecHatch.
- Outbound direct API comments on Jira/GitHub tickets (webhooks only).
- Adding new database tables or changing the `11`/`5` MCP tool surface.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** an Incubator project with webhooks subscribed to `["spec.linked"]`, `["*"]`, and `["spec.regressed"]`, **WHEN** a developer links an external reference via `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` (or `spechatch link add --remote`), **THEN** the `spec.linked` and `*` webhooks receive HMAC-SHA256 signed deliveries containing `spec_id`, `provider`, `ref`, `url`, `relation`, and `actor`, while the `spec.regressed`-only webhook is skipped.
- [x] **AC-2:** **GIVEN** an Incubator project with a webhook subscribed to `["spec.unlinked"]` (or `["*"]`), **WHEN** a developer removes a link via `DELETE /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links/{link_id}` (or `spechatch link remove --remote`), **THEN** the subscribed webhook receives an HMAC-SHA256 signed `spec.unlinked` delivery with link metadata and actor, and a `WebhookDelivery` audit row is recorded.
- [x] **AC-3:** **GIVEN** webhooks configured with `format` in `{"json", "slack", "discord", "teams"}`, **WHEN** `spec.linked` or `spec.unlinked` is dispatched, **THEN** each formatter renders valid payloads including `provider`, `ref`, clickable `url`, `relation`, `spec_id`, and `actor`.
- [x] **AC-4:** **GIVEN** local specs synced via `POST /api/spechatch/v1/projects/{slug}/roadmap/bulk`, **WHEN** a new link is added or an existing link is removed during reconciliation, **THEN** corresponding `spec.linked` / `spec.unlinked` webhook events are dispatched (and unchanged links emit zero duplicate events).
- [x] **AC-5:** **GIVEN** updated `docs/webhooks-and-notifications.md` and `tests/test_spec_link_webhooks.py`, **WHEN** `spechatch_test_run(remote=True)`, `spechatch verify`, and `make check` run, **THEN** all checks pass with zero regressions.

## 4. Edge Cases, Empty States & Error Handling

- **Idempotent re-POST with identical fields:** Does NOT emit a duplicate `spec.linked` webhook event when nothing changed on the link row.
- **Link attached before spec exists in `spec_ledger`:** Gracefully falls back to link `title` or `ref` when `SpecLedgerRow` is absent, without failing dispatch.
- **Unreachable webhook endpoint:** Existing retry/error logging in `notifier.py` records the failure in `WebhookDelivery` without failing the HTTP `POST`/`DELETE` link request.

## 5. Clarifications / Open Questions

- None — event names, wildcard `*` semantics, and 4-format delivery requirements were approved in Epic `E-0008`.
