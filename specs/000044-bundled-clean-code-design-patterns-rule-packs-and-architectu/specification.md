---
id: '000044'
kind: spec
title: Bundled Clean Code, Design Patterns Rule Packs, and Architecture Design Skill
status: done
version: 0.43.0
authors:
- ctasca
created: '2026-12-02 10:54'
updated: '2026-12-02 11:17'
files:
  - src/spechatch/agents.py
  - src/spechatch/locales/en-US.json
  - src/spechatch/locales/es-ES.json
  - src/spechatch/locales/it-IT.json
  - src/spechatch/locales/fr-FR.json
  - src/spechatch/locales/de-DE.json
  - README.md
tests:
  required: true
  files:
    - tests/test_agent_catalog.py
    - tests/test_i18n.py
---

# 000044 — Bundled Clean Code, Design Patterns Rule Packs, and Architecture Design Skill

## 1. Intent & Problem

Teams adopting `spechatch` across Antigravity, Cursor, Claude Code, Codex, and GitHub Copilot want out-of-the-box software craftsmanship guardrails that elevate AI-generated code beyond syntax correctness — specifically clean-code discipline, pragmatic SOLID / design-pattern judgment (avoiding both spaghetti code and speculative over-engineering), and a repeatable architecture-design workflow for `plan.md`.

## 2. Scope & Non-Goals

### In Scope
- Add 3 new Tier 1 (`methodology`) skills to `SKILL_CATALOG` in `src/spechatch/agents.py`:
  - `spechatch-architecture-design`: Evaluate trade-offs (ADR-style), define clean module boundaries, apply pragmatic design patterns when justified, and document contracts in `plan.md`.
  - `spechatch-accessibility-audit`: Structured WCAG 2.1 AA accessibility audit checklist (semantics, keyboard/focus, ARIA, contrast, motion, automated coverage).
  - `spechatch-bdd-testing`: Framework-agnostic BDD/Gherkin workflow translating spec `GIVEN / WHEN / THEN` ACs into stakeholder-readable `.feature` files and composable, reusable step definitions.
- Add 3 new Tier 1 (`methodology`) rule packs to `RULE_PACK_CATALOG` in `src/spechatch/agents.py`:
  - `clean-code`: Small single-responsibility functions, early returns/guard clauses, meaningful naming, no dead/commented-out code, no magic numbers, and explicit error handling.
  - `design-patterns`: SOLID principles, composition over inheritance, dependency inversion at boundaries, and pragmatic GoF/architectural patterns only when justified by real variation (KISS/YAGNI).
  - `accessibility`: Always-on WCAG 2.1 AA UI guardrails (semantic HTML, keyboard navigation/focus, labels & alt text, contrast & reduced motion, valid ARIA).
- Add localized content (`skill.spechatch-architecture-design.body`, `skill.spechatch-accessibility-audit.body`, `skill.spechatch-bdd-testing.body`, `rule.clean-code.body`, `rule.design-patterns.body`, `rule.accessibility.body`) across all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
- Update `README.md` catalog documentation and add unit test coverage in `tests/test_agent_catalog.py`.

### Out of Scope
- Enabling `clean-code` or `design-patterns` by default in `init` (users opt in via `spechatch rules add clean-code design-patterns` or `spechatch skills add spechatch-architecture-design`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `SKILL_CATALOG` and `RULE_PACK_CATALOG` in `src/spechatch/agents.py`, **WHEN** `spechatch agents catalog` runs, **THEN** `spechatch-architecture-design` appears under methodology skills and `clean-code` and `design-patterns` appear under methodology rule packs.
- [x] **AC-2:** **GIVEN** all 5 locale files (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), **WHEN** `spechatch skills add spechatch-architecture-design` and `spechatch rules add clean-code design-patterns` followed by `spechatch agents sync` run in any supported locale, **THEN** localized `SKILL.md`, `spechatch-clean-code.md`, and `spechatch-design-patterns.md` (plus `.cursor/rules/*.mdc`, `CLAUDE.md`, `AGENTS.md`, `.github/copilot-instructions.md`) are generated cleanly with zero missing translation keys.
- [x] **AC-3:** **GIVEN** `tests/test_agent_catalog.py` and `tests/test_i18n.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all locale parity, catalog, lint, typecheck, and verification checks pass with 0 issues.
