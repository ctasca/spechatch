# 000137 — Atomic Tasks

- [x] **T1 — Record `DEC-0001` via `spechatch decisions add` and verify Incubator + Live Board sync:** Persist the concurrency simulation governance decision across `src/spechatch/incubator/**` and `src/spechatch/mcp_server.py`.
- [x] **T2 — Extend `tests/test_concurrent_mcp_incubator_simulation.py` for `000133`, `000135`, and `000136`:** Cover `matched_lessons`, `revise` → `spec.needs_revalidation` SSE, and `repair_loop` telemetry.
- [x] **T3 — Run quality gates & verify `000137`:** Run `make format`, `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)`.
