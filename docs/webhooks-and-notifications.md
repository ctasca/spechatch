# Webhooks & Notifications Guide

The Incubator dispatches **HMAC-SHA256 signed**, event-filtered webhooks asynchronously whenever key specification, test-health, or version events happen — with built-in rich cards for **Slack**, **Discord**, and **Microsoft Teams**, plus custom local JSON/Markdown templates.

> **Other guides:** [Methodology & Philosophy](./methodology-and-philosophy.md) · [Getting Started](./getting-started.md) · [AI Agents & Native MCP](./ai-agents-and-mcp.md) · [Incubator Server Setup](./incubator-setup.md) · [CLI Reference](./cli-reference.md)

---

## 1. Supported Events

| Event | Trigger |
| :--- | :--- |
| `roadmap.upserted` | Spec created or changed status/version (metadata-only re-syncs are deduplicated). |
| `roadmap.summarized` | On-demand or scheduled roadmap summary pushed via `spechatch roadmap summarize --notify` (or `--webhook-url`). |
| `decision.created` / `decision.superseded` / `decision.deprecated` | Architectural Decision (`DEC-*`) recorded, superseded, or deprecated in the Incubator ledger. |
| `spec.claimed` / `spec.released` | Developer or agent acquires or releases a soft advisory TTL lease. |
| `spec.approved` | Human checkpoint approval recorded (`spechatch approve`). |
| `spec.revised` | Living revision opened with a Change Delta (`spechatch revise`). |
| `spec.linked` / `spec.unlinked` | External tracker, PR, GitHub Project, or doc link attached to or removed from a spec (`spechatch link add/remove --remote`, `POST /roadmap/bulk`, or the `/links` API). |
| `spec.regressed` / `spec.recovered` | CI/local JUnit ingestion detects a failing spec or a subsequent fix (batched when count ≥ `SPECHATCH_WEBHOOK_BATCH_THRESHOLD`). |
| `spec.abandoned` | Spec explicitly marked `abandoned`. |
| `version.bumped` | Atomic project version bumped via `spechatch version bump --remote` or `spechatch_version`. |
| `webhook.ping` | Manual connectivity test (`spechatch webhook test <id>`). |

---

## 2. Register a Webhook (`slack`, `discord`, `teams`, or `json`)

Register project webhooks with `spechatch webhook add` (requires `maintainer+` or `superuser`):

```bash
# Microsoft Teams (Power Automate Workflows incoming webhook URL)
spechatch webhook add "https://prod-xx.westeurope.logic.azure.com/workflows/..." \
  --format teams \
  --events roadmap.upserted,spec.regressed,spec.approved,version.bumped

# Slack Incoming Webhook
spechatch webhook add "https://hooks.slack.com/services/T000/B000/XXXX" \
  --format slack \
  --events spec.regressed,spec.recovered,spec.approved,version.bumped

# Discord Webhook
spechatch webhook add "https://discord.com/api/webhooks/123456/abcdef" \
  --format discord \
  --events roadmap.upserted,spec.regressed

# Raw JSON with HMAC-SHA256 signing secret
spechatch webhook add "https://ci.example.com/hooks/spechatch" \
  --format json \
  --secret "my-shared-hmac-secret"
```

### Built-In Rich Cards in Action

Out of the box, `--format teams` renders clean Microsoft Teams Adaptive Cards showing the spec ID, title, event, kind, status transition (`draft → done`), version, and actor:

![Microsoft Teams Adaptive Cards delivered by spechatch webhooks](images/teams-webhook-cards.png)

---

## 3. Test, Inspect Deliveries & Manage Webhooks

Every webhook keeps a rolling 50-row delivery log with HTTP status codes, latencies, and error messages:

```bash
# List project webhooks (secrets are never exposed)
spechatch webhook list

# Send a synchronous ping to verify connectivity
spechatch webhook test whk_01abc...

# Inspect recent deliveries
spechatch webhook deliveries whk_01abc... --limit 20

# Temporarily pause or re-enable a webhook
spechatch webhook toggle whk_01abc... --disable
spechatch webhook toggle whk_01abc... --enable

# Delete a webhook
spechatch webhook delete whk_01abc...
```

---

## 4. Custom Local Payload Templates (`--template`)

Need custom Slack Block Kit layouts, Teams Adaptive Card buttons, or custom JSON for an internal automation? Pass `--template <file>` on `add` or `update`.

Available template placeholders:
- `{{event}}`, `{{project}}`, `{{spec_id}}`, `{{title}}`, `{{kind}}`
- `{{status}}`, `{{previous_status}}`, `{{status_transition}}`
- `{{version}}`, `{{provider}}`, `{{ref}}`, `{{url}}`, `{{relation}}`, `{{actor}}`, `{{next_action}}`, `{{timestamp}}`

Example custom JSON template (`webhook-card.json`):

```json
{
  "text": "[{{project}}] {{spec_id}} — {{title}} ({{status_transition}} @ v{{version}}) by {{actor}}"
}
```

Apply or clear a custom template anytime:

```bash
# Attach custom template to an existing webhook
spechatch webhook update whk_01abc... --template webhook-card.json

# Revert to the built-in format preset
spechatch webhook update whk_01abc... --clear-template
```

---

## 6. Batched Test Regression & Recovery Digests

When a single JUnit test run affects multiple specs at once, the Incubator automatically collapses individual `spec.regressed` or `spec.recovered` events into a single digest card once the count reaches `SPECHATCH_WEBHOOK_BATCH_THRESHOLD` (default `3`; set to `0` to disable batching). This prevents Slack, Discord, and Microsoft Teams channels from being flooded with 10–20 consecutive cards during a shared test failure.

---

## 7. Roadmap Summary Webhooks (`roadmap.summarized`)

Push periodic or on-demand audience-aware roadmap digests (`engineering` or `stakeholders`) directly to Teams, Slack, Discord, or JSON — either through the Incubator or standalone from Git-only repos:

```bash
# 1. Incubator fan-out: deliver to all project webhooks subscribed to roadmap.summarized (or '*')
spechatch roadmap summarize --since 7d --audience stakeholders --notify

# 2. Target a single registered webhook (bypasses '*' fan-out to engineering channels)
spechatch roadmap summarize --since 7d --audience stakeholders --notify --webhook whk_01abc...

# 3. Group card into "Shipped Epics" + "Recent Highlights" (default is --mode chronological)
spechatch roadmap summarize --since 7d --audience stakeholders --mode grouped --sort newest --notify

# 4. Standalone Git-only delivery (zero Incubator server required)
spechatch roadmap summarize --since 7d --audience stakeholders \
  --webhook-url "https://prod-xx.westeurope.logic.azure.com/workflows/..." \
  --webhook-format teams \
  --webhook-secret "my-shared-hmac-secret"
```

- **Relative or explicit windows:** Use `--since 7d` (`2w`, `1m`) for weekly/sprint cron jobs or explicit `--from YYYY-MM-DD --to YYYY-MM-DD`.
- **Bounded cards:** Chat cards cap highlights at 10 items with a `+ N more shipped item(s)` suffix so payloads stay scannable and within Teams/Slack/Discord size limits.
- **SSRF protection:** Both Incubator and standalone `--webhook-url` delivery block non-HTTP(S) schemes, cloud metadata endpoints, and link-local IPs.

---

## 8. Verifying HMAC-SHA256 Signatures (Custom Receivers)

When a webhook is configured with `--secret`, `spechatch` signs the raw JSON request body and sends:

- `X-Spechatch-Event`: event name (e.g. `spec.regressed`)
- `X-Spechatch-Signature`: `sha256=<hex_digest>`

Verify signatures in Python:

```python
import hashlib
import hmac


def verify_signature(raw_body: bytes, header_sig: str, secret: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header_sig)
```
