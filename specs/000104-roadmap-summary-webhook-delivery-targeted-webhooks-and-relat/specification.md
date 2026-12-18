---
id: '000104'
kind: spec
title: Roadmap Summary Webhook Delivery, Targeted Webhooks, and Relative --since Windows
status: done
version: 0.96.0
created: 2026-12-18 08:50
updated: '2026-12-18 09:23'
tests:
  required: true
  paths:
    - tests/test_roadmap_summarize.py
    - tests/test_junit_ingest_and_webhooks.py
---

# 000104 — Roadmap Summary Webhook Delivery, Targeted Webhooks, and Relative --since Windows

## 1. Intent & Problem

Currently, `spechatch` webhooks only fire on individual lifecycle events (`spec.*`, `decision.*`, `roadmap.upserted`, `spec.regressed`), which are ideal for live engineering channels but too noisy for product managers, engineering leaders, and non-technical stakeholders. Meanwhile, `spechatch roadmap summarize` already produces deterministic, audience-aware reports (`engineering` and `stakeholders`), but requires running the CLI manually or opening a local HTML/Markdown file.

Teams need a clean, low-noise way to push periodic or on-demand roadmap summaries directly to Microsoft Teams, Slack, Discord, or custom JSON webhooks — both through the Incubator (with event filtering and optional single-webhook targeting so existing `*` dev channels aren't flooded) and standalone from the CLI for Git-only repositories without an Incubator server.

## 2. Scope & Non-Goals

### In Scope
- Add relative date-window support (`--since <Nd|Nw|Nm>`, e.g. `--since 7d`, `--since 2w`) to `spechatch roadmap summarize` (mutually exclusive with `--from`).
- Define a new structured webhook event type `roadmap.summarized` with concise, scannable card formatters for **Microsoft Teams (Adaptive Cards)**, **Slack**, **Discord**, and **JSON** (capping highlight lists to avoid chat wall-of-text / payload limits, with `+ N more` overflow).
- Add an Incubator endpoint `POST /api/spechatch/v1/projects/{slug}/roadmap/summarize/notify` supporting:
  - **Fan-out mode (default):** dispatches `roadmap.summarized` to all active project webhooks whose event filters match `roadmap.summarized` (or `*`), recording `WebhookDelivery` logs and signing with HMAC-SHA256.
  - **Targeted mode (`webhook_id`):** delivers only to the specified active project webhook, bypassing `*` fan-out.
- Add CLI flags on `spechatch roadmap summarize`:
  - `--notify`: send the generated summary via the Incubator (`roadmap.summarized`).
  - `--webhook <id>`: optional registered webhook ID used with `--notify` to target a single webhook without fanning out to `*`.
  - `--webhook-url <url>` and `--webhook-format <json|slack|discord|teams>` (default `json`) and optional `--webhook-secret <secret>`: standalone Git-only direct delivery with SSRF URL validation and HMAC-SHA256 signing (zero Incubator or `[incubator]` extra required).
- Update `spechatch.client.IncubatorClient`, `docs/cli-reference.md` / `manpage.py`, the bundled `spechatch-roadmap-summarize` core skill across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) + synced `.agents/skills/spechatch-roadmap-summarize/SKILL.md`, and unit/integration tests.

### Out of Scope
- Built-in server-side cron scheduler inside FastAPI (scheduled digests are triggered externally via GitHub Actions `schedule:`, cron, or CI pipelines calling `spechatch roadmap summarize --since 7d --notify`).
- LLM-generated prose inside the CLI/Incubator webhook payload (all summary content remains 100% deterministic and grounded in `specs/`).
- Negation patterns (`!event`) in webhook `events` filters (handled instead by explicit `--webhook <id>` targeting or narrowing webhook event lists via `spechatch webhook update`).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a repository with dated specs, **WHEN** `spechatch roadmap summarize --since 7d` (or `2w` / `1m`) is executed, **THEN** `--since` resolves deterministically to `date_from = today - delta` and filters specs identically to `--from`, while combining `--since` with `--from` or passing an invalid duration (e.g. `--since 0d`, `--since abc`) fails cleanly with exit code `1` and an actionable error message.
- [x] **AC-2:** **GIVEN** a `RoadmapSummaryReport` payload, **WHEN** it is formatted for `teams`, `slack`, `discord`, or `json` as a `roadmap.summarized` event, **THEN** the payload contains project name, date window, audience, KPI metrics (`shipped`, `epics_shipped`, `features_shipped`, `fixes_shipped`, `tasks_done`/`tasks_total`, `open`, `versions`), and a bounded list of shipped highlights (capped at `10` items with a `+ N more` suffix when exceeded).
- [x] **AC-3:** **GIVEN** an Incubator project with two active webhooks — one subscribed to `["*"]` and one subscribed to `["roadmap.summarized"]` — **WHEN** `POST /api/spechatch/v1/projects/{slug}/roadmap/summarize/notify` is called without `webhook_id`, **THEN** `roadmap.summarized` is delivered to both matching webhooks and recorded in `WebhookDelivery` history, while a webhook subscribed only to `["spec.*"]` does not receive it.
- [x] **AC-4:** **GIVEN** an Incubator project with multiple active webhooks (including one subscribed to `["*"]`), **WHEN** `POST /api/spechatch/v1/projects/{slug}/roadmap/summarize/notify` is called with `webhook_id=<target_id>`, **THEN** `roadmap.summarized` is delivered **only** to `<target_id>` (bypassing `*` fan-out), and passing an unknown or inactive `webhook_id` returns HTTP `404` / `400` cleanly.
- [x] **AC-5:** **GIVEN** a configured Incubator client, **WHEN** `spechatch roadmap summarize --since 7d --audience stakeholders --notify` (with or without `--webhook <id>`) runs, **THEN** the CLI computes the local summary, posts it to the Incubator notify endpoint, and reports the delivery count without requiring a separate output file.
- [x] **AC-6:** **GIVEN** a standalone Git-only repository with no Incubator configured (and without requiring `[incubator]` extras), **WHEN** `spechatch roadmap summarize --webhook-url <url> --webhook-format teams` runs, **THEN** the CLI validates the URL against SSRF/metadata/link-local hosts, formats the Teams Adaptive Card (or Slack/Discord/JSON) payload, signs with `X-SpecHatch-Signature-256` when a secret is provided, and POSTs directly to `<url>`.
- [x] **AC-7:** **GIVEN** conflicting or invalid CLI notification flags (e.g. `--webhook <id>` without `--notify`, both `--notify` and `--webhook-url`, or a blocked metadata URL like `http://169.254.169.254/...`), **WHEN** `spechatch roadmap summarize` is invoked, **THEN** the CLI exits with status `1` and prints a clear error message without sending any HTTP request.
- [x] **AC-8:** **GIVEN** the bundled `spechatch-roadmap-summarize` core skill rendered in any supported locale (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `spechatch agents sync` (or `render_skill_markdown`) runs, **THEN** the skill documents `--since`, `--notify`, `--webhook`, and `--webhook-url` / `--webhook-format` cleanly across all 5 locales.

## 4. Edge Cases, Empty States & Error Handling

- **Zero matching specs in window:** When a date window matches `0` shipped/active specs, `--notify` / `--webhook-url` still succeeds cleanly and sends a concise "0 shipped in period" summary card (unless the user chooses not to invoke it).
- **Large summary overflow:** Shipped highlights in chat cards are capped at `10` items (prioritizing shipped Epics first, then features/fixes) with `+ N more` so Teams/Slack/Discord payloads never exceed message size limits.
- **SSRF & security hygiene:** Direct `--webhook-url` delivery enforces the same `http://` / `https://` scheme check and cloud metadata / link-local IP blocklist as the Incubator notifier, and never prints `--webhook-secret` in stdout/stderr.
- **No Incubator extra installed:** Pure-stdlib formatting and HTTP dispatch in `src/spechatch/roadmap_notify.py` ensures `--webhook-url` works in minimal `spechatch` installs without `fastapi` or `sqlmodel`.

## 5. Clarifications / Open Questions

- None. All delivery modes, event names, targeting rules, and CLI flags are resolved.
