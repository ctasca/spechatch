---
id: NTH-0001
kind: nice-to-have
title: Batched Webhook Digest Mode for Multi-Spec Test Regressions and Recoveries
status: done
authors:
- ctasca
created: 2026-12-04 13:05
updated: 2026-12-14 15:00
tests:
  required: false
promoted_to: 000088
---
# NTH-0001 — Batched Webhook Digest Mode for Multi-Spec Test Regressions and Recoveries

## 1. Desire

When a single `spechatch test` ingest causes a shared test file (such as `tests/test_readme_docs.py`) to fail or recover across many specs at once, the Incubator currently dispatches one individual `spec.regressed` or `spec.recovered` webhook per spec — flooding Slack, Discord, or Microsoft Teams channels with 10–20 consecutive cards.

Add an optional **batched digest mode** to the Incubator webhook dispatcher (configurable via a threshold setting such as `SPECHATCH_WEBHOOK_BATCH_THRESHOLD`, default `3`):
- When `<= N` specs transition in a single test-run ingest, emit individual per-spec `spec.regressed` / `spec.recovered` notifications as today.
- When `> N` specs transition in the same ingest, collapse them into a single summary digest card (for Teams Adaptive Cards, Slack Block Kit, Discord embeds, and raw JSON) listing the total count, commit SHA, branch, and affected spec IDs.

## 2. Why Later

Individual per-spec notifications work well for normal single-feature regressions and recoveries; batching is a quality-of-life enhancement for teams with large shared integration/documentation test suites and does not block current SDD workflows.

## 3. Trigger to Promote

Promote via `spechatch promote NTH-0001 --to spec` once repeated multi-spec webhook card storms occur in active team channels or when expanding the Incubator webhook formatting options.

## 4. Candidate Acceptance Criteria (for Promotion)

- [ ] **AC-1:** **GIVEN** a test-run ingest where more than `SPECHATCH_WEBHOOK_BATCH_THRESHOLD` (default `3`) specs transition to `regressed` or `recovered`, **WHEN** the Incubator dispatches webhooks, **THEN** it delivers a single batched summary notification listing all affected spec IDs instead of one notification per spec.
- [ ] **AC-2:** **GIVEN** a test-run ingest where `<= SPECHATCH_WEBHOOK_BATCH_THRESHOLD` specs transition, **WHEN** the Incubator dispatches webhooks, **THEN** existing per-spec `spec.regressed` / `spec.recovered` payloads continue to fire unchanged.

> Promoted to `000088` ([specs/000088-batched-webhook-digest-mode-for-multi-spec-test-regressions/specification.md](specs/000088-batched-webhook-digest-mode-for-multi-spec-test-regressions/specification.md)) on 2026-12-14 15:00.
