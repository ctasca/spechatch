# 000010 — Technical Plan

## 1. Architecture & Modules

- **`migrations/versions/0004_health_and_webhooks.py`** *(new)*:
  - Adds `health`, `last_regression_commit`, `last_regression_branch`, `last_regression_test` to `<prefix>spec_ledger` via `batch_alter_table`.
  - Creates `<prefix>project_webhooks` table indexed on `project_id`.
- **`src/spechatch/junit.py`** *(new)*:
  - `JUnitCase`, `SpecAttribution`, `JUnitParseError`.
  - `parse_junit_files(paths: list[Path]) -> list[JUnitCase]` and `attribute_cases_to_specs(cases, specs) -> list[SpecAttribution]`.
- **`src/spechatch/incubator/notifier.py`** *(new)*:
  - `sign_webhook_payload(secret: str, body: bytes) -> str` (`sha256=<hmac>`).
  - `dispatch_webhooks(session, project_id, event: IncubatorEvent) -> int`: filters active `ProjectWebhook` rows by `events_json` and sends HTTP POST via `urllib.request` with `timeout=3.0` (swallowing network errors safely).
- **`src/spechatch/incubator/models.py`**:
  - Add `health` and `last_regression_*` columns to `SpecLedgerRow` & `RoadmapRowView`.
  - Add `ProjectWebhook` SQLModel table (registered in `_PREFIXED_MODELS`) + `WebhookCreateRequest`, `WebhookView`, `IngestSpecResult`, `IngestTestsRequest`, `IngestTestsResponse`.
  - Add `regressed_specs: list[RoadmapRowView]` to `ContextResponse`.
- **`src/spechatch/incubator/routes_coordination.py`**:
  - Add `POST /tests/ingest`, `POST/GET/DELETE /webhooks`, and populate `regressed_specs` in `GET /context`.
- **`src/spechatch/client.py` & `src/spechatch/cli.py`**:
  - Add `IncubatorClient.ingest_tests(...)`, `create_webhook(...)`, `list_webhooks(...)`, `delete_webhook(...)`.
  - Extend `spechatch test` to dispatch `spechatch test ingest --junit <paths...> [--commit] [--branch] [--remote]` while keeping `spechatch test [spec_id] [--run-linked]` 100% backward compatible.

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies (stdlib `hmac`, `hashlib`, `xml.etree.ElementTree`, `urllib.request`, `glob`).

## 3. Test Strategy

- `tests/test_incubator_migrations.py`: Verify `0004_health_and_webhooks` upgrade and downgrade to `0003_coordination_and_events`.
- `tests/test_junit_ingest_and_webhooks.py`:
  - JUnit XML parsing & attribution to linked specs (passing + failing cases).
  - `spechatch test ingest --junit ... --commit ... --branch ... --remote` marks regressed spec `health="regressed"`, records commit/branch/test, surfaces it in `GET /context`, and emits `spec.regressed` SSE event.
  - Webhook registration (`POST /webhooks`), masked listing (`GET /webhooks`), filtered HMAC-SHA256 dispatch (`X-Spechatch-Signature` verified), non-matching event skip, and deletion (`DELETE /webhooks/{id}`).
