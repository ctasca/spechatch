---
id: E-0015
kind: epic
title: 'Zero-CLI IDE Experience: Counterpart Skills and Rule Reflexes'
status: in_progress
version: 0.147.0
created: 2027-01-02 11:15
updated: '2027-01-02 11:36'
tests:
  required: true
  paths:
    - tests/test_agent_catalog.py
    - tests/test_agents_sync.py
    - tests/test_i18n.py
---

# E-0015 — Zero-CLI IDE Experience: Counterpart Skills and Rule Reflexes

## 1. Goal

Close the remaining CLI-to-Agent-Skill gap across SpecHatch's 56 top-level CLI commands (162 subcommand nodes) so IDE-first developers can operate SpecHatch almost entirely via natural-language prompts and slash commands (~97% Zero-CLI coverage) without blowing the always-on session token budget.

## 2. Scope & Non-Goals

### In Scope
- **Phase 1 (`000162`):** Add **`spechatch-workspace`** (`config *`, `agents *`/`market`/`import`/`push`/`pull`, `board`, `install-hooks`, `create makefile|justfile`, `setup self-update`) and **`spechatch-spec-ops`** (`promote`, `revise`, `revalidate`, `resolve`, `sync`, `bootstrap`) across all 5 locales, plus automatic `resolve` and `revalidate` reflexes in `spechatch-core`.
- **Phase 2 (`000163`):** Add opt-in **`spechatch-incubator-ops`** (`incubator *`, `admin *`, `webhook *`, `healthcheck`/`ping`, safe masked `secret` guidance) across all 5 locales, plus the *"never ask users to paste secrets in chat"* guardrail in `security-hygiene`.
- **Phase 3 (`000164`, `depends_on: [000162]`):** Refresh `AgentsConfig().skills` defaults (`spechatch-workspace`, `spechatch-spec-ops`, `spechatch-pull-request`, `spechatch-lessons`; demote legacy `spechatch-sync-cursor` to optional), update `spechatch-setup-wizard`, whitelist new core skills in `.gitignore` (`LL-0002`), and dogfood in `spechatch.project.yml`.

### Out of Scope
- Wrapping intentionally CLI/machine-only commands (`mcp`, `serve`, `completion`, `man`) in agent skills.
- Adding new Python CLI commands or altering the 11-tool MCP server surface budget.

## 3. Shared Architecture & Contracts

- **Intent-Grouped Skill Design:** Add 3 high-leverage intent-grouped skills (`SKILL_CATALOG`: `31 → 34`) rather than 1-to-1 per-command skills to keep always-on skill frontmatter well under the `4,000`-token workspace budget.
- **5-Locale Parity (`tests/test_i18n.py`):** Every new skill/rule key must exist in `en-US`, `it-IT`, `es-ES`, `fr-FR`, and `de-DE` with identical `{{placeholder}}` sets.
- **No Hardcoded Branches/Paths (`BUG-0019`):** All new bundled skills must use `{{project}}`, `{{specs_dir}}`, `{{roadmap_file}}`, `{{constitution_file}}`, `{{decisions_dir}}`, and `{{lessons_dir}}` — never hardcoded `` `main` ``, `` `develop` ``, `specs/ROADMAP.md`, or `specs/constitution.md`.
- **YAML Frontmatter Safety (`HF-0014`):** All rendered `SKILL.md` and rule `.md` files must parse cleanly via `yaml.safe_load()`.

## 4. Integration Acceptance Criteria

- [ ] **AC-1:** **GIVEN** child specs `000162`, `000163`, and `000164` are implemented, **WHEN** `render_skill()`, `render_rule_pack()`, and `spechatch agents sync` execute across all 5 locales, **THEN** `spechatch-workspace`, `spechatch-spec-ops`, and `spechatch-incubator-ops` render cleanly with 100% locale placeholder parity, zero `BUG-0019` path/branch regressions, and valid YAML frontmatter.
- [ ] **AC-2:** **GIVEN** a newly initialized repository or `spechatch` itself after `000164`, **WHEN** `spechatch doctor --tokens --skip-remote`, `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify` run, **THEN** all checks pass with 0 regressions and the always-on workspace token footprint stays well within the `4,000`-token budget.
