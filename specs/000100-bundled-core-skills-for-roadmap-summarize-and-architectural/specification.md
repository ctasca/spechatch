---
id: '000100'
kind: spec
title: Bundled Core Skills for Roadmap Summarize and Architectural Decisions (spechatch-roadmap-summarize
  & spechatch-decisions)
status: done
version: 0.92.0
created: 2026-12-17 09:51
updated: 2026-12-17 10:11
tests:
  required: true
  links:
    - tests/test_agent_catalog.py
---

# 000100 — Bundled Core Skills for Roadmap Summarize and Architectural Decisions (spechatch-roadmap-summarize & spechatch-decisions)

## 1. Intent & Problem

Spec `000092` proved how effective pairing a deterministic CLI evidence command (`spechatch understand <ID> --format json`) with an on-demand core skill (`/spechatch-understand`) is: the CLI guarantees grounded facts with zero hallucination, while the LLM adapts tone and format to the user's prompt.

Two flagship SpecHatch workflows currently lack dedicated core skills:
1. **Portfolio & Release Summarization (`spechatch roadmap summarize`):** The deterministic CLI outputs structured JSON/Markdown across epics, specs, versions, timeframes, and decisions, but users cannot invoke `/spechatch-roadmap-summarize` in chat to generate a grounded weekly exec brief, Slack/Teams release note, or sprint engineering digest.
2. **Architectural Decision Memory (`spechatch decisions`):** Teams need an on-demand `/spechatch-decisions` skill so agents can reliably answer *"why did we choose X over Y?"* from `spechatch decisions list --json` / `show`, record new `DEC-*` entries with explicit `rejected` alternatives and `scope` globs (`spechatch decisions add`), and supersede or deprecate stale decisions (`spechatch decisions supersede|deprecate`).

Because skills load on demand (only a ~35–45 token metadata entry sits in the skill index), adding these two core skills delivers major daily prompt ergonomics with negligible context overhead.

## 2. Scope & Non-Goals

### In Scope
- Registering two new `tier="core"` bundled skills in `SKILL_CATALOG` (`src/spechatch/agents.py`):
  - **`spechatch-roadmap-summarize`:** Grounded in `spechatch roadmap summarize --format json` (supporting `--audience`, `--since`, `--version`, `--epic`, `--include-decisions`), guiding the agent to synthesize executive, PM/stakeholder, release-note, or engineering summaries strictly from deterministic data (and pointing to `spechatch changelog` for release changelogs when requested).
  - **`spechatch-decisions`:** Grounded in `spechatch decisions list --json`, `spechatch decisions show <DEC-ID>`, `spechatch decisions add`, `spechatch decisions supersede`, and `spechatch decisions deprecate`, guiding the agent to inspect existing decisions before proposing architectural changes, answer "why" questions with rejected alternatives, and record/supersede decisions with file-scope globs.
- Including both `"spechatch-roadmap-summarize"` and `"spechatch-decisions"` in `AgentsConfig.skills` default factory (`src/spechatch/config.py`) so all newly initialized projects receive them automatically.
- Updating `render_skill()` in `src/spechatch/agents.py` to render both skills via the i18n locale catalog with `{{project}}` interpolation and `<!-- managed-by: spechatch -->` marker.
- Adding localized `skill.spechatch-roadmap-summarize.body` and `skill.spechatch-decisions.body` strings across all 5 supported locales (`en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`) in `src/spechatch/locales/*.json`.
- Adding both skills to `spechatch.project.yml` and running `spechatch agents sync` so `.agents/skills/spechatch-roadmap-summarize/SKILL.md` and `.agents/skills/spechatch-decisions/SKILL.md` are synced in this repository.
- Updating `tests/test_agent_catalog.py` (catalog counts + dedicated assertions for both new core skills across all 5 locales, default `AgentsConfig().skills`, and `spechatch agents sync`).

### Out of Scope
- Modifying the underlying `spechatch roadmap summarize` or `spechatch decisions` CLI commands or JSON schemas.
- Adding new MCP tools (the 11-tool MCP surface and `000094` token budget remain unchanged).
- Promoting `spechatch-hatch` or other optional methodology skills to `tier="core"`.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** `SKILL_CATALOG` and `AVAILABLE_SKILLS` in `src/spechatch/agents.py`, **WHEN** the catalog is inspected, **THEN** both `"spechatch-roadmap-summarize"` and `"spechatch-decisions"` are registered with `kind="skill"` and `tier="core"` (bringing `SKILL_CATALOG` from `13` to `15` entries and `list_catalog("all")` from `32` to `34`).
- [x] **AC-2:** **GIVEN** a newly initialized `AgentsConfig()` (or `spechatch init`), **WHEN** `config.agents.skills` is inspected, **THEN** it includes both `"spechatch-roadmap-summarize"` and `"spechatch-decisions"` alongside the existing core skills.
- [x] **AC-3:** **GIVEN** each of the 5 supported locales (`en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`), **WHEN** `render_skill("spechatch-roadmap-summarize", cfg, locale=loc)` and `render_skill("spechatch-decisions", cfg, locale=loc)` are called, **THEN** both render valid `SKILL.md` documents containing `name:`, `description:`, `<!-- managed-by: spechatch -->`, `{{project}}` interpolation, and grounded CLI command instructions (`spechatch roadmap summarize` / `spechatch decisions`) in the target language.
- [x] **AC-4:** **GIVEN** a project running `spechatch agents sync`, **WHEN** synced to disk, **THEN** `.agents/skills/spechatch-roadmap-summarize/SKILL.md` and `.agents/skills/spechatch-decisions/SKILL.md` are written cleanly, and `spechatch verify` / `spechatch doctor --skip-remote` pass with `0` findings.
- [x] **AC-5:** **GIVEN** the updated catalog, locales, and synced workspace skills, **WHEN** `tests/test_agent_catalog.py`, `tests/test_i18n.py`, and `make test` execute, **THEN** all tests pass with `0` failures and zero locale parity drift.

## 4. Edge Cases, Empty States & Error Handling

- **Empty roadmap or zero decisions:** Both skill instructions explicitly direct the agent to stay strictly grounded — if `spechatch roadmap summarize --format json` returns zero matching specs for a filter or `spechatch decisions list --json` returns `[]`, report that clearly instead of inventing items.
- **Locale key parity:** All 5 `src/spechatch/locales/*.json` files must contain both `skill.spechatch-roadmap-summarize.body` and `skill.spechatch-decisions.body` with `{{project}}` so `tests/test_i18n.py` and `tests/test_agent_catalog.py` stay 100% in sync.
- **No always-on token bloat:** Both additions are on-demand skills (`SKILL.md`), not always-on rules (`.agents/rules/*.md`), so `spechatch doctor --tokens` static always-on rule overhead remains `0` additional tokens.

## 5. Clarifications / Open Questions

- None. Both skills follow the exact pattern established by `spechatch-understand` (Spec `000092`).
