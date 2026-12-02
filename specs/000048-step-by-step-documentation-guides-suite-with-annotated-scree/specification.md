---
id: '000048'
kind: spec
title: Step-by-Step Documentation Guides Suite with Annotated Screenshots
status: done
version: 0.47.0
authors:
- ctasca
created: '2026-12-02 14:10'
updated: '2026-12-02 14:55'
files:
  - docs/methodology-and-philosophy.md
  - docs/getting-started.md
  - docs/ai-agents-and-mcp.md
  - docs/incubator-setup.md
  - docs/webhooks-and-notifications.md
  - docs/cli-reference.md
  - README.md
  - .gitignore
tests:
  required: true
  files:
    - tests/test_readme_docs.py
---

# 000048 — Step-by-Step Documentation Guides Suite with Annotated Screenshots

## 1. Intent & Problem

`README.md` serves as a comprehensive reference manual, but first-time users and teams adopting `spechatch` benefit from focused, step-by-step walkthrough guides with visual screenshots covering the five core adoption pillars:
1. SDD methodology & philosophy (`docs/methodology-and-philosophy.md` — team/agent sync, software engineering at the core, human-in-the-loop checkpoints, architecture blueprinting, BDD `GIVEN / WHEN / THEN` living docs, `specdriven.ai` + TDD + BDD roots, and canonical `Makefile`/`justfile` command entrypoints),
2. Local standalone SDD workflow (`docs/getting-started.md`),
3. AI agent packs & native MCP server setup (`docs/ai-agents-and-mcp.md`),
4. Multi-project Incubator server deployment, server-only `DATABASE_URL` security boundary, RBAC, and Docker (`docs/incubator-setup.md`),
5. Actionable webhooks & custom notification templates (`docs/webhooks-and-notifications.md`).

## 2. Scope & Non-Goals

### In Scope
- Curate and sanitize 11 high-value screenshots into `docs/images/`:
  - `human-checkpoint.png`
  - `roadmap-preview.png`, `spec-example.png`, `man-page-agents.png` (cropped to hide local tmux path)
  - `agents-catalog.png`, `mcp-server-tools.png`, `agent-sdd-workflow.png`
  - `incubator-db-tables.png`, `incubator-spec-ledger.png`, `incubator-test-ingest.png`
  - `teams-webhook-cards.png` (with organization name masked in the Teams footer)
- Add `spechatch-screenshots/` to `.gitignore` so raw local staging screenshots are never committed.
- Author the 5 guides under `docs/` with copy-pasteable commands, cross-links, explicit security boundaries (e.g., `SPECHATCH_DATABASE_URL` as an Incubator server/operator-only secret), and embedded screenshots.
- Add a prominent **Documentation Guides** section and TOC link in `README.md`.
- Extend `tests/test_readme_docs.py` to verify all 5 guides exist, `README.md` links to them, and every local image referenced in `docs/*.md` exists on disk.

### Out of Scope
- Static site generators (MkDocs, Docusaurus, Sphinx) — standard GitHub-rendered Markdown keeps zero extra build overhead.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the `docs/` directory, **WHEN** inspected, **THEN** `docs/methodology-and-philosophy.md`, `docs/getting-started.md`, `docs/ai-agents-and-mcp.md`, `docs/incubator-setup.md`, `docs/webhooks-and-notifications.md`, and `docs/cli-reference.md` all exist with complete walkthroughs, full CLI command/option coverage, and cross-links.
- [x] **AC-2:** **GIVEN** all image links (`![...](images/...)`) inside `docs/*.md`, **WHEN** verified by automated tests, **THEN** every referenced image exists in `docs/images/` and contains no exposed secrets, local paths, or unmasked organization names.
- [x] **AC-3:** **GIVEN** `README.md`, **WHEN** read by a new user, **THEN** it links cleanly to all 6 guides under `docs/` and `.gitignore` ignores `spechatch-screenshots/`.
- [x] **AC-4:** **GIVEN** `make check` and `spechatch verify`, **WHEN** executed, **THEN** all lint, typecheck, test (including new doc-integrity tests), and verification checks pass with 0 issues.
