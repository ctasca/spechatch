---
id: '000115'
kind: spec
title: Local External Spec Linking, Tracker Config, CLI, Reports, and Core Skill
status: done
version: '0.104.0'
epic_id: E-0008
created: 2026-12-21 12:45
updated: '2026-12-21 12:46'
files:
  - src/spechatch/links.py
  - src/spechatch/specs.py
  - src/spechatch/config.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - src/spechatch/roadmap.py
  - src/spechatch/roadmap_summarize.py
  - src/spechatch/understand.py
  - src/spechatch/search.py
  - src/spechatch/changelog.py
  - src/spechatch/verify.py
  - src/spechatch/security_audit.py
  - src/spechatch/mcp_server.py
  - src/spechatch/attest.py
  - src/spechatch/agents.py
  - .gitignore
  - docs/cli-reference.md
  - docs/project-config-reference.md
scope:
  - src/spechatch/links.py
  - src/spechatch/specs.py
  - src/spechatch/config.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - src/spechatch/roadmap.py
  - src/spechatch/roadmap_summarize.py
  - src/spechatch/understand.py
  - src/spechatch/search.py
  - src/spechatch/changelog.py
  - src/spechatch/verify.py
  - src/spechatch/security_audit.py
  - src/spechatch/mcp_server.py
  - src/spechatch/attest.py
  - src/spechatch/agents.py
  - .gitignore
  - docs/cli-reference.md
  - docs/project-config-reference.md
tests:
  required: true
  paths:
    - tests/test_links_and_cli.py
    - tests/test_links_surfaces.py
    - tests/test_agent_catalog.py
    - tests/test_cli_help_and_man.py
    - tests/test_mcp_server.py
---

# 000115 — Local External Spec Linking, Tracker Config, CLI, Reports, and Core Skill

## 1. Intent & Problem

Child Spec 1 of approved Epic **E-0008**. Teams and AI coding agents frequently track work across external issue trackers, pull/merge requests, design docs, and incident systems (Jira, GitHub, GitLab, Linear, Azure DevOps, Shortcut, Bitbucket, YouTrack, Confluence, Notion, Figma, Sentry, PagerDuty, or custom URLs), yet SpecHatch specifications currently have no first-class, validated way to link specs to those external references.

This specification delivers 100% local, offline-first external spec linking stored directly in Git Markdown frontmatter (`links:`) with zero external API keys required — along with tracker shorthand configuration, the `spechatch link` CLI, `spechatch new --link`, full integration across SpecHatch's local reports/search/security/context surfaces, and the bundled core `spechatch-link-spec` skill across all 5 locales.

## 2. Scope & Non-Goals

### In Scope
- **Frontmatter Schema (`ExternalLink`):**
  - Strict Pydantic `ExternalLink` model on `SpecFrontmatter.links` and `SpecRecord.links`: `provider`, `kind` (`issue | pr | mr | project | doc | design | incident | custom`), `ref`, `url`, optional `title`, and `relation` (`implements | tracks | fixes | blocks | references`, default `tracks`).
  - Strict `http://` / `https://` URL validation (rejects `javascript:`, `file:`, `data:`, etc.) and deduplication by normalized URL.
- **Deterministic Provider & Shorthand Parser (`src/spechatch/links.py`):**
  - Built-in URL parsers for all 13 providers (`jira`, `github` — including issues, PRs, and GitHub Projects v2/classic `/orgs/.../projects/<n>`, `/users/.../projects/<n>`, `/<owner>/<repo>/projects/<n>`, `gitlab`, `linear`, `azure-devops`, `shortcut`, `bitbucket`, `youtrack`, `confluence`, `notion`, `figma`, `sentry`, `pagerduty`) plus `custom` fallback for any valid `http(s)` URL.
  - Project tracker shorthand expansion via `trackers:` in `spechatch.project.yml` (`base_url` template with `{ref}` and optional `ref_pattern` regex), enabling short keys like `PROJ-123` to expand cleanly into canonical URLs.
- **Project Config (`trackers:` & `spechatch config`):**
  - `TrackerConfig` (`base_url`, optional `ref_pattern`) under `ProjectConfig.trackers: dict[str, TrackerConfig]`.
  - Support `spechatch config set|get|show|unset trackers.<provider>.*` and `spechatch config validate`.
- **CLI (`spechatch link` + `spechatch new --link`):**
  - `spechatch link add <spec_id...> <url_or_ref> [--provider ...] [--kind ...] [--relation ...] [--title ...] [--json]` (supports linking one or more specs in one invocation).
  - `spechatch link remove <spec_id...> <ref_or_url> [--json]`.
  - `spechatch link list [spec_id] [--provider ...] [--kind ...] [--ref ...] [--json]` (supports reverse lookup across all specs by external `ref`).
  - Repeatable `--link <url_or_ref>` on `spechatch new`.
  - Register `link` in `LOCAL_COMMANDS` and `src/spechatch/manpage.py`.
- **Surface Integration:**
  - `specs/ROADMAP.md` (`src/spechatch/roadmap.py`): render clickable external link refs when specs declare `links:`.
  - `spechatch roadmap summarize` (`src/spechatch/roadmap_summarize.py`): surface linked external refs in summaries.
  - `spechatch understand <id>` (`src/spechatch/understand.py`): surface linked issues, PRs, and docs in technical and non-technical briefs.
  - `spechatch search` & `spechatch_context` (`src/spechatch/search.py`, `src/spechatch/mcp_server.py`): index `ref`, `provider`, `title`, and `url` so searching `PROJ-123` finds owning specs, and include `links` in `spechatch_context(spec_id=...)` while keeping the MCP server strictly at `11` (`full`) / `5` (`core`) tools within existing schema character budgets.
  - `spechatch changelog` (`src/spechatch/changelog.py`): append clickable external refs to shipped changelog entries.
  - `spechatch verify` & `spechatch security audit` (`src/spechatch/verify.py`, `src/spechatch/security_audit.py`): flag unsafe URL schemes or credentials/tokens in link URLs/query strings (`token=`, `api_key=`, `secret=`, `password=`, `access_token=`, embedded `user:pass@`).
  - `spechatch attest` (`src/spechatch/attest.py`): include `links` refs in `SpecAttestation`.
- **Bundled Core Skill (`spechatch-link-spec`):**
  - Register `spechatch-link-spec` as a core skill in `src/spechatch/agents.py` localized across all 5 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), covering both local-only Git repositories and Incubator-backed team setups.
  - Add `!.agents/skills/spechatch-link-spec/` to `.gitignore` and sync `.agents/skills/spechatch-link-spec/SKILL.md`.
- **Docs:** Regenerate `docs/cli-reference.md` and document `trackers:` in `docs/project-config-reference.md`.

### Out of Scope
- Incubator database table (`spechatch_spec_links`), Alembic migration `0012_spec_links.py`, FastAPI endpoints, and `--remote` Incubator sync (deferred to **Child Spec 2** of `E-0008`).
- Webhook notifications (`spec.linked`, `spec.unlinked`) (deferred to **Child Spec 3** of `E-0008`).
- Live outbound API calls to Jira, GitHub, Linear, or other third-party services.
- Adding a 12th MCP tool.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a local SpecHatch repository with zero Incubator or API-key configuration, **WHEN** a user runs `spechatch link add 000001 000002 <url_or_ref>` for any of the 13 built-in providers or a `custom` URL (including shorthands configured via `trackers.<provider>.base_url`), **THEN** each target spec's frontmatter `links:` list is updated idempotently with auto-detected `provider`, `kind`, `ref`, and validated `url`.
- [x] **AC-2:** **GIVEN** `spechatch config set trackers.jira.base_url "https://acme.atlassian.net/browse/{ref}"`, **WHEN** `spechatch config get trackers.jira.base_url`, `spechatch config validate`, and `spechatch link add 000001 PROJ-123` execute, **THEN** `spechatch.project.yml` persists the tracker config, validation passes, and `PROJ-123` expands to `https://acme.atlassian.net/browse/PROJ-123` with `provider: jira` and `ref: PROJ-123`.
- [x] **AC-3:** **GIVEN** specs with linked external references, **WHEN** a user runs `spechatch link list --ref PROJ-123`, `spechatch search "PROJ-123"`, or `spechatch link remove 000001 PROJ-123`, **THEN** reverse lookups return every matching spec with link metadata, and `remove` cleanly deletes matching links without corrupting frontmatter.
- [x] **AC-4:** **GIVEN** a user running `spechatch new spec "OAuth" --link https://github.com/acme/app/issues/42`, **WHEN** the spec is scaffolded, **THEN** its initial frontmatter includes the parsed `ExternalLink` entry (`provider: github`, `kind: issue`, `ref: "#42"`).
- [x] **AC-5:** **GIVEN** specs with `links:`, **WHEN** `spechatch roadmap sync`, `spechatch roadmap summarize`, `spechatch understand <id>`, `spechatch changelog`, `spechatch attest`, and `spechatch_context(spec_id=...)` execute, **THEN** external link references are surfaced accurately across all outputs while keeping the MCP server strictly within `11` (`full`) / `5` (`core`) tools and schema budgets.
- [x] **AC-6:** **GIVEN** a spec containing an invalid URL scheme (e.g., `javascript:alert(1)`) or credentials/tokens in a link URL/query string (e.g., `?token=secret123` or `https://user:pass@host/...`), **WHEN** `spechatch verify` or `spechatch security audit` runs, **THEN** the unsafe link is flagged and fails strict verification.
- [x] **AC-7:** **GIVEN** the bundled core skill catalog and `.gitignore`, **WHEN** `spechatch agents sync` runs across any of the 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), **THEN** `spechatch-link-spec` is installed as a core skill covering both local-only and Incubator workflows and `.gitignore` preserves `.agents/skills/spechatch-link-spec/`.

## 4. Edge Cases, Empty States & Error Handling

- **Duplicate link add:** Adding the same URL (or shorthand expanding to the same URL) to a spec is idempotent (updates optional `title`/`relation` if explicitly provided, never creates duplicates).
- **Ambiguous shorthand without `trackers:` config:** Exit non-zero with a clear hint showing `spechatch config set trackers.<provider>.base_url "https://.../{ref}"` or passing a full `https://` URL.
- **Invalid `base_url` template missing `{ref}` or non-`http(s)` scheme:** Rejected by Pydantic `TrackerConfig` validation (`spechatch config validate` fails cleanly).
- **Unknown spec ID on `spechatch link add|remove|list`:** Exit non-zero with a clear error message naming the missing spec ID.
- **Specs with zero `links:`:** Existing `ROADMAP.md`, `changelog`, `understand`, and `summarize` formatting remains clean and backward-compatible with zero empty brackets or broken columns.
- **Cross-platform paths & UTF-8 titles:** Normalize paths to POSIX and serialize YAML with `allow_unicode=True`.

## 5. Clarifications / Open Questions

- None — all contracts, provider rules, config keys, and dual-mode skill requirements were approved in Epic `E-0008`.
