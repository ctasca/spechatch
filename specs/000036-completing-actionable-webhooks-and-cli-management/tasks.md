# 000036 — Atomic Tasks

- [x] **T1 — Models & Alembic migration `0006`:** Add `payload_format` to `ProjectWebhook`, add `WebhookDelivery` model and Pydantic views in `models.py`, and author `migrations/versions/0006_webhook_deliveries.py`.
- [x] **T2 — Notifier presets, retries, delivery log & SSRF validation:** Enhance `src/spechatch/incubator/notifier.py` with `validate_webhook_url`, `format_webhook_payload` (`json`/`slack`/`discord`/`teams`), bounded retries, DB delivery logging + 50-row retention cap, and `schedule_webhook_dispatch`.
- [x] **T3 — Lifecycle dispatch & new REST endpoints:** Wire `schedule_webhook_dispatch` into `routes_coordination.py` and `routes_ledger.py` (with conditional `roadmap.upserted` and `spec.recovered`), and add `PATCH /webhooks/{id}`, `POST /webhooks/{id}/test`, and `GET /webhooks/{id}/deliveries`.
- [x] **T4 — Client, `spechatch webhook` CLI & README:** Add client methods in `client.py`, wire `spechatch webhook add|list|test|toggle|deliveries|delete` in `cli.py`, and update `README.md`.
- [x] **T5 — Tests & verification:** Extend `tests/test_incubator_migrations.py` and `tests/test_junit_ingest_and_webhooks.py`; run `make format`, `make test`, `make typecheck`, and `spechatch verify`.
