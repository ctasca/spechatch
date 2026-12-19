---
id: '000110'
kind: spec
title: Bundled Core Skill for Local Spec and Decision Search (spechatch-search)
status: done
version: 0.100.0
created: 2026-12-19 11:27
updated: '2026-12-19 11:41'
tests:
  required: true
  paths:
    - tests/test_agent_catalog.py
---

# 000110 — Bundled Core Skill for Local Spec and Decision Search (`spechatch-search`)

## 1. Intent & Problem

Spec `000106` added deterministic local search (`spechatch search <query>` CLI + `spechatch_context(query=...)` MCP), and Spec `000109` indexed `closed_reason` for `wont_fix`/`abandoned`/`deferred` specs. However, AI coding agents and developers do not yet have a bundled core skill (`/spechatch-search`) teaching them to reach for `spechatch search --json` (and its rich filters `--kind`, `--status`, `--epic`, `--section`, `--limit`) instead of reading all of `specs/ROADMAP.md` or grepping `specs/` blindly.

Following the established pattern of `spechatch-understand` (`000092`) and `spechatch-ask` (`000102`), adding `spechatch-search` as a compact, localized **core** skill across all 5 supported locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) gives both humans (`/spechatch-search`) and CLI/MCP agents a fast, token-efficient discovery workflow with zero MCP schema impact.

## 2. Scope & Non-Goals

### In Scope
- Register `spechatch-search` in `SKILL_CATALOG` (`category="core"`, default-enabled) and `render_skill` in `src/spechatch/agents.py`.
- Add `"spechatch-search"` to default `AgentsConfig.skills` in `src/spechatch/config.py`.
- Add localized `skill.spechatch-search.body` entries across all 5 locale files (`en-US.json`, `it-IT.json`, `es-ES.json`, `fr-FR.json`, `de-DE.json`) covering:
  1. Running `spechatch search "<query>" --json` (with `--kind`, `--status`, `--epic`, `--section`, `--limit`) as the primary local search workflow.
  2. When to use MCP `spechatch_context(query=...)` (quick read-only keyword + `kind`/`status` lookup) vs. CLI `spechatch search --json` (full filters including `--epic`, `--section`, `--limit`).
  3. Searching `DEC-*` decisions (`--kind decision`) and closed-spec rationales (`closed_reason` / `wont_fix`) before proposing changes.
  4. Opening only the matched spec/decision file(s) returned in `results[].path` to keep context tokens lean.
- Enable `spechatch-search` in SpecHatch's own `spechatch.project.yml` and sync `.agents/skills/spechatch-search/SKILL.md`.
- Update `README.md` and `docs/ai-agents-and-mcp.md` to list `spechatch-search` among the bundled core skills.
- Add automated tests in `tests/test_agent_catalog.py` verifying core registration, default inclusion, rendering across all 5 locales, and skill sync.

### Out of Scope
- Adding any new CLI flags or new MCP tools (the MCP server remains strictly 11/5 tools).
- Modifying `src/spechatch/search.py` scoring behavior.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `SKILL_CATALOG`, `AVAILABLE_SKILLS`, and default `AgentsConfig().skills`, **WHEN** inspected, **THEN** `"spechatch-search"` is registered with `category == "core"` and included in default `AgentsConfig().skills`.
- [x] **AC-2:** **GIVEN** all 5 supported locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `render_skill("spechatch-search", config, locale=loc)` is called, **THEN** each rendered skill includes valid quoted YAML frontmatter (`name: spechatch-search`), `spechatch search`, `--json`, `--kind`, `--status`, `--epic`, `--section`, `--limit`, and `spechatch_context`, with zero unresolved `{{...}}` placeholders and full key parity in `tests/test_i18n.py`.
- [x] **AC-3:** **GIVEN** a project running `spechatch skills sync`, **WHEN** `spechatch-search` is enabled, **THEN** `.agents/skills/spechatch-search/SKILL.md` is written cleanly and SpecHatch's own repository has `spechatch-search` enabled in `spechatch.project.yml` and synced on disk.
- [x] **AC-4:** **GIVEN** `README.md`, `docs/ai-agents-and-mcp.md`, and the full test suite, **WHEN** `make check` and `spechatch verify` run, **THEN** all docs integrity checks, i18n parity checks, MCP token budget checks, and unit tests pass with zero issues.

## 4. Edge Cases, Empty States & Error Handling

- **YAML frontmatter quoting (`HF-0014`):** `description` in `SKILL_CATALOG` must render cleanly through `_render_skill_frontmatter` with quoted YAML strings so colons or punctuation never break frontmatter parsers.
- **Token budget efficiency:** Keep `skill.spechatch-search.body` concise (~15–18 lines) and its frontmatter description compact (~15–20 words) so `spechatch doctor --tokens` always-on overhead stays minimal.
- **Locale key parity:** Adding `skill.spechatch-search.body` to all 5 locale JSON files preserves 100% key parity enforced by `tests/test_i18n.py`.

## 5. Clarifications / Open Questions

- None. Confirmed as a bundled **core** skill mirroring `spechatch-understand` and `spechatch-ask`.
