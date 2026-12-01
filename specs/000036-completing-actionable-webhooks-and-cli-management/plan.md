# 000036 — Technical Plan

## 1. Architecture & Modules

### 1.1 Database Models & Alembic Migration
- **`src/spechatch/incubator/models.py`**:
  - Add `payload_format: str = Field(default="json", max_length=32, nullable=False)` to `ProjectWebhook`.
  - Add `WebhookDelivery(SQLModel, table=True)` (`webhook_deliveries`) registered in `INCUBATOR_TABLE_REGISTRY`.
  - Add Pydantic schemas: `WebhookFormat = Literal["json", "slack", "discord", "teams"]`, `WebhookUpdateRequest`, `WebhookDeliveryView`, and extend `WebhookCreateRequest` / `WebhookView` with `payload_format`.
- **`migrations/versions/0006_webhook_deliveries.py`**:
  - `upgrade()`: `op.add_column(t("project_webhooks"), sa.Column("payload_format", sa.String(32), nullable=False, server_default="json"))` + `op.create_table(t("webhook_deliveries"), ...)` with index on `(webhook_id, delivered_at)`.
  - `downgrade()`: drop `webhook_deliveries` and drop `payload_format` column (using `batch_alter_table` for SQLite compatibility).

### 1.2 Notifier, Payload Presets, Retries & Security (`src/spechatch/incubator/notifier.py`)
- `validate_webhook_url(url: str) -> str`: allow `http`/`https` with non-empty hostname; reject `169.254.169.254` and link-local metadata hosts.
- `format_webhook_payload(event: IncubatorEvent, payload_format: str) -> bytes`:
  - `json`: `event.model_dump_json().encode("utf-8")`
  - `slack`: `{"text": summary}`
  - `discord`: `{"content": summary}`
  - `teams`: `{"text": summary}`
- `deliver_single_webhook(session, hook, event, *, timeout=3.0, max_retries=2, backoff_seconds=0.1) -> WebhookDelivery`:
  - Executes POST with bounded retry on HTTP `5xx` or network/timeout errors, records `WebhookDelivery`, and prunes older rows beyond the latest 50 for `hook.id`.
- `dispatch_webhooks(session, project_id, event, ...)` and `schedule_webhook_dispatch(background_tasks, project_id, event)`:
  - `schedule_webhook_dispatch` runs `dispatch_webhooks` inside a fresh DB `Session(get_db_engine())` via FastAPI `BackgroundTasks` so outbound HTTP calls never block API responses or reuse closed request sessions.

### 1.3 Lifecycle Wiring & REST Endpoints (`routes_coordination.py`, `routes_ledger.py`)
- Wire `schedule_webhook_dispatch(background_tasks, project.id, ev)` into:
  - `routes_coordination.py`: `claim_spec` (`spec.claimed`), `release_claim` (`spec.released`), `record_approval` (`spec.approved`), `open_revision` (`spec.revised`), `ingest_junit` (`spec.regressed` and `spec.recovered`).
  - `routes_ledger.py`: `abandon_spec` (`spec.abandoned`), `upsert_roadmap` (`roadmap.upserted` **only** when `is_new or prev_status != row.status or prev_version != row.version`).
- Add REST routes in `routes_coordination.py`:
  - `PATCH /projects/{slug}/webhooks/{webhook_id}`
  - `POST /projects/{slug}/webhooks/{webhook_id}/test`
  - `GET /projects/{slug}/webhooks/{webhook_id}/deliveries`

### 1.4 Client, CLI & Docs (`client.py`, `cli.py`, `README.md`)
- Extend `IncubatorClient` with `payload_format` on `create_webhook`, plus `update_webhook`, `test_webhook`, and `list_webhook_deliveries`.
- Add `spechatch webhook` subparser (`add`, `list`, `test`, `toggle`, `deliveries`, `delete`) in `cli.py`.
- Document `spechatch webhook` and new REST endpoints in `README.md`.

## 2. Data Contracts & Dependencies

- **Zero new runtime dependencies** (stdlib `urllib.request`, `hmac`, `hashlib`, `time`, `ipaddress`, FastAPI `BackgroundTasks`, SQLModel/Alembic).
- **Backward compatibility**: existing `POST /webhooks` payloads without `payload_format` default cleanly to `"json"`.

## 3. Test Strategy

- `tests/test_incubator_migrations.py`: verify `0006` upgrade/downgrade creates/removes `webhook_deliveries` and `payload_format` under default and custom prefixes.
- `tests/test_junit_ingest_and_webhooks.py`:
  - Payload presets (`json`, `slack`, `discord`, `teams`) + HMAC-SHA256 verification.
  - Full lifecycle dispatch (`spec.claimed`, `spec.released`, `spec.approved`, `spec.revised`, `spec.abandoned`, `spec.recovered`, and conditional `roadmap.upserted`).
  - Retry on transient `5xx` + 50-row rolling retention cap in `webhook_deliveries`.
  - SSRF URL rejection (`file://`, `169.254.169.254`).
  - `PATCH /webhooks/{id}`, `POST /webhooks/{id}/test` (`webhook.ping`), `GET /webhooks/{id}/deliveries`.
  - CLI `spechatch webhook add|list|test|toggle|deliveries|delete`.
