---
id: '000049'
kind: spec
title: Bundled Domain-Driven Design (DDD) Methodology Skill and Rule Pack
status: done
version: 0.48.0
authors:
- ctasca
created: '2026-12-03 10:49'
updated: '2026-12-03 10:59'
files:
  - src/spechatch/agents.py
  - src/spechatch/locales/en-US.json
  - src/spechatch/locales/es-ES.json
  - src/spechatch/locales/it-IT.json
  - src/spechatch/locales/fr-FR.json
  - src/spechatch/locales/de-DE.json
  - README.md
  - docs/ai-agents-and-mcp.md
tests:
  required: true
  files:
    - tests/test_agent_catalog.py
    - tests/test_i18n.py
---

# 000049 — Bundled Domain-Driven Design (DDD) Methodology Skill and Rule Pack

## 1. Intent & Problem

Teams practicing Spec-Driven Development on complex business domains need structured, opinionated guidance on **Domain-Driven Design (DDD)** — bridging Strategic DDD (Event Storming, Ubiquitous Language, Subdomains, Bounded Contexts, Context Mapping) into blueprints/epics/specs and Tactical DDD (Entities, Value Objects, Aggregates, Domain Events, Domain vs. Application Services, Repositories, Factories, Hexagonal boundaries, and pragmatic CQRS) into `plan.md` and implementation.

Adding a bundled Tier 1 methodology skill (`spechatch-domain-driven-design`) and a companion Tier 1 rule pack (`domain-driven-design`) across all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`) brings the bundled catalog to 31 entries (12 skills + 19 rule packs).

## 2. Scope & Non-Goals

### In Scope
- Register `spechatch-domain-driven-design` (`kind="skill"`, `tier="methodology"`) in `SKILL_CATALOG` in `src/spechatch/agents.py`.
- Register `domain-driven-design` (`kind="rule_pack"`, `tier="methodology"`) in `RULE_PACK_CATALOG` in `src/spechatch/agents.py`.
- Author rich, comprehensive localized templates for `skill.spechatch-domain-driven-design.body` and `rule.domain-driven-design.body` across all 5 locale catalogs (`en-US.json`, `es-ES.json`, `it-IT.json`, `fr-FR.json`, `de-DE.json`), covering:
  - **Ubiquitous Language** (shared glossary enforced across specs, ACs, code, and tests)
  - **Event Storming** (Domain Events → Commands → Aggregates → Policies → Read Models → External Systems → Hotspots/`[NEEDS CLARIFICATION]`)
  - **Strategic DDD** (Core / Supporting / Generic Subdomains, Bounded Contexts, Context Mapping: ACL, OHS, Published Language, Shared Kernel, Customer-Supplier, Conformist)
  - **Tactical DDD** (Entities vs. Value Objects, Aggregates & Aggregate Roots with ID-only cross-aggregate references, Domain Events, Domain vs. Application Services, Repositories per Aggregate Root, Factories, Hexagonal/Ports-and-Adapters purity, and pragmatic CQRS)
  - **SDD Integration** (mapping DDD artifacts into blueprints, specs, `plan.md`, `tasks.md`, and `GIVEN / WHEN / THEN` ACs)
- Update `README.md` and `docs/ai-agents-and-mcp.md` with the new entries and updated count (**31 bundled packs**: 12 skills + 19 rule packs).
- Extend `tests/test_agent_catalog.py` to assert presence, CLI `agents add --sync` rendering across Antigravity/Cursor/Claude/Codex/Copilot, and all 5 locales.

### Out of Scope
- Code generators for specific DDD frameworks (the skill and rule pack remain language- and framework-agnostic).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `SKILL_CATALOG` and `RULE_PACK_CATALOG` in `src/spechatch/agents.py`, **WHEN** inspected via `spechatch agents catalog --tier methodology`, **THEN** `spechatch-domain-driven-design` (skill) and `domain-driven-design` (rule pack) are listed with clear summaries.
- [x] **AC-2:** **GIVEN** all 5 locale JSON files (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), **WHEN** `spechatch agents add spechatch-domain-driven-design domain-driven-design --sync` runs in any locale, **THEN** both artifacts render localized content covering Event Storming, Ubiquitous Language, Bounded Contexts/Context Mapping, Aggregates, Entities/Value Objects, Domain Events, Repositories, and Hexagonal/CQRS boundaries with zero unresolved i18n keys.
- [x] **AC-3:** **GIVEN** `README.md` and `docs/ai-agents-and-mcp.md`, **WHEN** read, **THEN** both document `spechatch-domain-driven-design`, `domain-driven-design`, and the updated catalog count (31 bundled packs: 12 skills + 19 rule packs).
- [x] **AC-4:** **GIVEN** `make check` and `spechatch verify`, **WHEN** executed, **THEN** all lint, typecheck, test, i18n parity, and verification checks pass with 0 issues.
