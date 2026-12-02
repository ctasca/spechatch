# 000038 — Technical Plan

## 1. Architecture & Modules

### 1.1 Schema & Migration
- `src/spechatch/incubator/models.py`: add `payload_template: str | None = Field(default=None, nullable=True)` to `ProjectWebhook`, `payload_template` to `WebhookCreateRequest`, `payload_template` + `clear_template` to `WebhookUpdateRequest`, and `has_template: bool = False` to `WebhookView`.
- `migrations/versions/0007_webhook_templates.py`: add/drop `payload_template` (`sa.Text()`, nullable) on `prefixed_table_name("project_webhooks")` with `batch_alter_table` on downgrade.

### 1.2 Rich Metadata & Template Renderer
- `src/spechatch/incubator/routes_ledger.py` & `routes_coordination.py`: include `title`, `kind`, `status`, `previous_status`, `version`, `previous_version`, `tasks_done`, `tasks_total` in `IncubatorEvent.data`.
- `src/spechatch/incubator/notifier.py`:
  - `validate_webhook_template(template: str) -> str`: if stripped template starts with `{` or `[`, validate JSON syntax after substituting sample dummy tokens so broken JSON is rejected at registration time.
  - `_build_template_context(event: IncubatorEvent) -> dict[str, str]`: derives all 12 `{{token}}` values cleanly (`status_transition` = `f"{prev} -> {curr}"` when `prev` differs from `curr`, else `curr`).
  - Upgrade `_build_teams_card(event, text_override=None)` to render bold header + `FactSet` (`contentUrl: None`, Adaptive Card v1.4) and upgrade Slack/Discord human summaries.
  - Support `payload_template` in `format_webhook_payload(event, payload_format, payload_template=None)`.

### 1.3 Client, CLI, Man Page & Docs
- `src/spechatch/client.py`: pass `payload_template` in `create_webhook()` and `payload_template`/`clear_template` in `update_webhook()`.
- `src/spechatch/cli.py`: add `--template PATH` to `webhook add`, add `webhook update <id> [--events] [--format] [--template] [--clear-template]`, and show `custom-template` in `webhook list`.
- `src/spechatch/manpage.py` & `README.md`: document `--template`, `webhook update`, and available `{{token}}` placeholders.

## 2. Data Contracts & Dependencies

- Zero new runtime dependencies.
- Backward compatible: existing webhooks with `payload_template=None` automatically receive the upgraded rich default cards/summaries.

## 3. Test Strategy

- `tests/test_incubator_migrations.py`: verify `0007_webhook_templates` upgrade/downgrade and `len(revision) <= 32`.
- `tests/test_junit_ingest_and_webhooks.py`:
  - Rich `roadmap.upserted` Teams Adaptive Card (`FactSet` with `title`, `draft → done`, `version`).
  - Custom JSON Adaptive Card template with quotes in title (verifying valid JSON + HMAC signature).
  - Custom plain-text template wrapped in Teams/Slack/Discord envelope.
  - Malformed JSON template rejected with HTTP `400`.
  - CLI `webhook add --template` and `webhook update --template` / `--clear-template`.
