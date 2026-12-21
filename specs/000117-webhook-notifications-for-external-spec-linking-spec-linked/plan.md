# 000117 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/incubator/routes_links.py`**:
  - Inject `background_tasks: BackgroundTasks` into `upsert_spec_link()` and `delete_spec_link()`.
  - Add helper `_publish_link_event(session, background_tasks, project, *, event_name, row, actor)` that looks up optional `SpecLedgerRow.title`, publishes `IncubatorEvent(event=event_name, ...)` to `get_event_bus()`, and calls `schedule_webhook_dispatch(...)`.
  - Extend `reconcile_spec_links(...)` to return `(added_or_updated_rows, removed_rows)` so `routes_ledger.py` (`upsert_roadmap` & `bulk_upsert_roadmap`) emits `spec.linked` / `spec.unlinked` events only for genuinely added/updated/removed links.
- **`src/spechatch/incubator/routes_ledger.py`**:
  - Dispatch `spec.linked` / `spec.unlinked` webhook events for links added or removed during `POST /roadmap` and `POST /roadmap/bulk`.
- **`src/spechatch/incubator/notifier.py`**:
  - Add `provider`, `ref`, `url`, `relation` tokens to `_build_template_context()`.
  - Enhance `_format_human_summary()` and `_build_teams_adaptive_card()` to render clickable link details (`provider`, `ref`, `url`, `relation`) cleanly for `spec.linked` and `spec.unlinked` across `slack`, `discord`, `teams`, and `json`.
- **`docs/webhooks-and-notifications.md`**:
  - Add `spec.linked` and `spec.unlinked` to the supported webhook events table and examples.

## 2. Data Contracts & Dependencies

- **Zero new dependencies** and **zero DB migrations** (reuses existing `project_webhooks` and `webhook_deliveries` tables).
- **Event Payload (`spec.linked` / `spec.unlinked`):**
  ```json
  {
    "event": "spec.linked",
    "project": "acme",
    "spec_id": "000042",
    "actor": "dev1",
    "data": {
      "link_id": "lnk_...",
      "provider": "jira",
      "kind": "issue",
      "ref": "PROJ-123",
      "url": "https://acme.atlassian.net/browse/PROJ-123",
      "relation": "implements",
      "link_title": "Add OAuth",
      "title": "OAuth Login"
    }
  }
  ```

## 3. Test Strategy

- `tests/test_spec_link_webhooks.py`: FastAPI `TestClient` + captured webhook delivery tests covering:
  - `spec.linked` on `POST .../specs/{id}/links` (and no duplicate event on idempotent no-op re-POST).
  - `spec.unlinked` on `DELETE .../specs/{id}/links/{link_id}`.
  - Event filter routing: `["spec.linked"]`, `["spec.unlinked"]`, wildcard `["*"]`, and skipping `["spec.regressed"]`.
  - HMAC-SHA256 `X-SpecHatch-Signature` verification + `WebhookDelivery` DB audit rows.
  - All 4 formats (`json`, `slack`, `discord`, `teams`) containing `provider`, `ref`, `url`, `relation`, `spec_id`, and `actor`.
  - `POST /roadmap/bulk` link reconciliation emitting `spec.linked` / `spec.unlinked`.
