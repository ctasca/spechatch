# 000104 — Technical Plan

## 1. Architecture & Modules

### 1.1 `src/spechatch/roadmap_summary.py`
- Add `parse_since_window(value: str, *, today: date | None = None) -> date`:
  - Accepts positive `<N>d` (days), `<N>w` (weeks = `N * 7` days), or `<N>m` (months = `N * 30` days), case-insensitive (e.g. `7d`, `2w`, `1m`).
  - Raises `RoadmapSummaryError` on zero, negative, or malformed values.

### 1.2 `src/spechatch/roadmap_notify.py` *(new pure-stdlib module)*
- Zero dependency on `fastapi` / `sqlmodel` so standalone Git-only CLI users can use `--webhook-url` without `[incubator]`.
- Exports:
  - `ROADMAP_SUMMARIZED_EVENT = "roadmap.summarized"`
  - `MAX_WEBHOOK_HIGHLIGHTS = 10`
  - `validate_direct_webhook_url(url: str) -> str` (mirrors `notifier.validate_webhook_url` SSRF checks: `http`/`https`, non-empty host, blocks `169.254.169.254`, `metadata.google.internal`, `metadata.goog`, `fd00:ec2::254`, link-local IPs).
  - `build_summary_event_data(report: RoadmapSummaryReport) -> dict[str, Any]` — compact structured dict (`audience`, `date_from`, `date_to`, `epic_filter`, `status_filter`, `metrics`, `highlights` capped at `MAX_WEBHOOK_HIGHLIGHTS`, `overflow_count`, `versions`).
  - `format_roadmap_summary_text(project: str, data: dict[str, Any]) -> str` — crisp plain/markdown summary for Slack, Discord, and fallback text.
  - `build_roadmap_summary_teams_blocks(project: str, data: dict[str, Any]) -> list[dict[str, object]]` — Teams Adaptive Card `TextBlock` + `FactSet` + bounded highlights `TextBlock`.
  - `format_direct_summary_payload(report: RoadmapSummaryReport, *, payload_format: str = "json") -> bytes` — renders `teams`, `slack`, `discord`, or `json`.
  - `send_direct_summary_webhook(url: str, report: RoadmapSummaryReport, *, payload_format: str = "json", secret: str | None = None, timeout: float = 10.0) -> tuple[int, str]` — validates URL, builds payload, signs `X-SpecHatch-Signature-256` if secret provided, and POSTs via `urllib.request`.

### 1.3 `src/spechatch/incubator/notifier.py`
- In `_format_human_summary()` and `_build_teams_adaptive_card()`:
  - Handle `event.event == "roadmap.summarized"` by delegating to `format_roadmap_summary_text()` and `build_roadmap_summary_teams_blocks()` from `spechatch.roadmap_notify`.
- In `dispatch_webhooks()`:
  - Add optional `webhook_id: str | None = None` parameter:
    - When `webhook_id` is set, filter exclusively to that single active webhook (bypassing event-pattern fan-out to `*`).

### 1.4 `src/spechatch/incubator/routes_coordination.py` & `src/spechatch/client.py`
- Add `RoadmapSummaryNotifyRequest(BaseModel)` (`audience`, `date_from`, `date_to`, `epic_filter`, `status_filter`, `metrics`, `highlights`, `overflow_count`, `versions`, `webhook_id: str | None = None`) and `RoadmapSummaryNotifyResponse(BaseModel)` (`event`, `delivered`, `targeted_webhook_id`).
- Add `POST /api/spechatch/v1/projects/{slug}/roadmap/summarize/notify`:
  - Requires `developer` role (same as roadmap upsert / coordination).
  - If `webhook_id` is specified, validates that the webhook exists for `project.id` (404 if not found) and is active (400 if inactive), then delivers directly via `deliver_single_webhook()`.
  - Otherwise dispatches `roadmap.summarized` via `dispatch_webhooks()` (or `schedule_webhook_dispatch`? Synchronous `dispatch_webhooks()` here so the endpoint returns the exact `delivered` count immediately to the CLI!).
- Add `IncubatorClient.notify_roadmap_summary(project_slug, payload, webhook_id=None)` in `src/spechatch/client.py`.

### 1.5 `src/spechatch/cli.py`, `src/spechatch/agents.py` & `src/spechatch/manpage.py`
- Extend `spechatch roadmap summarize` parser with:
  - `--since` (`7d`, `2w`, `1m`)
  - `--notify` (`action="store_true"`)
  - `--webhook` (target registered webhook ID for `--notify`)
  - `--webhook-url` (direct standalone webhook URL)
  - `--webhook-format` (`json`, `slack`, `discord`, `teams`; default `json`)
  - `--webhook-secret` (optional HMAC-SHA256 secret for direct `--webhook-url`)
- Validate flag combinations (`--since` vs `--from`, `--webhook` requires `--notify`, `--notify` vs `--webhook-url`).
- Update the bundled `spechatch-roadmap-summarize` skill template in `src/spechatch/agents.py` across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) to document `--since`, `--notify`, `--webhook`, and `--webhook-url` / `--webhook-format`, and re-sync `.agents/skills/spechatch-roadmap-summarize/SKILL.md`.
- Update `manpage.py` examples and `docs/cli-reference.md` if needed.

## 2. Data Contracts & Dependencies

- Event name: `roadmap.summarized`.
- Endpoint: `POST /api/spechatch/v1/projects/{slug}/roadmap/summarize/notify` → `200 OK` with `{"event": "roadmap.summarized", "delivered": <int>, "targeted_webhook_id": <str|null>}`.
- Zero new third-party dependencies.

## 3. Test Strategy

- `tests/test_roadmap_summarize.py`:
  - Test `--since 7d`, `--since 2w`, `--since 1m`, invalid `--since`, and `--since` + `--from` mutual exclusion (AC-1).
  - Test `build_summary_event_data` overflow cap (`10` highlights + `overflow_count`) and Teams/Slack/Discord/JSON payload formatting (AC-2).
  - Test standalone `--webhook-url` direct delivery (mocked `urllib.request.urlopen`), HMAC header signing, and SSRF URL rejection (AC-6, AC-7).
  - Test CLI flag validation (`--webhook` without `--notify`, `--notify` + `--webhook-url`) and `--notify` CLI happy path (AC-5, AC-7).
- `tests/test_junit_ingest_and_webhooks.py`:
  - Test `POST .../roadmap/summarize/notify` fan-out mode (`*` + `roadmap.summarized` receive it; `spec.*` does not) and `WebhookDelivery` recording (AC-3).
  - Test `POST .../roadmap/summarize/notify` targeted mode (`webhook_id=<id>` delivers *only* to `<id>`, bypassing `*`), plus 404/400 on unknown/inactive `webhook_id` (AC-4).
