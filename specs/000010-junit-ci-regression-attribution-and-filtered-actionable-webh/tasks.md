# 000010 — Atomic Tasks

- [x] **T1 — Migration `0004` & SQLModel/Pydantic Schemas:** Add `migrations/versions/0004_health_and_webhooks.py` and update `src/spechatch/incubator/models.py`.
- [x] **T2 — JUnit Parser & Webhook Notifier:** Implement `src/spechatch/junit.py` and `src/spechatch/incubator/notifier.py`.
- [x] **T3 — Incubator Routes, Client & CLI:** Add `/tests/ingest`, `/webhooks`, `regressed_specs` in `/context`, `client.py` methods, and `spechatch test ingest` CLI support.
- [x] **T4 — Tests & Verification:** Add `tests/test_junit_ingest_and_webhooks.py`, expand migration tests, verify `make check` & `spechatch verify`, and close out `E-0002`.
