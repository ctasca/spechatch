---
id: '000010'
kind: spec
title: JUnit CI Regression Attribution and Filtered Actionable Webhooks
status: done
epic_id: E-0002
depends_on:
- '000009'
version: 0.11.0
authors:
- carlo.tasca
created: 2026-11-28 10:42
updated: 2026-11-28 10:53
tests:
  required: true
  pytest:
  - tests/test_junit_ingest_and_webhooks.py
  - tests/test_incubator_migrations.py
---

# 000010 — JUnit CI Regression Attribution and Filtered Actionable Webhooks

## 1. Intent & Problem

When a test suite fails in CI months after a spec shipped, developers and agents need to know immediately *which shipped spec regressed* and *which commit/branch broke it* — and receive actionable notifications via SSE and filtered webhooks. This final child spec of Epic `E-0002` adds standard JUnit XML regression attribution (`spechatch test ingest --junit`), live spec `health` tracking in the incubator ledger, and project-scoped filtered webhooks with optional HMAC-SHA256 signing.

## 2. Scope & Non-Goals

### In Scope
- **Alembic Migration `0004_health_and_webhooks.py`:**
  - Extend `<prefix>spec_ledger` with `health` (`untested` | `healthy` | `regressed` | `broken_link`), `last_regression_commit`, `last_regression_branch`, and `last_regression_test`.
  - Create `<prefix>project_webhooks` (`id`, `project_id`, `url`, `events_json`, `secret`, `is_active`, `created_at`) with reversible `upgrade`/`downgrade` and `render_as_batch=True`.
- **JUnit XML Parser & Regression Mapper (`src/spechatch/junit.py`):**
  - Parse one or more JUnit XML files (`<testsuite>` / `<testcase>` / `<failure>` / `<error>` / `<skipped>`) using stdlib `xml.etree.ElementTree`.
  - Attribute passing/failing test cases back to local specs via `linked_tests` matching (exact node ID, filename/module match, or path suffix).
- **Incubator Ingest Endpoint & Context Surface:**
  - `POST /api/spechatch/v1/projects/{slug}/tests/ingest` (`developer+`): updates `health`, `test_status`, and `last_regression_*` fields, records `SpecTestRun` rows, emits `spec.regressed` events on failures, and triggers matching webhooks.
  - Surface `health`, `last_regression_*` on `RoadmapRowView` and `regressed_specs` on `GET /context`.
- **Filtered Actionable Webhooks (`src/spechatch/incubator/notifier.py` & routes):**
  - `POST/GET/DELETE /api/spechatch/v1/projects/{slug}/webhooks` (`maintainer+` for write, `viewer+` for read; secrets are never returned in plaintext).
  - Dispatch matching active webhooks with `X-Spechatch-Event` and optional `X-Spechatch-Signature: sha256=<hex>` HMAC-SHA256 header.
- **CLI Subcommand (`spechatch test ingest`):**
  - `spechatch test ingest --junit <path_or_glob...> [--commit <sha>] [--branch <name>] [--remote]`.

### Out of Scope
- Background retry queues / dead-letter workers for failed webhook deliveries (best-effort synchronous/short-timeout dispatch in Phase 3).
- Native MCP server and React Web Board (Phase 4).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `spechatch test ingest --junit <report.xml>` runs against a JUnit XML file containing a failing test linked to a spec, THE SYSTEM SHALL attribute the failure to that spec ID, print a clear attribution summary, and exit `1` when regressions are detected.
- [x] **AC-2:** WHEN `spechatch test ingest --junit <report.xml> --commit <sha> --branch <branch> --remote` runs, THE SYSTEM SHALL POST the attributed results to `POST /api/spechatch/v1/projects/{slug}/tests/ingest`, mark failing specs as `health="regressed"` (recording commit, branch, and failing test), mark passing specs as `health="healthy"`, and emit a `spec.regressed` SSE event.
- [x] **AC-3:** WHEN a `GET /api/spechatch/v1/projects/{slug}/context` request is made while a spec has `health="regressed"`, THE SYSTEM SHALL include that spec in `regressed_specs`.
- [x] **AC-4:** WHEN a `maintainer` registers a webhook via `POST /api/spechatch/v1/projects/{slug}/webhooks` with `events: ["spec.regressed"]` and a `secret`, THE SYSTEM SHALL persist it, never expose `secret` in `GET .../webhooks`, dispatch HTTP POST with a valid `X-Spechatch-Signature: sha256=<hmac>` header on matching events, and skip non-matching events.
- [x] **AC-5:** WHEN Alembic upgrades to `0004_health_and_webhooks` and downgrades back to `0003_coordination_and_events`, THE SYSTEM SHALL succeed cleanly on SQLite and remain PostgreSQL-compatible with custom `SPECHATCH_TABLE_PREFIX`.

## 4. Edge Cases, Empty States & Error Handling

- **No JUnit files matched:** `spechatch test ingest` exits `1` with a clear error message.
- **Malformed XML file:** Surface a clear `JUnitParseError` and exit `1`.
- **Unreachable webhook URL:** Log/return delivery failure gracefully without crashing or rolling back the triggering API transaction.
- **Existing `spechatch test [spec_id]` syntax:** Preserve backward compatibility (`spechatch test` and `spechatch test 000001` continue working identically alongside `spechatch test ingest ...`).

## 5. Clarifications / Open Questions

- None. All contracts align with `specs/constitution.md` and `specs/epics/E-0002-.../EPIC.md`.
