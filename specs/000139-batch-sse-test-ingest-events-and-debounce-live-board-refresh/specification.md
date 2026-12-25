---
id: 000139
kind: spec
title: Batch SSE Test Ingest Events and Debounce Live Board Refreshes
status: done
version: 0.127.0
created: 2026-12-25 09:28
updated: '2026-12-25 09:39'
tests:
  required: true
  paths:
    - tests/test_junit_ingest_and_webhooks.py
    - tests/test_board_ui_and_cli.py
    - tests/test_concurrent_mcp_incubator_simulation.py
---

# 000139 — Batch SSE Test Ingest Events and Debounce Live Board Refreshes

## 1. Intent & Problem

When `POST /api/spechatch/v1/projects/{slug}/tests/ingest` ingests a test run that regresses or recovers many specs at once (e.g., a shared test file linked to 45+ specs), the Incubator currently:
1. Publishes one individual `spec.regressed` / `spec.recovered` SSE event per spec to `ProjectEventBus` (even though webhook dispatches are already batched via `batch_webhook_events()`), flooding connected SSE subscribers and evicting unrelated recent project events from the 50-event replay ring buffer (`ProjectEventBus(history_limit=50)`).
2. Triggers an unthrottled storm of redundant `GET /api/spechatch/v1/projects/{slug}/board/data` requests from every open Live Spec Board tab (`board.js`), because each SSE event listener invokes `fetchBoardData(sid)` immediately with no debouncing or in-flight coalescing.

Combining server-side SSE batching in `POST /tests/ingest` with client-side refresh debouncing and in-flight coalescing in `board.js` eliminates both the redundant `GET /board/data` storm (across all event burst sources) and SSE replay buffer eviction during bulk test runs.

## 2. Scope & Non-Goals

### In Scope
- **Server-side SSE batching (`src/spechatch/incubator/routes_coordination.py`):**
  - Collapse bursts of `spec.regressed` / `spec.recovered` events in `POST /tests/ingest` using `batch_webhook_events(..., threshold=get_settings().webhook_batch_threshold)` **before** publishing to `ProjectEventBus` (and after `session.commit()`, preserving `HF-0027` commit-before-publish ordering).
  - When `count <= threshold` or `threshold <= 0`, publish individual per-spec SSE events identically to current behavior.
  - When `count > threshold`, publish one batched digest event per event type (`spec.regressed` and/or `spec.recovered`) with `spec_id=None` and `data={"batched": True, "count": N, "spec_ids": [...], ...}` — matching the existing webhook digest contract.
- **Client-side SSE refresh debounce & in-flight coalescing (`src/spechatch/incubator/static/board.js`):**
  - Add `scheduleBoardRefresh(specIds)` that queues incoming `spec_id`s (from both single `parsed.spec_id` and batched `parsed.data.spec_ids` payloads) into a pending pulse set and debounces `fetchBoardData()` (`150ms` window).
  - Coalesce concurrent refreshes with an in-flight guard so at most one trailing `fetchBoardData()` runs if additional SSE events arrive while a request is already in flight.
  - Pulse all collected `spec_id`s when the coalesced refresh completes.
- **Automated & Concurrency Tests (`DEC-0001`):**
  - Verify server-side SSE batching, replay-buffer preservation, and threshold `<= 0` bypass in `tests/test_junit_ingest_and_webhooks.py`.
  - Verify `board.js` debounce/coalescing and `data.spec_ids` batch pulse support in `tests/test_board_ui_and_cli.py`.
  - Add multi-developer concurrent bulk `POST /tests/ingest` SSE batching coverage in `tests/test_concurrent_mcp_incubator_simulation.py` per `DEC-0001`.

### Out of Scope
- Adding new environment variables (reuses existing `SPECHATCH_WEBHOOK_BATCH_THRESHOLD` via `get_settings().webhook_batch_threshold`).
- Adding new HTTP endpoints or changing the `GET /board/data` response schema.
- Changing `ProjectEventBus` history limit or introducing external message brokers.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project with more than `webhook_batch_threshold` specs regressing or recovering in a single `POST /api/spechatch/v1/projects/{slug}/tests/ingest` call, **WHEN** the request succeeds, **THEN** `ProjectEventBus` receives a single batched `spec.regressed` (and/or `spec.recovered`) SSE event per type with `spec_id=None`, `data.batched == True`, `data.count == N`, and `data.spec_ids` containing all affected spec IDs, published strictly after `session.commit()`, preserving prior unrelated events in the 50-event replay buffer.
- [x] **AC-2:** **GIVEN** a `POST /tests/ingest` call where `<= webhook_batch_threshold` specs change health or `SPECHATCH_WEBHOOK_BATCH_THRESHOLD=0`, **WHEN** the request succeeds, **THEN** `ProjectEventBus` receives individual per-spec `spec.regressed` / `spec.recovered` SSE events with `spec_id` populated, preserving existing single-spec behavior and `HF-0027` post-commit ordering.
- [x] **AC-3:** **GIVEN** the Live Spec Board (`board.js`) connected to the project SSE stream, **WHEN** a burst of SSE refresh events arrives (individual or batched with `data.spec_ids`), **THEN** `board.js` debounces and coalesces `GET /board/data` requests (never running overlapping duplicate fetches and executing at most one trailing refresh if new events arrive mid-flight) while pulsing every affected `spec_id` collected during the window.
- [x] **AC-4:** **GIVEN** concurrent multi-developer bulk `POST /tests/ingest` requests executed under `tests/test_concurrent_mcp_incubator_simulation.py` (`DEC-0001`), **WHEN** multiple developers ingest bulk regression and recovery payloads simultaneously, **THEN** all requests succeed without errors, `ProjectEventBus` emits batched digest events without overflowing the replay buffer with per-spec duplicates, and committed spec health remains consistent.

## 4. Edge Cases, Empty States & Error Handling

- **Mixed regression + recovery in one ingest:** If 5 specs regress and 4 specs recover in the same `POST /tests/ingest` payload (with `threshold=3`), `batch_webhook_events()` produces 2 batched SSE events (one `spec.regressed` and one `spec.recovered`) — never conflating the two types.
- **Mixed above-threshold and below-threshold in one ingest:** If 5 specs regress and 2 recover (with `threshold=3`), `ProjectEventBus` receives 1 batched `spec.regressed` event and 2 individual `spec.recovered` events.
- **Malformed SSE JSON or missing `data.spec_ids`:** `board.js` safely ignores parse errors and still schedules a coalesced `fetchBoardData()` refresh without throwing.
- **Network error during in-flight fetch:** `fetchBoardData()` resets the in-flight guard in a `finally` block so subsequent SSE events are never permanently stuck.

## 5. Clarifications / Open Questions

- None. All requirements reuse existing `IncubatorEvent` and `batch_webhook_events` contracts cleanly.
