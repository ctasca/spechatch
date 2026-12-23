---
id: HF-0027
kind: hotfix
title: Publish spec.regressed and spec.recovered SSE events strictly after DB commit in ingest_tests
status: done
version: 0.119.1
created: 2026-12-23 13:44
updated: '2026-12-23 13:48'
tests:
  required: true
  files:
    - tests/test_junit_ingest_and_webhooks.py
---

# HF-0027 — Publish spec.regressed and spec.recovered SSE events strictly after DB commit in ingest_tests

## 1. Incident Summary & Impact

When a large JUnit test batch recovers previously regressed specs via `POST /api/spechatch/v1/projects/{slug}/tests/ingest`, `spec.recovered` webhooks/notifications report that all specs are green again, yet the Live Spec Board still displays the spec card in red (`regressed`) until manually refreshed.

## 2. Root Cause & Immediate Fix

- **Root cause:** `ingest_tests()` in `src/spechatch/incubator/routes_coordination.py` called `get_event_bus().publish(event="spec.regressed" | "spec.recovered", ...)` **inside** the `for item in payload.results:` loop **before** `session.commit()`. The Live Spec Board's `EventSource` immediately received `spec.recovered` and called `GET /api/spechatch/v1/projects/{slug}/board/data` before the transaction committed, reading stale `health="regressed"` rows. (An audit of all other `get_event_bus().publish()` call sites in `src/spechatch/incubator/` confirmed every other route already publishes strictly after `session.commit()`.)
- **Immediate fix:** Collect pending event payloads during the `payload.results` loop, call `session.commit()` first, and invoke `get_event_bus().publish(...)` strictly after the commit completes.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a spec in `health="healthy"` and an active SSE subscriber / `EventBus.publish` observer, **WHEN** `POST /api/spechatch/v1/projects/{slug}/tests/ingest` ingests a failing test run, **THEN** at the exact moment `spec.regressed` is published, an independent database session reads `health == "regressed"` and `test_status == "fail"`.
- [x] **AC-2:** **GIVEN** that regressed spec, **WHEN** `POST /api/spechatch/v1/projects/{slug}/tests/ingest` ingests a passing test run, **THEN** at the exact moment `spec.recovered` is published, an independent database session already reads committed `health == "healthy"` and `test_status == "pass"`.
