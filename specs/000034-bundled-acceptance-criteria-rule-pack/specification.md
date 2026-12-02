---
id: '000034'
kind: spec
title: Bundled Acceptance Criteria Rule Pack
status: done
version: 0.33.0
authors:
- ctasca
created: '2026-12-01 11:10'
updated: '2026-12-01 11:13'
files:
  - src/spechatch/agents.py
  - src/spechatch/locales/en-US.json
  - src/spechatch/locales/es-ES.json
  - src/spechatch/locales/it-IT.json
  - src/spechatch/locales/fr-FR.json
  - src/spechatch/locales/de-DE.json
  - spechatch.project.yml
  - README.md
tests:
  required: true
  files:
    - tests/test_agent_catalog.py
    - tests/test_i18n.py
---

# 000034 — Bundled Acceptance Criteria Rule Pack

## 1. Intent & Problem

When AI coding agents author specs, bugfixes, or hotfixes, Acceptance Criteria can drift into vague prose bullets unless a clear, always-on rule enforces structured **GIVEN / WHEN / THEN** (BDD) criteria. Making this available as an opt-in Tier 1 Methodology rule pack (`acceptance-criteria` → `spechatch-acceptance-criteria.md`) lets any repository enable consistent, test-mapped acceptance criteria in one command (`spechatch agents add acceptance-criteria --sync`).

## 2. Scope

- Register `acceptance-criteria` in `RULE_PACK_CATALOG` (`tier="methodology"`) in `src/spechatch/agents.py`, rendering `spechatch-acceptance-criteria.md` (`trigger: always_on`).
- Localize `rule.acceptance-criteria.body` across all 5 BCP 47 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
- Require **GIVEN / WHEN / THEN** numbered checkboxes (`- [ ] **AC-1:** **GIVEN** ... **WHEN** ... **THEN** ...`) for `spec`, `bugfix`, `hotfix`, and `epic` documents, and apply the same format to `brainstorm` and `nice-to-have` documents whenever they include an Acceptance Criteria section (or upon promotion).
- Enable `acceptance-criteria` in this repository (`spechatch.project.yml`) and sync `.agents/rules/spechatch-acceptance-criteria.md` + `.cursor/rules/spechatch-acceptance-criteria.mdc`.
- Update `README.md` catalog documentation and `tests/test_agent_catalog.py`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the bundled agent catalog, **WHEN** a user runs `spechatch agents catalog` or `spechatch agents add acceptance-criteria --sync`, **THEN** `acceptance-criteria` is listed under `methodology` and installs `spechatch-acceptance-criteria.md` cleanly across all configured agent targets.
- [x] **AC-2:** **GIVEN** any of the 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), **WHEN** `render_rule_pack("acceptance-criteria", config, locale=...)` is called, **THEN** it renders a localized `spechatch-acceptance-criteria.md` rule enforcing `GIVEN / WHEN / THEN` syntax for `spec`, `bugfix`, `hotfix`, `epic`, and any Acceptance Criteria included in `brainstorm` or `nice-to-have` docs.
- [x] **AC-3:** **GIVEN** this repository's configuration, **WHEN** `acceptance-criteria` is enabled in `spechatch.project.yml` and synced, **THEN** `.agents/rules/spechatch-acceptance-criteria.md` and `.cursor/rules/spechatch-acceptance-criteria.mdc` exist and stay in sync.
- [x] **AC-4:** **GIVEN** the updated catalog, locales, and docs, **WHEN** `tests/test_agent_catalog.py`, `tests/test_i18n.py`, `tests/test_readme_docs.py`, and `spechatch verify` run, **THEN** all checks pass with 0 issues.
