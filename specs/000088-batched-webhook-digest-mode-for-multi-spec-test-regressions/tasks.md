# 000088 — Atomic Tasks

- [x] **T1 — Add `SPECHATCH_WEBHOOK_BATCH_THRESHOLD` setting (`src/spechatch/settings.py`, `.env.example`, `README.md`):** Add typed `webhook_batch_threshold` (`int >= 0`, default `3`) and sync docs.
- [x] **T2 — Implement `batch_webhook_events()` and digest formatters (`src/spechatch/incubator/notifier.py`):** Collapse `> threshold` `spec.regressed` / `spec.recovered` bursts and render digest payloads for JSON, Slack, Discord, Teams, and templates.
- [x] **T3 — Wire batching into JUnit ingest (`src/spechatch/incubator/routes_coordination.py`):** Apply `batch_webhook_events()` using `get_settings().webhook_batch_threshold` before `schedule_webhook_dispatch()`.
- [x] **T4 — Add regression tests (`tests/test_junit_ingest_and_webhooks.py`, `tests/test_settings.py`):** Cover threshold boundaries, `threshold=0`, mixed events, and all 4 webhook formats.
- [x] **T5 — Finalize, verify & sync Incubator:** Mark `000088` `done`, bump `0.79.1` → `0.80.0`, run MCP `spechatch_roadmap_sync` & `spechatch_test_run`, run `make check` and `spechatch verify`, and merge into local `develop` with `(spec 000088, v0.80.0)` / `(v0.80.0)`.
