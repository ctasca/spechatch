# 000088 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/settings.py`**:
   - Add `webhook_batch_threshold: int = Field(default=3, ge=0)` to `SpechatchSettings`.
   - Add `webhook_batch_threshold: int | None = Field(default=None, ge=0)` to `_OptionalSettingsFields`.

2. **`src/spechatch/incubator/notifier.py`**:
   - Add `MAX_DIGEST_SPEC_IDS_DISPLAY = 15`.
   - Add `batch_webhook_events(events: list[IncubatorEvent], *, threshold: int = 3) -> list[IncubatorEvent]`:
     - If `threshold <= 0` or `not events`: return `list(events)`.
     - Partition `spec.regressed` and `spec.recovered` events into ordered lists while preserving all other events.
     - For each batchable group (`spec.regressed`, `spec.recovered`):
       - If `len(group) <= threshold`: keep individual events unchanged.
       - If `len(group) > threshold`: synthesize a single `IncubatorEvent` with `event=event_name`, `project_slug`, `spec_id=None`, `actor`, `timestamp=group[-1].timestamp`, summary `next_action`, and `data={"batched": True, "count": len(group), "spec_ids": [...], "commit_sha": ..., "branch": ..., "total_failed_count": ...}`.
   - Update `_format_human_summary()`, `_build_teams_adaptive_card()`, and `_build_template_context()` to detect `data.get("batched") is True` and render clean digest cards/summaries with count, branch, short commit SHA, and spec IDs (capped at 15 with `(+N more)` in display text).

3. **`src/spechatch/incubator/routes_coordination.py`**:
   - In `ingest_test_results()`, import/read `get_settings().webhook_batch_threshold` and call `batch_webhook_events(events_to_dispatch, threshold=...)` before scheduling webhook dispatch.

4. **Docs (`.env.example`, `README.md`)**:
   - Document `SPECHATCH_WEBHOOK_BATCH_THRESHOLD=3` in `.env.example` and `README.md` environment variable tables.

## 2. Data Contracts & Dependencies

- **Environment variable:** `SPECHATCH_WEBHOOK_BATCH_THRESHOLD` (int `>= 0`, default `3`; `0` disables batching).
- **Webhook payload:** Keeps `event="spec.regressed"` / `"spec.recovered"` for existing filter compatibility; adds `data.batched = True`, `data.count`, `data.spec_ids`, `data.commit_sha`, `data.branch` (and `data.total_failed_count` for regressions).
- No database migrations or external dependencies required.

## 3. Test Strategy

- **`tests/test_settings.py`**: Verify default `webhook_batch_threshold == 3`, custom env override, `0` accepted, and negative values rejected.
- **`tests/test_junit_ingest_and_webhooks.py`**:
  - Unit tests for `batch_webhook_events()` and `format_webhook_payload()` across `json`, `slack`, `discord`, and `teams` (including `> 15` spec truncation).
  - End-to-end `/tests/ingest` tests verifying `> threshold` sends 1 batched webhook, `<= threshold` sends individual webhooks, `threshold=0` disables batching, and mixed regression/recovery batches independently.
