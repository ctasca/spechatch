# 000137 — Technical Plan

## 1. Architecture & Modules

- **`tests/test_concurrent_mcp_incubator_simulation.py`:**
  - Add `error_signature: "Simulated concurrency signature"` to `dev-1`'s `LL-0001` lesson, add a temporary failing runner/test check in `dev-1` verifying `matched_lessons` contains `LL-0001`, then run the passing test runner so final health is green.
  - Wire `depends_on: [shared_spec_id]` on `dev-5`'s allocated spec (via `spechatch_new_spec(depends_on=[shared_spec_id])`), have `dev-5` call `spechatch_spec_lifecycle(action="revise", spec_id=shared_spec_id, summary="Concurrent upstream contract update", no_local_delta=True)`, and assert `"spec.needs_revalidation"` is in `watcher_result.sse_events`.
  - In every dev worker, call `spechatch_verify(mode="verify", spec_id=spec_id, check_roadmap=False)` and `spechatch_context(spec_id=spec_id, remote=False)`, asserting `repair_loop["verdict"] == "accepted"` and `repair_loop["needs_human"] is False`.
- **`specs/decisions/DEC-0001-*.md`:**
  - Create via `uv run spechatch decisions add` (`auto_sync` enabled -> syncs to Incubator Postgres and publishes `decision.created` SSE to Live Spec Board).

## 2. Data Contracts & Dependencies

- **New dependencies:** None.
- **Production code changes:** None.

## 3. Test Strategy

- `tests/test_concurrent_mcp_incubator_simulation.py`: Full 5-dev simulation verified via `spechatch_test_run(remote=True)`.
