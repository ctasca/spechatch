# 000128 — Atomic Tasks

- [x] **T1 — Add `.github/workflows/scorecard.yml`:** Author the SHA-pinned OpenSSF Scorecard workflow with `persist-credentials: false`, `publish_results: true`, least-privilege permissions, and SARIF upload.
- [x] **T2 — Extend `tests/test_supply_chain_and_governance.py`:** Require `scorecard.yml` in the SHA-pin audit and verify triggers, `publish_results: true`, `persist-credentials: false`, permissions, and SARIF upload.
- [x] **T3 — Verify security audit, lint, typecheck, and full test suite:** Run `spechatch_security(mode="audit")`, `make lint`, `make typecheck`, and `spechatch_test_run(remote=True)`.
