# 000139 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/incubator/routes_coordination.py` (`ingest_test_results`):**
  - Construct `IncubatorEvent` objects from `pending_events` (after `session.commit()`).
  - Run `batched_events = batch_webhook_events(raw_events, threshold=get_settings().webhook_batch_threshold)`.
  - Publish each event in `batched_events` via `get_event_bus().publish(event=ev.event, project_slug=ev.project_slug, spec_id=ev.spec_id, actor=ev.actor, next_action=ev.next_action, data=ev.data)` and schedule webhook dispatches from those published events.
- **`src/spechatch/incubator/static/board.js`:**
  - Add module-level coalescing state (`refreshTimer`, `refreshInFlight`, `refreshQueued`, `pendingPulseIds`, `REFRESH_DEBOUNCE_MS = 150`).
  - Add `scheduleBoardRefresh(specIds)` called by SSE event listeners, extracting both `parsed.spec_id` and `parsed.data.spec_ids` (when `Array.isArray`).
  - Update `fetchBoardData(pulseSpecIds)` to accept a single ID, iterable/array of IDs, or `null`; guard concurrency with `refreshInFlight` inside `try / finally`; and trigger one trailing refresh if `refreshQueued` became `true` during the in-flight fetch.

## 2. Data Contracts & Dependencies

- Reuses `IncubatorEvent` and `batch_webhook_events()` in `src/spechatch/incubator/notifier.py` and `get_settings().webhook_batch_threshold` (`SPECHATCH_WEBHOOK_BATCH_THRESHOLD`, default `3`).
- No new dependencies, config fields, env vars, or HTTP endpoints.

## 3. Test Strategy

- **`tests/test_junit_ingest_and_webhooks.py`:**
  - Test that `POST /tests/ingest` with `> threshold` regressions/recoveries publishes 1 batched SSE event per type on `get_event_bus().recent(slug)` with `data.batched == True` and `data.spec_ids`, while preserving earlier events in the 50-event replay buffer.
  - Test that `<= threshold` and `threshold=0` still publish individual per-spec SSE events and preserve `HF-0027` commit-before-publish ordering.
- **`tests/test_board_ui_and_cli.py`:**
  - Assert `board.js` contains `scheduleBoardRefresh`, `refreshInFlight`, `refreshQueued`, `pendingPulseIds`, `REFRESH_DEBOUNCE_MS`, and `spec_ids` handling.
- **`tests/test_concurrent_mcp_incubator_simulation.py` (`DEC-0001`):**
  - Add a concurrent multi-developer bulk `POST /tests/ingest` simulation verifying batched SSE emission, replay buffer preservation, and final committed health under contention.
