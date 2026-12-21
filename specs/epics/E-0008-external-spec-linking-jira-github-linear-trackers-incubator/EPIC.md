---
id: E-0008
kind: epic
title: External Spec Linking (Jira, GitHub, Linear, Trackers & Incubator Sync)
status: done
version: '0.106.0'
created: 2026-12-20 10:38
updated: '2026-12-21 13:40'
tests:
  required: true
  paths:
    - tests/test_links_and_cli.py
    - tests/test_links_surfaces.py
    - tests/test_incubator_spec_links.py
    - tests/test_spec_link_webhooks.py
---

# E-0008 — External Spec Linking (Jira, GitHub, Linear, Trackers & Incubator Sync)

## 1. Goal

Enable teams and AI coding agents to link one or more SpecHatch specifications (`spec`, `epic`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`) to external issue trackers, pull/merge requests, design docs, and incident records — **100% locally in Git with zero API keys required**, while seamlessly synchronizing to a normalized Incubator database table and REST API when a team server is enabled.

Linked external references become first-class metadata across the entire SpecHatch ecosystem: `spechatch link`, `spechatch new --link`, `specs/ROADMAP.md`, `spechatch roadmap summarize`, `spechatch understand`, `spechatch search`, `spechatch changelog`, `spechatch verify`, `spechatch security audit`, `spechatch_context`, and a bundled core **`spechatch-link-spec`** skill across all 5 locales.

## 2. Scope & Non-Goals

### In Scope
- **First-Class Frontmatter Schema (`links:`):** Strict Pydantic `ExternalLink` model on `SpecFrontmatter` (`provider`, `kind`, `ref`, `url`, optional `title`, optional `relation`) with deduplication and deterministic URL validation (`http://`/`https://` only).
- **Built-In Provider Parsers (13 providers + `custom` fallback):**
  - *Issue & Code Trackers:* `jira` (Cloud `*.atlassian.net/browse/KEY-123` & self-hosted via `trackers:` config), `github` (issues & PRs), `gitlab` (issues & MRs), `linear`, `azure-devops` (work items & PRs), `shortcut`, `bitbucket` (issues & PRs), `youtrack`.
  - *Docs, Design & Ops:* `confluence`, `notion`, `figma`, `sentry`, `pagerduty`.
  - *Extensible Fallback:* `custom` (any valid `http://` or `https://` URL).
- **Project Tracker Shorthand Config (`spechatch.project.yml` & `spechatch config`):** Optional `trackers:` block defining `base_url` templates (e.g., `https://acme.atlassian.net/browse/{ref}`) and optional `ref_pattern` so users can pass short keys (`PROJ-123`) instead of full URLs, manageable via `spechatch config set|get|show|unset trackers.<provider>.*` and validated by `spechatch config validate`.
- **CLI (`spechatch link` + `spechatch new --link`):**
  - `spechatch link add <spec_id...> <url_or_ref> [--provider ...] [--kind ...] [--relation ...] [--title ...] [--remote|--local]` (supports linking **one or more specs** in one command).
  - `spechatch link remove <spec_id...> <ref_or_url> [--remote|--local]`.
  - `spechatch link list [spec_id] [--provider ...] [--kind ...] [--ref ...] [--remote|--local] [--json]` (supports reverse lookup by external `ref`, e.g., `--ref PROJ-123`).
  - Repeatable `--link <url_or_ref>` option on `spechatch new`.
- **Bundled Core Skill (`spechatch-link-spec`):** Localized across all 5 languages (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), guiding AI agents on linking specs to external tickets/PRs and resolving reverse lookups when given a tracker key; un-ignored in this repo's `.gitignore` via `!.agents/skills/spechatch-link-spec/`.
- **Surface Integration:**
  - `specs/ROADMAP.md` (clickable link refs column).
  - `spechatch roadmap summarize` (include linked ticket/PR refs in sprint, release, and executive summaries).
  - `spechatch understand <id>` (surface linked issues, PRs, and docs in technical & non-technical briefs).
  - `spechatch search` & `spechatch_context(query=...)` (index `ref`, `provider`, `title`, `url` so searching `PROJ-123` locates all owning specs).
  - `spechatch changelog` (append clickable external refs to shipped entries alongside parent epic refs).
  - `spechatch verify` & `spechatch security audit` (reject non-`http(s)` schemes and warn/fail on accidental tokens/secrets in link query strings).
- **Incubator Storage, API & Sync:**
  - Dedicated normalized SQLModel table `spechatch_spec_links` (Alembic migration `0012_spec_links.py`) with unique `(project_id, spec_id, url)` and index on `(project_id, provider, ref)`.
  - Dedicated FastAPI endpoints under `/api/spechatch/v1/projects/{slug}/...` for per-spec CRUD (`POST`/`GET`/`DELETE .../specs/{id}/links`), project-wide listing (`GET .../links`), and JSON-body reverse lookup (`POST .../links/query`, no query parameters).
  - Automatic link sync during `POST /roadmap` and `POST /roadmap/bulk` (`spechatch roadmap sync --remote`).
- **Webhook Notifications (`spec.linked`, `spec.unlinked`):**
  - Register `spec.linked` and `spec.unlinked` in the Incubator webhook event catalog so team webhooks subscribed to those specific events (or wildcard `*`) receive HMAC-SHA256 signed notifications in `json`, `slack`, `discord`, and `teams` formats (with spec ID, provider, ref, clickable URL, relation, and actor).
- **MCP Tool Budget Compliance:** Preserve the strict `11` (`full`) / `5` (`core`) MCP tool count and schema character budgets (`<= 18,500` / `<= 8,500`) by surfacing `links` through existing `spechatch_context` and `spechatch_new_spec` / `spechatch_spec_lifecycle` tools rather than adding a 12th MCP tool.

### Out of Scope
- Live outbound API calls to Jira, GitHub, Linear, or other third-party APIs (no external OAuth flows, no live ticket status polling, no automated PR/issue comment posting in this epic).
- Two-way sync or automatic spec creation from inbound Jira/GitHub webhooks (can be explored in a future epic).
- Modifying the `11` (`full`) / `5` (`core`) MCP tool count.

## 3. Shared Architecture & Contracts

### Frontmatter Contract (`SpecFrontmatter.links`)
```yaml
links:
  - provider: jira            # jira | github | gitlab | linear | azure-devops | shortcut | bitbucket | youtrack | confluence | notion | figma | sentry | pagerduty | custom
    kind: issue               # issue | pr | mr | doc | design | incident | custom
    ref: PROJ-123             # short display key (e.g., PROJ-123, #42, !17)
    url: https://acme.atlassian.net/browse/PROJ-123
    title: "Add OAuth login"  # optional human-readable label
    relation: implements      # implements | tracks | fixes | blocks | references (default: tracks)
```

### Project Config Contract (`spechatch.project.yml`)
```yaml
trackers:
  jira:
    base_url: "https://acme.atlassian.net/browse/{ref}"
    ref_pattern: "^[A-Z][A-Z0-9]+-\\d+$"   # optional; sensible default per provider
  linear:
    base_url: "https://linear.app/acme/issue/{ref}"
```

### Local-Only vs. Incubator Mode Contract
- **Non-Incubator (default / `--local`):** `spechatch link add|remove|list`, `spechatch new --link`, reports, search, and verification operate 100% locally on Git Markdown frontmatter with zero network calls and zero `[incubator]` optional dependencies.
- **Incubator Auto-Sync (`SPECHATCH_INCUBATOR_AUTO_SYNC=true`):** `spechatch link add|remove` updates local frontmatter first, then syncs to the Incubator — gracefully warning and continuing locally if the server is unreachable (matching `new`, `promote`, and `roadmap sync`; pass `--local` to opt out).
- **Explicit `--remote`:** Forces Incubator sync or cross-branch query (e.g., `spechatch link list --remote --ref PROJ-123`) and fails fast if Incubator URL/API key is unconfigured or unreachable.
- **Core Skill (`spechatch-link-spec`):** Explicitly covers both local-only Git repositories and Incubator-backed team setups.

### Incubator Table & API Contract
- **Table:** `<table_prefix>spec_links` (`id`, `project_id`, `spec_id`, `provider`, `kind`, `ref`, `url`, `title`, `relation`, `created_by`, `created_at`).
- **Endpoints:**
  - `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` (`developer+`, idempotent on `(project_id, spec_id, url)`)
  - `GET /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links` (`viewer+`)
  - `DELETE /api/spechatch/v1/projects/{slug}/specs/{spec_id}/links/{link_id}` (`developer+`)
  - `GET /api/spechatch/v1/projects/{slug}/links` (`viewer+`, list all project links, no query parameters)
  - `POST /api/spechatch/v1/projects/{slug}/links/query` (`viewer+`, cross-branch reverse lookup & filtering via JSON body: `ref`, `provider`, `kind`, `spec_id`, `url`)
- **Bulk Sync:** `POST /projects/{slug}/roadmap` and `POST /projects/{slug}/roadmap/bulk` accept optional `links` per spec row and reconcile `<table_prefix>spec_links` atomically.

### Planned Child Spec Breakdown
1. **Child Spec 1 — Local External Spec Linking, CLI, Reports & Core Skill:**
   - `ExternalLink` model in `SpecFrontmatter`, `trackers:` config schema (with `spechatch config set|get|show|unset trackers.<provider>.*` support & tests), deterministic URL/shorthand parser for all 13 providers + `custom`.
   - `spechatch link add|remove|list` CLI (multi-spec support + reverse lookup) and `spechatch new --link`.
   - Integration into `ROADMAP.md`, `roadmap summarize`, `understand`, `search`, `changelog`, `verify`, `security audit`, and `spechatch_context`.
   - Bundled core skill `spechatch-link-spec` across all 5 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`) and add `!.agents/skills/spechatch-link-spec/` to `.gitignore`.
2. **Child Spec 2 — Incubator `spec_links` Table, REST API, Reverse Lookup & Remote Sync:**
   - Alembic migration `0012_spec_links.py` (PostgreSQL, MySQL/MariaDB, SQLite).
   - FastAPI CRUD + project-wide `GET .../links` & `POST .../links/query` reverse-lookup endpoints with RBAC enforcement.
   - `spechatch link add|remove|list --remote` + automatic link reconciliation during `spechatch roadmap sync --remote` + Incubator context surfacing.
3. **Child Spec 3 — Webhook Notifications for External Spec Linking (`spec.linked` & `spec.unlinked`):**
   - Register `spec.linked` and `spec.unlinked` in the Incubator webhook event registry and `spechatch webhook` CLI validation.
   - Dispatch HMAC-SHA256 signed notifications to webhooks subscribed to `spec.linked`, `spec.unlinked`, or wildcard `*` across all supported formats (`json`, `slack`, `discord`, `teams`), including spec ID, title, provider, ref, clickable URL, relation, and actor, with delivery logging and tests.

## 4. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project using SpecHatch in local-only mode (no Incubator, no external API keys), **WHEN** a user runs `spechatch link add 000001 000002 <url_or_ref>` for any of the 13 built-in providers or a `custom` URL, **THEN** each target spec's frontmatter `links:` list is updated idempotently with auto-detected `provider`, `kind`, `ref`, and validated `url` (expanding configured `trackers.<provider>.base_url` shorthands when provided).
- [x] **AC-2:** **GIVEN** specs with linked external references, **WHEN** a user runs `spechatch link list --ref <ref>` or `spechatch search "<ref>"`, **THEN** SpecHatch returns every matching spec with its link metadata, and `spechatch link remove` cleanly removes matching links without corrupting frontmatter.
- [x] **AC-3:** **GIVEN** specs with `links:`, **WHEN** `spechatch roadmap sync`, `spechatch roadmap summarize`, `spechatch understand <id>`, and `spechatch changelog` execute, **THEN** clickable external link references are rendered accurately across `specs/ROADMAP.md`, summaries, understand briefs, and `CHANGELOG.md`.
- [x] **AC-4:** **GIVEN** a spec containing an invalid URL scheme (e.g., `javascript:...`) or credentials/tokens in a link query string, **WHEN** `spechatch verify` or `spechatch security audit` runs, **THEN** the unsafe link is flagged and fails strict verification.
- [x] **AC-5:** **GIVEN** a project connected to the Incubator server, **WHEN** `spechatch link add|remove --remote` or `spechatch roadmap sync --remote` runs, **THEN** `<table_prefix>spec_links` is reconciled atomically via the Incubator REST API, `POST /api/spechatch/v1/projects/{slug}/links/query` returns matching specs across branches via JSON body without query parameters, and RBAC (`developer+` write / `viewer+` read) is enforced.
- [x] **AC-6:** **GIVEN** team webhooks subscribed to `spec.linked`, `spec.unlinked`, or wildcard `*`, **WHEN** a developer links or unlinks an external reference via the Incubator API or `spechatch link --remote`, **THEN** matching webhooks receive HMAC-SHA256 signed notifications formatted for `json`, `slack`, `discord`, or `teams` (including spec ID, provider, ref, URL, relation, and actor) while non-subscribed webhooks are skipped.
- [x] **AC-7:** **GIVEN** the bundled core skill catalog and native MCP server, **WHEN** `spechatch agents sync` and `spechatch mcp` run, **THEN** `spechatch-link-spec` is installed as a core skill in all 5 locales and the MCP server remains within its `11` (`full`) / `5` (`core`) tool count and character budgets while surfacing `links` in `spechatch_context`.
