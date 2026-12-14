---
id: 000088
kind: spec
title: Batched Webhook Digest Mode for Multi-Spec Test Regressions and Recoveries
status: done
version: 0.80.0
created: 2026-12-14 15:00
updated: 2026-12-14 15:01
tests:
  required: true
  paths:
    - tests/test_junit_ingest_and_webhooks.py
    - tests/test_settings.py
promoted_from: NTH-0001
---

# 000088 — Batched Webhook Digest Mode for Multi-Spec Test Regressions and Recoveries

## 1. Intent & Problem

When a single CI JUnit ingest (`POST /api/v1/projects/{slug}/tests/ingest`) causes a shared test file (such as `tests/test_readme_docs.py` or `tests/test_agents_sync.py`) to fail or recover across many specs at once, the Incubator currently dispatches one individual `spec.regressed` or `spec.recovered` webhook per spec. This floods Slack, Discord, and Microsoft Teams channels with 10–20 consecutive cards and risks hitting third-party webhook rate limits.

This spec adds a configurable **batched webhook digest mode** (`SPECHATCH_WEBHOOK_BATCH_THRESHOLD`, default `3`) that preserves existing per-spec webhooks for normal small transitions (`<= N`) while collapsing larger multi-spec bursts (`> N`) within a single test ingest into one structured digest notification per event type (`spec.regressed` / `spec.recovered`) across Slack, Discord, Teams Adaptive Cards, and raw JSON.

## 2. Scope & Non-Goals

### In Scope
1. **Typed configuration (`src/spechatch/settings.py`, `.env.example`, `README.md`)**:
   - Add `webhook_batch_threshold: int = Field(default=3, ge=0)` to `SpechatchSettings` (and optional mirror in `_OptionalSettingsFields`).
   - `threshold > 0`: batch when more than `threshold` specs emit the same transition event (`spec.regressed` or `spec.recovered`) in a single ingest.
   - `threshold == 0`: disable batching (always send individual per-spec webhooks).
   - Document `SPECHATCH_WEBHOOK_BATCH_THRESHOLD` in `.env.example` and `README.md`.
2. **Webhook event batching helper (`src/spechatch/incubator/notifier.py`)**:
   - Add `batch_webhook_events(events: list[IncubatorEvent], *, threshold: int) -> list[IncubatorEvent]`:
     - Groups `spec.regressed` and `spec.recovered` events independently while preserving non-test events untouched.
     - When `threshold > 0` and a group has `> threshold` events, collapses that group into a single `IncubatorEvent` keeping the same `event` name (`spec.regressed` or `spec.recovered`) so existing webhook event filters continue to match without reconfiguration, with `spec_id=None` and `data={"batched": True, "count": <n>, "spec_ids": [...], "commit_sha": ..., "branch": ...}` (plus `total_failed_count` for regressions).
     - When `threshold == 0` or `len(group) <= threshold`, emits all individual per-spec events unchanged.
3. **Digest formatting (`src/spechatch/incubator/notifier.py`)**:
   - Update `_format_human_summary()` (Slack & Discord), `_build_teams_adaptive_card()` (Microsoft Teams Adaptive Card), and `_build_template_context()` (custom templates) to render clean digest summaries showing total count, branch, commit SHA, actor, and affected spec IDs (truncated cleanly with `(+N more)` if more than 15 IDs).
4. **Ingest integration (`src/spechatch/incubator/routes_coordination.py`)**:
   - In `ingest_test_results()`, continue publishing individual events to the live event bus, then pass `events_to_dispatch` through `batch_webhook_events(..., threshold=get_settings().webhook_batch_threshold)` before calling `schedule_webhook_dispatch()`.
5. **Regression tests (`tests/test_junit_ingest_and_webhooks.py`, `tests/test_settings.py`)**:
   - Cover `> threshold` batching, `<= threshold` individual dispatch, `threshold=0` disabling, mixed regression + recovery in one ingest, and payload formatting across `json`, `slack`, `discord`, and `teams`.

### Out of Scope
- Time-windowed cross-request batching / background debounce queues across separate HTTP requests.
- Batching non-test lifecycle events (e.g. `spec.approved`, `decision.created`).
- Per-webhook threshold overrides in the database schema.

## 3. Acceptance Criteria (GIVEN / WHEN / THEN)

- [x] **AC-1:** **GIVEN** `SPECHATCH_WEBHOOK_BATCH_THRESHOLD=3` (default) and a single `/tests/ingest` call where 4 or more specs transition to `regressed` (or `recovered`), **WHEN** the Incubator dispatches webhooks, **THEN** it delivers exactly one batched summary notification per event type (`spec.regressed` / `spec.recovered`) with `data.batched == True`, `data.count`, `data.spec_ids`, `commit_sha`, and `branch`.
- [x] **AC-2:** **GIVEN** `SPECHATCH_WEBHOOK_BATCH_THRESHOLD=3` and a single `/tests/ingest` call where 3 or fewer specs transition, **WHEN** the Incubator dispatches webhooks, **THEN** existing per-spec `spec.regressed` / `spec.recovered` payloads fire individually unchanged.
- [x] **AC-3:** **GIVEN** `SPECHATCH_WEBHOOK_BATCH_THRESHOLD=0` and a `/tests/ingest` call where 5 specs regress, **WHEN** the Incubator dispatches webhooks, **THEN** batching is disabled and 5 individual per-spec `spec.regressed` webhooks are delivered.
- [x] **AC-4:** **GIVEN** a batched digest `IncubatorEvent`, **WHEN** `format_webhook_payload()` renders it for `json`, `slack`, `discord`, and `teams`, **THEN** every format includes the total count, branch/commit metadata, and affected spec IDs (truncating cleanly with `(+N more)` when more than 15 specs are affected).
- [x] **AC-5:** **GIVEN** `SPECHATCH_WEBHOOK_BATCH_THRESHOLD` is defined in `SpechatchSettings`, **WHEN** inspecting `.env.example`, `README.md`, and running `make check` + `spechatch verify`, **THEN** the env var is documented and all linters, type checks, tests, and spec verifications pass with zero errors.

## 4. Edge Cases, Empty States & Error Handling

- **Mixed regressions and recoveries in one ingest:** If 4 specs regress and 2 specs recover in the same ingest (`threshold=3`), regressions collapse into 1 batched `spec.regressed` digest while the 2 recoveries fire as 2 individual `spec.recovered` notifications.
- **Large spec lists (> 15 IDs):** Human-readable summaries (`slack`, `discord`, `teams`) display the first 15 spec IDs followed by `(+N more)`, while raw JSON `data.spec_ids` retains the full ordered list.
- **Missing commit SHA or branch:** Digest formatting omits `branch` / `commit` fields gracefully when `None` or empty.
- **Negative threshold values:** Rejected by Pydantic validation (`ge=0`) in `SpechatchSettings`.

## 5. Clarifications / Open Questions

- None. All requirements are carried forward from `NTH-0001` with full backward compatibility for existing webhook filters and payload formats.

## Origin

> Promoted from `NTH-0001` ([specs/nice-to-have/NTH-0001-batched-webhook-digest-mode-for-multi-spec-test-regressions.md](specs/nice-to-have/NTH-0001-batched-webhook-digest-mode-for-multi-spec-test-regressions.md)) on 2026-12-14 15:00.
