---
id: '000118'
kind: spec
title: Dedicated Guides for External Spec Linking and Truth-Driven Lifecycle Engineering
  (TDLE) with Multi-Locale Site and llms.txt Sync
status: done
version: '0.107.0'
depends_on:
- '000114'
- '000117'
created: 2026-12-21 14:01
updated: '2026-12-21 14:02'
tests:
  required: true
  paths:
  - tests/test_readme_docs.py
  - tests/test_ask.py
---

# 000118 — Dedicated Guides for External Spec Linking and Truth-Driven Lifecycle Engineering (TDLE) with Multi-Locale Site and llms.txt Sync

## 1. Intent & Problem

Two major SpecHatch capabilities recently shipped — **External Spec Linking** (Epic `E-0008`: `000115`, `000116`, `000117`) and **Truth-Driven Lifecycle Engineering (TDLE)** (`000114`, `HF-0020`) — are currently documented only as scattered subsections across `README.md`, `docs/methodology-and-philosophy.md`, `docs/cli-reference.md`, `docs/project-config-reference.md`, `docs/incubator-setup.md`, and `docs/webhooks-and-notifications.md`.

Because `spechatch ask` (and the bundled `spechatch-ask` skill) ranks documentation sections deterministically from `spechatch.dev`'s `guides/index.json` (and external LLMs discover guides through `llms.txt`), having no dedicated standalone guide for either capability weakens retrieval quality, scatters end-to-end workflows, and leaves localized users (`en`, `it`, `es`, `fr`) without complete, self-contained references.

This spec adds two comprehensive, 100%-coverage narrative guides under `docs/`, wires them into `README.md` and automated docs integrity tests, and synchronizes them — along with `guides/index.json` and `llms.txt` — across all four `spechatch-site` locales (`en`, `it`, `es`, `fr`).

## 2. Scope & Non-Goals

### In Scope
- **New Guide 1 — `docs/external-spec-linking.md`:** Complete end-to-end reference for External Spec Linking (`E-0008`), covering:
  - Architecture overview (local YAML frontmatter `links:`, `spechatch.project.yml` `trackers:`, Incubator `SpecLink` table & REST API, and webhook delivery).
  - All 13 named providers (`jira`, `github` including issues/PRs/GitHub Projects, `gitlab`, `linear`, `azure-devops`, `shortcut`, `bitbucket`, `youtrack`, `confluence`, `notion`, `figma`, `sentry`, `pagerduty`) plus `custom` fallback, with shorthand resolution rules and URL templates.
  - All 8 link kinds (`issue`, `pr`, `mr`, `project`, `doc`, `design`, `incident`, `custom`) and all 5 relation types (`implements`, `tracks`, `fixes`, `blocks`, `references`).
  - `spechatch.project.yml` `trackers.<provider>` configuration (`base_url` with `{ref}`, optional `ref_pattern`).
  - Complete CLI workflows: `spechatch link add`, `spechatch link remove`, `spechatch link list` (`--ref`, `--provider`, `--remote`, `--local`, `--json`), `spechatch new --link`, and auto-sync vs. local-only modes.
  - Cross-surface integration: `specs/ROADMAP.md` (`Links` column), `spechatch search` (`--link`, `--provider`), `spechatch understand`, `spechatch roadmap summarize`, `spechatch changelog`, `spechatch verify`, `spechatch security`, `spechatch attest`, and `spechatch_context` MCP tool.
  - Incubator Server integration: `SpecLink` schema (`0012_spec_links`), 5 RBAC REST endpoints (zero query params, JSON-body `POST /projects/{slug}/links/query`), atomic reconciliation on `POST /roadmap` & `POST /roadmap/bulk`, and `GET /context` `focus_spec.links`.
  - Webhook notifications: `spec.linked` & `spec.unlinked` events, idempotent no-op suppression, template placeholders (`{{provider}}`, `{{ref}}`, `{{url}}`, `{{relation}}`), and all 4 payload formats (Generic JSON, Slack, Teams Adaptive Card, Custom Template).
  - Bundled core skill `spechatch-link-spec` (all 5 locales) and agent workflow examples.
- **New Guide 2 — `docs/truth-driven-lifecycle-engineering.md`:** Complete end-to-end reference for Truth-Driven Lifecycle Engineering (TDLE) in SpecHatch (`000114`, `HF-0020`), covering:
  - TDLE philosophy and 8-pillar alignment matrix mapping TDLE principles to SpecHatch mechanisms.
  - Polyglot Anti-Fake-Green Static Test Linter (`verify.lint_tests`, `--lint-tests`, `src/spechatch/test_lint.py`): supported languages (Python AST, JS/TS, Go, Rust, PHP), all 3 rule categories (trivial/tautological assertions, empty/pass-only tests, unreasoned skip/xfail), inline escape hatch (`spechatch: allow-fake-green`), team-safe diff scoping (`--staged` / `--diff`), and configuration via `spechatch.project.yml` / `spechatch config`.
  - Deterministic SHA-256 Release Truth Bundle (`spechatch attest`, `--json`, `-o`, `--verify`): `spechatch-attestation/v1` schema, hashed artifacts (specs, constitution, decisions, ROADMAP, linked tests, external links), exit codes, and CI/CD attestation & verification recipes.
  - Composing TDLE with `enforcement.mode: strict`, `verify.live_spec_drift`, `spechatch test run --remote`, and CI quality gates.
- **Cross-links & Repository Guardrails:**
  - Add links to both new guides in `README.md` (keeping `README.md <= 320` lines) and cross-link from `docs/methodology-and-philosophy.md` and `docs/getting-started.md`.
  - Update `tests/test_readme_docs.py` to enforce presence, PyPI-safe GitHub links, and 100% key-topic coverage for both new guides.
  - Add deterministic `spechatch ask` retrieval tests in `tests/test_ask.py` verifying that queries about `spechatch link` (e.g., GitHub Projects, `spec.linked` webhooks, reverse lookup) and TDLE (e.g., `verify.lint_tests`, `spechatch attest`, anti-fake-green) rank the respective dedicated guides at the top.
- **Multi-Locale `spechatch-site` & `llms.txt` Sync (Sibling Repo `../spechatch-site`, executed after user confirmation):**
  - Register both new guides in `../spechatch-site/scripts/sync-docs.mjs` (`GUIDES`), `../spechatch-site/scripts/generate-guides-index.mjs` (`CANONICAL_ORDER`), and `../spechatch-site/astro.config.mjs` (localized sidebar entries for `en`, `it`, `es`, `fr`).
  - Run `npm run sync-docs` to sync English guides (including both new guides and the four E-0008 updated guides: `cli-reference.md`, `project-config-reference.md`, `incubator-setup.md`, `webhooks-and-notifications.md`).
  - Author full localized translations in `src/content/docs/{it,es,fr}/guides/external-spec-linking.md` and `src/content/docs/{it,es,fr}/guides/truth-driven-lifecycle-engineering.md` (and sync updated E-0008 sections across `it`, `es`, `fr`).
  - Run `npm run build` in `../spechatch-site` so `guides/index.json` and `llms.txt` are regenerated and include both new guides for all four locales: `public/guides/index.json` & `public/llms.txt`, `public/it/...`, `public/es/...`, and `public/fr/...`.

### Out of Scope
- Deploying `spechatch-site` to Cloudflare (`npm run deploy`) or pushing git branches to remote origins unless explicitly requested.
- Modifying CLI behavior, MCP tool schemas, or Incubator runtime endpoints (this spec is documentation, site indexing, and retrieval verification only).
- Adding new screenshots or VHS video clips.

## 3. Acceptance Criteria (BDD)

- [x] **AC-1:** **GIVEN** the `docs/` directory in the `spechatch` repository, **WHEN** inspecting `docs/external-spec-linking.md`, **THEN** the guide exists and documents all 13 named tracker providers (including `github` issues/PRs/GitHub Projects) plus `custom`, all 8 link kinds, all 5 relation types, `trackers:` config in `spechatch.project.yml`, `spechatch link add|remove|list` and `spechatch new --link`, cross-surface integrations, all 5 Incubator REST endpoints, `spec.linked`/`spec.unlinked` webhooks (with `{{provider}}`, `{{ref}}`, `{{url}}`, `{{relation}}`), and the `spechatch-link-spec` core skill.
- [x] **AC-2:** **GIVEN** the `docs/` directory in the `spechatch` repository, **WHEN** inspecting `docs/truth-driven-lifecycle-engineering.md`, **THEN** the guide exists and documents the TDLE alignment matrix, polyglot anti-fake-green test linting across all 5 languages (Python, JS/TS, Go, Rust, PHP), all 5 lint codes, `spechatch: allow-fake-green` / `allow-no-assert`, `--staged`/`--diff` team-safe scoping, `verify.lint_tests` / `--lint-tests`, `spechatch attest` / `--verify` (`schema_version: 1`), and CI/CD composition recipes.
- [x] **AC-3:** **GIVEN** `README.md` and `tests/test_readme_docs.py`, **WHEN** running `make test`, **THEN** `README.md` links to both new guides via PyPI-safe GitHub URLs while staying within the 320-line limit, and `tests/test_readme_docs.py` verifies both guides exist with zero broken relative links and full required-topic coverage.
- [x] **AC-4:** **GIVEN** a `guides/index.json` payload containing the new `external-spec-linking` and `truth-driven-lifecycle-engineering` guides, **WHEN** running `spechatch ask` queries for external spec linking (e.g., `"how do I link a spec to GitHub Projects or Jira?"`, `"spec.linked webhook"`) and TDLE (e.g., `"Truth-Driven Lifecycle Engineering"`, `"spechatch attest --verify"`, `"verify.lint_tests"`), **THEN** `tests/test_ask.py` verifies that the matching dedicated guide ranks `#1` with relevant section excerpts.
- [x] **AC-5:** **GIVEN** the sibling `../spechatch-site` repository, **WHEN** running `npm run sync-docs` and `npm run build` after translating both new guides into `it`, `es`, and `fr`, **THEN** the Astro/Starlight build succeeds with zero errors and both `external-spec-linking` and `truth-driven-lifecycle-engineering` appear in the sidebar, `guides/index.json`, and `llms.txt` for all four locales (`en`, `it`, `es`, `fr`).

## 4. Edge Cases, Empty States & Error Handling

- **`README.md` line budget (`<= 320` lines):** Adding links to two new guides must not push `README.md` over the 320-line guardrail enforced by `test_readme_stays_concise_and_has_seo_keywords`.
- **Relative Markdown link rewriting:** All internal cross-links inside `docs/external-spec-linking.md` and `docs/truth-driven-lifecycle-engineering.md` must use `./<slug>.md` so `sync-docs.mjs` rewrites them cleanly to `/guides/<slug>/` in Starlight without broken links.
- **No machine-specific paths:** Neither guide nor any spec/test file may contain local user home paths.
- **Locale fallback & parity:** Every new guide slug in `en` (`src/content/docs/guides/`) must have a matching translated file in `it/`, `es/`, and `fr/` so `generate-guides-index.mjs` emits localized titles, descriptions, headings, and `llms.txt` entries for all four locales without falling back or omitting entries.
- **Offline `spechatch ask` testing:** `tests/test_ask.py` must run 100% offline using local fixture/built index data without making live network calls to `spechatch.dev`.

## 5. Clarifications / Open Questions

- None. All guide filenames (`docs/external-spec-linking.md`, `docs/truth-driven-lifecycle-engineering.md`), site integration targets (`en`, `it`, `es`, `fr` + `guides/index.json` + `llms.txt`), and verification criteria are defined.
