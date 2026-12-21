# 000117 — Atomic Tasks

- [x] **T1 — Enhance webhook formatter for `spec.linked` / `spec.unlinked`:** Add `provider`/`ref`/`url`/`relation` template tokens and rich `slack`/`discord`/`teams`/`json` formatting in `src/spechatch/incubator/notifier.py`.
- [x] **T2 — Dispatch `spec.linked` & `spec.unlinked` events:** Emit events + `schedule_webhook_dispatch` in `src/spechatch/incubator/routes_links.py` and during roadmap reconciliation in `src/spechatch/incubator/routes_ledger.py`.
- [x] **T3 — Document events:** Add `spec.linked` and `spec.unlinked` to `docs/webhooks-and-notifications.md`.
- [x] **T4 — Tests & verification:** Add `tests/test_spec_link_webhooks.py`, run `spechatch_test_run(remote=True)`, `spechatch verify`, and user-confirmed `make check`.
