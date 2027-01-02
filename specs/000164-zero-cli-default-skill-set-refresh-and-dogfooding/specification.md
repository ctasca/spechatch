---
id: '000164'
kind: spec
title: Zero-CLI Default Skill Set Refresh and Dogfooding
status: done
epic_id: E-0015
depends_on:
- '000162'
version: 0.147.0
created: 2027-01-02 11:15
updated: '2027-01-02 11:55'
scope:
- src/spechatch/config.py
- src/spechatch/locales/en-US.json
- src/spechatch/locales/it-IT.json
- src/spechatch/locales/es-ES.json
- src/spechatch/locales/fr-FR.json
- src/spechatch/locales/de-DE.json
- spechatch.project.yml
- .gitignore
- .agents/skills/**
- tests/test_agents_sync.py
- tests/test_agent_catalog.py
- tests/test_config.py
tests:
  required: true
  paths:
  - tests/test_agents_sync.py
  - tests/test_agent_catalog.py
  - tests/test_config.py
estimate: 3
upstream_hashes:
  '000162': 84bcb2b2208b7c1d
---
# 000164 — Zero-CLI Default Skill Set Refresh and Dogfooding

## 1. Intent & Problem

Even after `000162` adds `spechatch-workspace` and `spechatch-spec-ops`, newly initialized repositories using `AgentsConfig().skills` defaults would still miss four high-value everyday Zero-CLI skills (`spechatch-workspace`, `spechatch-spec-ops`, `spechatch-pull-request`, and `spechatch-lessons`), while still shipping the narrower legacy `spechatch-sync-cursor` by default (even to non-Cursor users).

Refreshing `AgentsConfig().skills` defaults, updating `spechatch-setup-wizard` across all 5 locales, whitelisting the newly synced core skills in `.gitignore` (`LL-0002`), and dogfooding the refreshed set in this repository delivers a ~97% Zero-CLI out-of-the-box experience while keeping the always-on workspace token footprint comfortably under the 4,000-token budget.

## 2. Scope & Non-Goals

### In Scope
- Update `AgentsConfig().skills` defaults in `src/spechatch/config.py`:
  - Add `spechatch-workspace`, `spechatch-spec-ops`, `spechatch-pull-request`, and `spechatch-lessons` to defaults.
  - Demote legacy `spechatch-sync-cursor` from defaults to optional (still available in `SKILL_CATALOG` for Cursor users who want it explicitly).
- Refresh `skill.spechatch-setup-wizard.body` across all 5 locales to mention `spechatch-incubator-ops` as an optional team skill (since `spechatch-pull-request` and `spechatch-lessons` are now defaults).
- Dogfood in this repository:
  - Enable `spechatch-workspace` and `spechatch-spec-ops` in `spechatch.project.yml` and run `uv run spechatch agents sync`.
  - Whitelist `!.agents/skills/spechatch-workspace/` and `!.agents/skills/spechatch-spec-ops/` in `.gitignore` (`LL-0002`).
  - Refresh global `~/.gemini/config/skills/spechatch-setup-wizard/SKILL.md`.
- Update default-skill assertions in `tests/test_agents_sync.py` / `tests/test_config.py` / `tests/test_agent_catalog.py` and verify `spechatch doctor --tokens --skip-remote` stays well under `4,000` tokens.

### Out of Scope
- Removing `spechatch-sync-cursor` from `SKILL_CATALOG` (remains backward-compatible as an optional skill).
- Enabling `spechatch-incubator-ops` by default.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `AgentsConfig().skills` in `src/spechatch/config.py`, **WHEN** a new project runs `spechatch init`, **THEN** `spechatch-workspace`, `spechatch-spec-ops`, `spechatch-pull-request`, and `spechatch-lessons` are included in the default skills list and `spechatch-sync-cursor` is optional (still installable via `spechatch agents add spechatch-sync-cursor`).
- [x] **AC-2:** **GIVEN** `spechatch.project.yml`, `.gitignore`, and `.agents/skills/` in this repository, **WHEN** `uv run spechatch agents sync` and `git status` run, **THEN** `spechatch-workspace` and `spechatch-spec-ops` are synced, tracked cleanly via `.gitignore` whitelist (`LL-0002`), and `spechatch agents list` reports all managed files `synced`.
- [x] **AC-3:** **GIVEN** the refreshed defaults and updated tests, **WHEN** `make lint`, `make typecheck`, `spechatch_test_run`, `spechatch_verify`, and `spechatch doctor --tokens --skip-remote` run, **THEN** all checks pass with 0 regressions and the always-on workspace token footprint remains under the `4,000`-token budget.

## 4. Edge Cases, Empty States & Error Handling

- **Backward compatibility:** Existing projects that explicitly list `spechatch-sync-cursor` in `spechatch.project.yml` continue to sync without error.
- **`.gitignore` whitelist (`LL-0002`):** Both new bundled skills synced into `.agents/skills/` must be whitelisted so `git status` tracks them cleanly.
- **Token budget guard:** Always-on workspace tokens (`always_on_rules + skill_frontmatter`) must remain strictly `< 4,000` tokens in `spechatch doctor --tokens`.

## 5. Clarifications / Open Questions

- None — grounded in the completed CLI-to-Skills Zero-CLI coverage report.
