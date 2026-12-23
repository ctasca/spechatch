---
id: '000130'
kind: spec
title: Add Optional spechatch-blueprint Skill Across All 5 Locales
status: done
version: 0.119.0
created: 2026-12-23 13:32
updated: '2026-12-23 13:42'
tests:
  required: true
  files:
    - tests/test_agent_catalog.py
    - tests/test_i18n.py
---

# 000130 — Add Optional spechatch-blueprint Skill Across All 5 Locales

## 1. Intent & Problem

SpecHatch currently ships `spechatch-hatch` (optional `methodology` tier) to guide AI agents through **brownfield** onboarding (discovering existing code surfaces → starter draft specs), and `spechatch-driven-development` for implementing individual specs. However, there is no dedicated skill guiding greenfield or major-initiative **architecture blueprinting** — turning a rough product idea into a structured `blueprint.md` (`spechatch create blueprint`), recording durable trade-offs as `DEC-*` architectural decisions, and decomposing the blueprint's phases into Epics and dependency-ordered child Specs.

Adding an optional **`spechatch-blueprint`** skill (`tier="methodology"`) across all 5 locales provides clean symmetry with `spechatch-hatch` while adding zero token overhead to default `core` sessions.

## 2. Scope & Non-Goals

### In Scope
- Register `spechatch-blueprint` in `SKILL_CATALOG` (`kind="skill"`, `tier="methodology"`) and `AVAILABLE_SKILLS` in `src/spechatch/agents.py` (opt-in only — not enabled by default in `AgentsConfig().skills`).
- Add `skill.spechatch-blueprint.body` across all 5 locale JSON catalogs (`en-US`, `de-DE`, `es-ES`, `fr-FR`, `it-IT`) covering the 5-step greenfield/initiative workflow:
  1. Orient against `specs/constitution.md` and active `DEC-*` decisions (`spechatch_context` / `spechatch decisions list`).
  2. Scaffold the architecture document via `spechatch create blueprint "<name>"` (with `--output` / `--template` / `--force` guidance).
  3. Collaboratively populate Goals/Non-Goals, System Architecture, Data Contracts, Repo Layout, and Security/Sandbox guardrails, capturing ambiguities explicitly.
  4. Record durable architectural trade-offs and rejected alternatives via `spechatch decisions add` (`DEC-*`).
  5. Decompose roadmap phases into Epics (`spechatch new epic`) and dependency-ordered child Specs (`spechatch new spec --epic E-XXXX --depends-on ...` / `spechatch_new_spec`), then sync `specs/ROADMAP.md` (`spechatch_roadmap_sync`).
- Support installation and syncing via `spechatch agents add spechatch-blueprint` + `spechatch agents sync`.
- Add unit tests in `tests/test_agent_catalog.py` verifying catalog registration, optional tier, valid YAML frontmatter, rendering in all 5 locales, and `agents add` + `agents sync` end-to-end.

### Out of Scope
- Enabling `spechatch-blueprint` by default in `core` `AgentsConfig().skills` (must remain opt-in to protect default AI context token budgets).
- Modifying `spechatch create blueprint` CLI flags or `src/spechatch/blueprint.py` (already modernized in `000129`).
- Adding new MCP tools (preserves `11 full / 5 core` MCP tool budget).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `SKILL_CATALOG` and `AVAILABLE_SKILLS` in `src/spechatch/agents.py`, **WHEN** inspected, **THEN** `spechatch-blueprint` is registered with `kind="skill"` and `tier="methodology"`, and is **not** included in default `AgentsConfig().skills`.
- [x] **AC-2:** **GIVEN** all 5 locale catalogs (`en-US`, `de-DE`, `es-ES`, `fr-FR`, `it-IT`), **WHEN** `render_skill("spechatch-blueprint", cfg, locale=loc)` is called, **THEN** every locale renders valid YAML frontmatter (`name: spechatch-blueprint`), preserves 100% key and `{{placeholder}}` parity, and references `spechatch create blueprint`, `spechatch decisions add`, `spechatch new epic`, `spechatch new spec`, and `spechatch_roadmap_sync`.
- [x] **AC-3:** **GIVEN** an initialized project, **WHEN** a user runs `spechatch agents add spechatch-blueprint` followed by `spechatch agents sync`, **THEN** `spechatch-blueprint` is added to `spechatch.project.yml` and `.agents/skills/spechatch-blueprint/SKILL.md` is written cleanly with valid frontmatter.

## 4. Edge Cases, Empty States & Error Handling

- **YAML frontmatter quoting:** Skill description in `SKILL_CATALOG` must be safely YAML-quoted by `render_skill()` (covered by `test_all_rendered_skills_and_rules_have_valid_yaml_frontmatter`).
- **Existing blueprints on disk:** The skill must instruct agents never to pass `--force` to `spechatch create blueprint` without explicit human confirmation so existing blueprints are not overwritten.
- **Locale key parity:** Adding `skill.spechatch-blueprint.body` to all 5 locale files must pass `tests/test_i18n.py` parity checks.

## 5. Clarifications / Open Questions

- None. Pattern mirrors `spechatch-hatch` (`000101`).
