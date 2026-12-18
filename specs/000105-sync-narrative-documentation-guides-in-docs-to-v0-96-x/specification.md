---
id: '000105'
kind: spec
title: Sync Narrative Documentation Guides in docs/ to v0.96.x
status: done
version: 0.96.1
created: 2026-12-18 09:38
updated: '2026-12-18 09:42'
tests:
  required: true
  paths:
    - tests/test_readme_docs.py
---

# 000105 — Sync Narrative Documentation Guides in `docs/` to `v0.96.x`

## 1. Intent & Problem

Several narrative guides in `docs/` (which serve as the upstream source for `spechatch-site` via `npm run sync-docs`) have fallen behind `v0.96.0`:

- `docs/webhooks-and-notifications.md` (last updated Dec 2) omits `decision.*` events, batched test regression/recovery digests (`SPECHATCH_WEBHOOK_BATCH_THRESHOLD`), and the new `roadmap.summarized` event (`--notify`, `--webhook <id>`, standalone `--webhook-url`, `--since`, `--sort`, `--mode`).
- `docs/getting-started.md` (Dec 14) still references the legacy `29-pack catalog` and `15-tool native MCP server`, and omits `spechatch doctor --tokens`, `spechatch understand`, `spechatch ask`, and the Setup Wizard's Makefile/justfile `--append` flow.
- `docs/ai-agents-and-mcp.md` (Dec 16) still states `31 bundled packs (12 skills + 19 rule packs)` instead of `36 bundled packs (17 skills + 19 rule packs)` and omits the newer core skills (`spechatch-understand`, `spechatch-roadmap-summarize`, `spechatch-decisions`, `spechatch-ask`) and optional `spechatch-hatch`.
- `docs/methodology-and-philosophy.md` (Dec 2) still references `29-pack catalog` and `15-tool MCP server` in its closing navigation links.

Because `spechatch-site`'s `sync-docs` script copies directly from `spechatch/docs/`, stale content here risks downgrading the published documentation site.

## 2. Scope & Non-Goals

### In Scope
- Update `docs/webhooks-and-notifications.md` with `decision.*` events, batched test regression/recovery digests (`SPECHATCH_WEBHOOK_BATCH_THRESHOLD`), and `roadmap.summarized` delivery (`--notify`, `--webhook <id>`, standalone `--webhook-url`, `--webhook-format`, `--webhook-secret`, `--since`, `--sort`, `--mode`).
- Update `docs/getting-started.md` with accurate 36-pack / 11-tool MCP references, `spechatch doctor --tokens`, `spechatch understand`, `spechatch ask`, and Setup Wizard Makefile/justfile `--append` support.
- Update `docs/ai-agents-and-mcp.md` with the 36-pack catalog (`17 skills + 19 rule packs`), all 7 core skills (`spechatch-understand`, `spechatch-roadmap-summarize`, `spechatch-decisions`, `spechatch-ask`, etc.), optional `spechatch-hatch`, and the 11-tool (`full`) / 5-tool (`core`) MCP breakdown + `touched_files` prioritization.
- Update `docs/methodology-and-philosophy.md` closing links to reflect the 36-pack catalog and 11-tool MCP server.
- Add a lightweight regression test in `tests/test_readme_docs.py` asserting that `docs/` guides do not contain stale `29-pack`, `31 bundled packs`, or `15-tool` strings and that `docs/webhooks-and-notifications.md` documents `roadmap.summarized`.

### Out of Scope
- Syncing or deploying `spechatch-site` (deferred to a separate follow-up after this spec lands in `spechatch`).
- Changing any CLI behavior, MCP schemas, or Python runtime code.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** `docs/webhooks-and-notifications.md`, **WHEN** a reader inspects supported events and CLI workflows, **THEN** it accurately documents `decision.*` events, batched test regression/recovery digests (`SPECHATCH_WEBHOOK_BATCH_THRESHOLD`), and `roadmap.summarized` delivery via both Incubator (`--notify`, `--webhook <id>`) and standalone Git-only mode (`--webhook-url`, `--webhook-format`, `--webhook-secret`, `--since`, `--sort`, `--mode`).
- [x] **AC-2:** **GIVEN** `docs/getting-started.md`, **WHEN** a reader follows the onboarding and local SDD workflow, **THEN** it documents `spechatch doctor --tokens`, `spechatch understand`, `spechatch ask`, Setup Wizard Makefile/justfile `--append` shortcuts, and references the 36-pack catalog and 11-tool native MCP server.
- [x] **AC-3:** **GIVEN** `docs/ai-agents-and-mcp.md`, **WHEN** a reader checks the bundled catalog and MCP server reference, **THEN** it accurately lists **36 bundled packs** (17 skills + 19 rule packs), all 7 core skills (`spechatch-driven-development`, `spechatch-context`, `spechatch-sync-cursor`, `spechatch-understand`, `spechatch-roadmap-summarize`, `spechatch-decisions`, `spechatch-ask`), optional `spechatch-hatch`, and the 11-tool `full` / 5-tool `core` MCP profiles.
- [x] **AC-4:** **GIVEN** `docs/methodology-and-philosophy.md`, **WHEN** a reader checks the closing links, **THEN** no stale `29-pack` or `15-tool` references remain.
- [x] **AC-5:** **GIVEN** `tests/test_readme_docs.py`, **WHEN** `make test` runs, **THEN** an automated regression test verifies that `docs/` contains no stale `29-pack`, `31 bundled packs`, or `15-tool` strings and that `docs/webhooks-and-notifications.md` documents `roadmap.summarized`, `--webhook`, and `--webhook-url`.

## 4. Edge Cases, Empty States & Error Handling

- **Relative links:** All cross-guide Markdown links inside `docs/*.md` must remain valid relative links (`./...md`) so both GitHub browsing and `spechatch-site`'s `sync-docs.mjs` link rewriter work cleanly.
- **No broken image paths:** Preserve all existing `./images/...` references untouched.

## 5. Clarifications / Open Questions

- None. All target guides and documentation updates are clearly scoped.
