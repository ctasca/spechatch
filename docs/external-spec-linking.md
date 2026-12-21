# External Spec Linking (Jira, GitHub, GitHub Projects, Linear, Trackers & Incubator Sync)

> **Other guides:** [Getting Started](./getting-started.md) · [Complete Step-by-Step Guide](./step-by-step-guide.md) · [Methodology & Philosophy](./methodology-and-philosophy.md) · [Truth-Driven Lifecycle Engineering (TDLE)](./truth-driven-lifecycle-engineering.md) · [Incubator Setup](./incubator-setup.md) · [Webhooks & Notifications](./webhooks-and-notifications.md) · [CLI Reference](./cli-reference.md)

**External Spec Linking** (`E-0008`: specs `000115`, `000116`, `000117`) connects your Git-first SpecHatch specifications (`specs/*`, epics, bugfixes, hotfixes) to external issue trackers, pull requests, GitHub Projects, design files, documentation pages, and incident alerts — **100% offline-first** in local YAML frontmatter, with optional real-time **Incubator Server synchronization**, **JSON-body reverse lookups**, and **HMAC-SHA256 webhook notifications** (`spec.linked` & `spec.unlinked`).

---

## 1. Architecture Overview

External links live directly in each spec's YAML frontmatter (`links:`) as the Git-first Single Source of Truth, and optionally replicate to the Incubator Server's normalized `spec_links` table for fast cross-branch reverse lookups and real-time webhook notifications:

```mermaid
flowchart LR
    DEV["Developer / AI Agent<br/>spechatch link add | remove | list<br/>spechatch new --link"]
    FM["Git Frontmatter<br/>specs/.../specification.md<br/>links: [...]"]
    SURF["Local SDD Surfaces<br/>ROADMAP.md · search · understand<br/>summarize · changelog · verify<br/>security · attest · spechatch_context"]
    INC["Incubator Server (Optional)<br/>spec_links table (0012_spec_links)<br/>5 RBAC REST endpoints<br/>Atomic roadmap reconciliation"]
    WH["Webhook Notifier<br/>spec.linked / spec.unlinked<br/>Slack · Teams · Generic JSON · Custom"]

    DEV --> FM
    FM --> SURF
    DEV -- "auto_sync / --remote" --> INC
    INC --> WH
```

Key design principles:
- **Zero external API calls during local linking:** URL parsing, provider auto-detection, shorthand expansion (`PROJ-123`, `ENG-42`, `#42`), and validation run 100% offline.
- **No leaked credentials:** `spechatch link` and `spechatch security audit` reject URLs containing embedded userinfo (`user:pass@host`) or sensitive query parameters (`token`, `access_token`, `api_key`, `apikey`, `key`, `secret`, `password`, `passwd`, `auth`, `authorization`, `bearer`, `jwt`, `private_token`, `session`, `sid`).
- **Zero-query-parameter Incubator security:** Reverse lookup on the Incubator uses a JSON POST body (`POST /api/spechatch/v1/projects/{slug}/links/query`) so external refs and URLs never leak into HTTP access logs or proxy query strings.

---

## 2. Supported Providers, Kinds & Relations

### 2.1 All 13 Named Providers + `custom` Fallback

SpecHatch automatically detects the provider, kind, and canonical `ref` when you pass a full `https://` URL, or expands short refs when `trackers.<provider>` is configured in `spechatch.project.yml`:

| Category | Provider | Default Kind | Supported URL Patterns & Shorthand |
| :--- | :--- | :--- | :--- |
| **Issue & Code Trackers** | `jira` | `issue` | `https://<domain>.atlassian.net/browse/PROJ-123` · self-hosted `/browse/PROJ-123` · shorthand `PROJ-123` |
| | `github` | `issue` | Issues (`/owner/repo/issues/42`), PRs (`/owner/repo/pull/42`, `kind: pr`), **GitHub Projects** (`/orgs/<org>/projects/7`, `/users/<user>/projects/3`, `/owner/repo/projects/2`, `kind: project`) · shorthand `#42` |
| | `gitlab` | `issue` | Issues (`/-/issues/15`), Merge Requests (`/-/merge_requests/15`, `kind: mr`) · shorthand `#15`, `!15` |
| | `linear` | `issue` | `https://linear.app/<team>/issue/ENG-42/...` · shorthand `ENG-42` |
| | `azure-devops` | `issue` | `https://dev.azure.com/<org>/<proj>/_workitems/edit/123` · shorthand `AB#123` |
| | `shortcut` | `issue` | `https://app.shortcut.com/<org>/story/456` · shorthand `sc-456` |
| | `bitbucket` | `issue` | Issues (`/issues/12`), PRs (`/pull-requests/12`, `kind: pr`) · shorthand `#12` |
| | `youtrack` | `issue` | `https://<host>/issue/YT-99` · shorthand `YT-99` |
| **Docs, Design & Ops** | `confluence` | `doc` | `https://<domain>.atlassian.net/wiki/.../pages/<id>` |
| | `notion` | `doc` | `https://www.notion.so/...` / `https://<workspace>.notion.site/...` |
| | `figma` | `design` | `https://www.figma.com/file/...` / `/design/...` |
| | `sentry` | `incident` | `https://sentry.io/organizations/<org>/issues/<id>/` / `<org>.sentry.io/issues/<id>/` |
| | `pagerduty` | `incident` | `https://<subdomain>.pagerduty.com/incidents/<id>` |
| **Extensible Fallback** | `custom` | `custom` | Any valid `http://` or `https://` URL (internal trackers, RFC portals, runbooks) |

### 2.2 Link Kinds (`LinkKind`)

Every link carries a validated `kind`:
`issue` · `pr` · `mr` · `project` · `doc` · `design` · `incident` · `custom`

### 2.3 Relation Types (`LinkRelation`)

Every link declares how the spec relates to the external item (default: `tracks`):

| Relation | Meaning |
| :--- | :--- |
| `tracks` | Default — the spec and external ticket track the same deliverable |
| `implements` | The spec implements the requirement defined in the external ticket/doc |
| `fixes` | The spec/bugfix/hotfix resolves the external bug or incident |
| `blocks` | The spec blocks progress on the external item |
| `references` | Informational cross-reference (design spec, RFC, Confluence/Notion doc, GitHub Project board) |

---

## 3. Frontmatter Schema (`links:`)

Links are stored as a validated list under `links:` in the spec's primary Markdown file (e.g., `specs/000115-.../specification.md`, `specs/epics/E-0008-.../EPIC.md`, or `specs/bugfixes/BF-0001-...md`):

```yaml
---
id: '000115'
kind: spec
title: Local External Spec Linking
status: done
links:
  - provider: jira
    kind: issue
    ref: PROJ-123
    url: https://acme.atlassian.net/browse/PROJ-123
    title: External spec linking epic
    relation: implements
  - provider: github
    kind: project
    ref: acme/projects/7
    url: https://github.com/orgs/acme/projects/7
    relation: tracks
---
```

Duplicate `(provider, ref)` or duplicate normalized `url` entries on the same spec are rejected cleanly by `spechatch link add` and flagged by `spechatch verify`.

---

## 4. Configuring Tracker Shorthands (`spechatch.project.yml`)

To pass short tracker keys like `PROJ-123` or `ENG-42` instead of full URLs, add a `trackers:` block to `spechatch.project.yml`:

```yaml
trackers:
  jira:
    base_url: "https://acme.atlassian.net/browse/{ref}"
    ref_pattern: "^[A-Z][A-Z0-9_]+-\\d+$"   # optional regex override
  linear:
    base_url: "https://linear.app/acme/issue/{ref}"
  github:
    base_url: "https://github.com/acme/webapp/issues/{ref}"
```

Validation rules enforced by `TrackerConfig`:
- `base_url` must start with `http://` or `https://` and **must contain `{ref}`**.
- `ref_pattern` is optional; when omitted, SpecHatch applies its built-in per-provider regex (`PROJ-123` for Jira, `ENG-42` for Linear, `#42` for GitHub, `!15` for GitLab, `AB#123` for Azure DevOps, `sc-456` for Shortcut).

---

## 5. CLI Workflows (`spechatch link` & `spechatch new --link`)

### 5.1 Attach Links While Creating a Spec

```bash
# Attach one or more external URLs or configured tracker shorthands at creation time
spechatch new spec "OAuth2 Token Refresh" \
  --link PROJ-412 \
  --link https://github.com/orgs/acme/projects/7
```

### 5.2 Add, Remove & List Links on Existing Specs

```bash
# Add by full URL (auto-detects provider, kind, and canonical ref)
spechatch link add 000042 https://github.com/acme/repo/pull/108 --relation implements

# Add a GitHub Project board link
spechatch link add E-0008 https://github.com/orgs/acme/projects/7 \
  --title "Q4 Roadmap" --relation tracks

# Add by configured shorthand (expands via trackers.jira.base_url)
spechatch link add 000042 PROJ-412 --relation implements

# Remove by ref or URL
spechatch link remove 000042 PROJ-412
spechatch link remove 000042 https://github.com/acme/repo/pull/108

# List all external links across the repo
spechatch link list

# Filter by spec ID, provider, or reverse-lookup by external ref
spechatch link list 000042
spechatch link list --provider github
spechatch link list --ref PROJ-412 --json
```

### 5.3 Local vs. Remote Incubator Sync Flags

When `incubator.auto_sync` is enabled in `spechatch.project.yml`:
- `spechatch link add` and `spechatch link remove` update local frontmatter **and** sync the link to the Incubator Server automatically.
- Pass `--local` to skip remote calls (offline mode).
- Pass `--remote` on `spechatch link list` (e.g., `spechatch link list --ref PROJ-412 --remote`) to perform a **cross-branch reverse lookup** directly against the Incubator Server's `spec_links` table.

---

## 6. Cross-Surface SDD Integration

External links are first-class citizens across every SpecHatch surface:

| Surface | Behavior |
| :--- | :--- |
| **`specs/ROADMAP.md`** | Renders clickable Markdown links in the `Links` column whenever specs declare `links:` (regenerated via `spechatch roadmap sync`). |
| **`spechatch search`** | Supports `--link <ref>` and `--provider <provider>` filters alongside BM25 full-text search (e.g., `spechatch search --link PROJ-412`). |
| **`spechatch understand <id>`** | Displays linked tickets, PRs, GitHub Projects, and docs in both technical and non-technical briefs. |
| **`spechatch roadmap summarize`** | Includes linked external refs in executive, stakeholder, sprint, and release summaries. |
| **`spechatch changelog`** | Appends linked external refs alongside shipped spec entries in `CHANGELOG.md`. |
| **`spechatch verify`** | Validates link schema, detects duplicate links, and checks URL safety in `strict` mode. |
| **`spechatch security audit`** | Flags links with unsafe schemes (`javascript:`, `file://`), embedded credentials (`user:pass@`), or sensitive query keys (`?token=`, `?api_key=`). |
| **`spechatch attest`** | Embeds each spec's `links` array inside the SHA-256-hashed Release Truth Bundle (`specs.records[].links`). |
| **Native MCP (`spechatch_context`)** | Exposes `links` in spec context payloads so AI agents immediately see the governing Jira/Linear/GitHub items without extra tool calls. |

---

## 7. Incubator Server Integration & REST API (`000116`)

When using the optional FastAPI Incubator Server (`spechatch[incubator]`), Alembic migration **`0012_spec_links`** creates the normalized `spec_links` table (using `512`-char URL columns for full PostgreSQL, MySQL `utf8mb4`, and SQLite compatibility).

### 7.1 RBAC REST Endpoints (Zero Query Parameters)

All 5 endpoints live under `/api/spechatch/v1/projects/{slug}` and enforce standard project RBAC (`viewer` for reads/queries, `contributor`+ for writes):

| Method & Path | Role | Purpose |
| :--- | :--- | :--- |
| `GET /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` | `viewer` | List all external links attached to a single spec |
| `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` | `contributor` | Create or idempotently upsert an external link on a spec |
| `DELETE /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links/{link_id}` | `contributor` | Remove an external link by ID |
| `GET /api/spechatch/v1/projects/{slug}/links` | `viewer` | List all external links across the project |
| `POST /api/spechatch/v1/projects/{slug}/links/query` | `viewer` | **JSON-body reverse lookup** by `ref`, `provider`, `kind`, `spec_id`, or `url` |

Example reverse lookup request:

```bash
curl -X POST http://127.0.0.1:8787/api/spechatch/v1/projects/my-app/links/query \
  -H "Authorization: Bearer $SPECHATCH_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"ref": "PROJ-412", "provider": "jira"}'
```

### 7.2 Atomic Roadmap Reconciliation & `GET /context`

- **`POST /roadmap` & `POST /roadmap/bulk`:** Whenever a spec is synced with a `links` list, the Incubator atomically reconciles the `spec_links` table (inserting newly added links, updating changed metadata, and removing deleted links in the same transaction).
- **`GET /api/spechatch/v1/projects/{slug}/context`:** When `focus_spec` is requested, the response includes `focus_spec.links` so remote agents and CI pipelines receive external tracker context in one call.

---

## 8. Webhook Notifications (`spec.linked` & `spec.unlinked`) (`000117`)

The Incubator Server dispatches signed **HMAC-SHA256** webhook notifications whenever external links are added or removed — both via direct `POST`/`DELETE` calls to `/specs/{spec_id}/links` and via atomic reconciliation during `POST /roadmap` or `POST /roadmap/bulk`:

- **`spec.linked`** — fired when a new external link is attached to a spec. Idempotent no-op re-POSTs of an unchanged link do **not** emit duplicate notifications.
- **`spec.unlinked`** — fired when an external link is removed from a spec (via `DELETE` or roadmap reconciliation).

### 8.1 Template Placeholders & Payload Formats

All 4 Incubator webhook payload formats (**Generic JSON**, **Slack Block Kit**, **Microsoft Teams Adaptive Card**, and **Custom Template**) support the link event fields:

| Placeholder | Example Value |
| :--- | :--- |
| `{{provider}}` | `jira`, `github`, `linear` |
| `{{ref}}` | `PROJ-412`, `acme/projects/7` |
| `{{url}}` | `https://acme.atlassian.net/browse/PROJ-412` |
| `{{relation}}` | `implements`, `tracks`, `fixes` |

Example webhook subscription for link events:

```bash
spechatch webhooks add https://hooks.slack.com/services/... \
  --events spec.linked,spec.unlinked \
  --format slack \
  --secret "$WEBHOOK_SECRET"
```

See [Webhooks & Notifications](./webhooks-and-notifications.md) for full HMAC signature verification, retry backoff, and custom template syntax.

---

## 9. Bundled AI Agent Skill (`spechatch-link-spec`)

SpecHatch ships the bundled core skill **`spechatch-link-spec`** (localized in `en`, `it`, `es`, `fr`, `de`) via `spechatch agents sync`. It teaches your AI coding agent (Antigravity, Cursor, Claude Code, Codex, Copilot, Windsurf) to:
- Attach external tracker links when scaffolding or revising specs (`spechatch link add`, `spechatch new --link`).
- Resolve reverse lookups (`spechatch link list --ref <REF>` or `--remote`) when you mention a Jira key, Linear issue, GitHub PR, or GitHub Project URL in chat.
- Keep `specs/ROADMAP.md` and Incubator links synchronized without hand-editing generated tables.
