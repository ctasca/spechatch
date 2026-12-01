# 000038 — Atomic Tasks

- [x] **T1 — Model & Alembic migration `0007_webhook_templates`:** Add `payload_template` to `ProjectWebhook` and Pydantic schemas in `models.py`, and author `migrations/versions/0007_webhook_templates.py`.
- [x] **T2 — Rich event metadata & template renderer:** Enrich `IncubatorEvent.data` in `routes_ledger.py` and `routes_coordination.py`; upgrade Teams Adaptive Card (`FactSet`) / Slack / Discord defaults and add safe `{{token}}` JSON + text template rendering & validation in `notifier.py`.
- [x] **T3 — REST routes, Client, CLI & Docs:** Wire `payload_template` / `clear_template` into `routes_coordination.py`, `client.py`, `cli.py` (`webhook add --template`, `webhook update`), `manpage.py`, and `README.md`.
- [x] **T4 — Tests & verification:** Extend `tests/test_incubator_migrations.py` and `tests/test_junit_ingest_and_webhooks.py`; run `make format`, `make test`, `make typecheck`, and `spechatch verify`.
