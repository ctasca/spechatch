---
id: '000038'
kind: spec
title: Rich Webhook Notifications and Local Payload Templates
status: done
version: 0.37.0
authors:
- ctasca
created: '2026-12-01 15:00'
updated: '2026-12-01 15:13'
files:
  - migrations/versions/0007_webhook_templates.py
  - src/spechatch/incubator/models.py
  - src/spechatch/incubator/notifier.py
  - src/spechatch/incubator/routes_coordination.py
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - README.md
tests:
  required: true
  files:
    - tests/test_junit_ingest_and_webhooks.py
    - tests/test_incubator_migrations.py
---

# 000038 — Rich Webhook Notifications and Local Payload Templates

## 1. Intent & Problem

Currently, webhook notifications for `roadmap.upserted` (and other lifecycle events) only render a bare one-liner (`[spechatch:spechatch] roadmap.upserted 000037 by ctasca`) without the spec's **title**, **status** (or `draft → done` transition), **kind**, or **version**. Two separate notifications for the same spec (creation vs. completion) therefore look identical in Teams, Slack, and Discord.

Additionally, teams often want to customize their Teams Adaptive Card, Slack Block Kit, or Discord message layout locally (e.g., inside `.spechatch/templates/webhook-teams.json`) and attach that template when registering or updating a webhook.

## 2. Scope & Non-Goals

### In Scope
1. **Rich Event Metadata (`routes_ledger.py`, `routes_coordination.py`)**
   - Enrich `IncubatorEvent.data` on `roadmap.upserted` with `title`, `kind`, `status`, `previous_status`, `version`, `previous_version`, `tasks_done`, and `tasks_total`.
   - Enrich lifecycle events (`spec.claimed`, `spec.released`, `spec.approved`, `spec.revised`, `spec.regressed`, `spec.recovered`, `spec.abandoned`) with `title`, `kind`, `status`, and `version` from the `SpecLedgerRow`.
2. **Informative Default Formatters (`notifier.py`)**
   - **Teams (`--format teams`)**: Render a structured **Adaptive Card v1.4** (`type: "message"`, `attachments[0].contentUrl = null`) containing:
     - Bold title header (`[project] <spec_id> — <title>` or `[project] <event>` when no spec).
     - Structured `FactSet` showing `Event`, `Spec` / `Kind`, `Status` (e.g. `draft → done` when transitioned, or `draft` on create), `Version` (when present), `Actor`, and `Next` (when present).
   - **Slack (`--format slack`) & Discord (`--format discord`)**: Multi-line human-readable summary including `spec_id`, `title`, `status` (with transition arrow when changed), `version`, `actor`, and `next_action`.
3. **Database Schema & Alembic Migration (`0007_webhook_templates.py`)**
   - Add nullable `payload_template: str | None` (`Text`) column to `ProjectWebhook` (`project_webhooks`).
   - Add `has_template: bool` to `WebhookView`, `payload_template: str | None = None` to `WebhookCreateRequest`, and `payload_template: str | None = None` + `clear_template: bool = False` to `WebhookUpdateRequest`.
   - Revision ID `0007_webhook_templates` (22 chars, `<= 32` for PostgreSQL `VARCHAR(32)`).
4. **Custom Payload Template Rendering (`notifier.py`)**
   - Substitute `{{token}}` placeholders: `{{event}}`, `{{project}}`, `{{spec_id}}`, `{{title}}`, `{{kind}}`, `{{status}}`, `{{previous_status}}`, `{{status_transition}}`, `{{version}}`, `{{actor}}`, `{{next_action}}`, `{{timestamp}}`.
   - **JSON template mode**: If the stored `payload_template` parses as JSON (starts with `{` or `[`), safely JSON-escape token values when substituting and send the rendered JSON directly.
   - **Text/Markdown template mode**: Otherwise, substitute tokens as plain text and wrap the rendered text inside the webhook's configured `payload_format` (`teams` Adaptive Card, `slack` `{"text": ...}`, `discord` `{"content": ...}`, or `json`).
   - Reject malformed JSON templates at webhook create/update time (`HTTP 400`).
5. **CLI & Client Support (`cli.py`, `client.py`, `manpage.py`, `README.md`)**
   - `spechatch webhook add <url> ... [--template PATH]` — reads local template file (or auto-loads `.spechatch/templates/webhook-<format>.json` only when `--template` is explicitly passed; never silently overrides without user intent).
   - `spechatch webhook update <webhook_id> [--events CSV] [--format ...] [--template PATH] [--clear-template] [--project SLUG]`.
   - Show `custom-template` indicator in `spechatch webhook list`.
   - Document custom webhook templates and tokens in `README.md`.

### Out of Scope
- Arbitrary Jinja2 code execution (intentionally limited to safe, deterministic `{{token}}` substitution).
- Per-event multiple templates on a single webhook (one template per webhook; register separate webhooks if different event types need different layouts).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a fresh or existing Incubator DB, **WHEN** Alembic upgrades to `0007_webhook_templates` and downgrades to `0006_webhook_deliveries`, **THEN** `project_webhooks.payload_template` is cleanly added and removed under both default and custom `SPECHATCH_TABLE_PREFIX`, and `len(revision) <= 32`.
- [x] **AC-2:** **GIVEN** a spec transitioning from `draft` to `done` (`v0.37.0`) via `POST /roadmap`, **WHEN** a `teams`, `slack`, or `discord` webhook fires, **THEN** the payload includes the spec's `title`, `status` transition (`draft → done`), `version`, and `actor` (with Teams rendering an Adaptive Card `FactSet` + `contentUrl: null`).
- [x] **AC-3:** **GIVEN** a webhook registered with a custom JSON Adaptive Card template (`--template path/to/card.json`) containing `{{spec_id}}`, `{{title}}`, `{{status_transition}}`, and `{{actor}}`, **WHEN** an event fires (including titles with quotes/special characters), **THEN** tokens are safely JSON-escaped and the rendered JSON is delivered with valid HMAC-SHA256 signature.
- [x] **AC-4:** **GIVEN** a webhook registered with a plain-text/Markdown template (`--template path/to/msg.md`), **WHEN** an event fires on a `teams`/`slack`/`discord` webhook, **THEN** the rendered text is wrapped inside the webhook's `payload_format` envelope.
- [x] **AC-5:** **GIVEN** a malformed JSON template (e.g. `{"broken": `), **WHEN** creating or updating a webhook via REST API or CLI, **THEN** the server rejects it with HTTP `400` and a clear error message.
- [x] **AC-6:** **GIVEN** `spechatch webhook add --template` and `spechatch webhook update --template / --clear-template`, **WHEN** executed and verified via `pytest`, `ruff`, `mypy`, and `spechatch verify`, **THEN** all tests and checks pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Missing optional fields**: For events like `webhook.ping` (no `spec_id`, `title`, or `version`), `{{spec_id}}`, `{{title}}`, `{{version}}`, and `{{status_transition}}` substitute cleanly as `""` (empty string) and the default Teams `FactSet` omits empty facts.
- **Quotes/newlines in spec titles inside JSON templates**: Escape via `json.dumps(value)[1:-1]` so a spec titled `Fix "quoted" bug` never produces invalid JSON.
- **Missing local template file**: `spechatch webhook add/update --template missing.json` fails cleanly with exit code `1` before calling the Incubator API.

## 5. Clarifications / Open Questions

- None.
