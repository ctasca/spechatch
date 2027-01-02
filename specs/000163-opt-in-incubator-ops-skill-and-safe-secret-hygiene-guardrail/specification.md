---
id: '000163'
kind: spec
title: Opt-In Incubator Ops Skill and Safe Secret-Hygiene Guardrail
status: clarified
epic_id: E-0015
version: 0.146.0
created: 2027-01-02 11:15
updated: 2027-01-02 11:27
scope:
- src/spechatch/agents.py
- src/spechatch/locales/en-US.json
- src/spechatch/locales/it-IT.json
- src/spechatch/locales/es-ES.json
- src/spechatch/locales/fr-FR.json
- src/spechatch/locales/de-DE.json
- tests/test_agent_catalog.py
- tests/test_i18n.py
tests:
  required: true
  paths:
  - tests/test_agent_catalog.py
  - tests/test_i18n.py
estimate: 3
---
# 000163 — Opt-In Incubator Ops Skill and Safe Secret-Hygiene Guardrail

## 1. Intent & Problem

Team leads and self-hosters operating a SpecHatch Incubator currently face **35+ CLI subcommands** (`spechatch incubator *`, `spechatch admin *`, `spechatch webhook *`, `spechatch healthcheck`/`ping`, and `spechatch secret *`) with zero agent skill guidance. At the same time, solo/local-only developers shouldn't pay always-on skill-frontmatter tokens for team administration commands they don't use.

Adding an opt-in **`spechatch-incubator-ops`** skill across all 5 locales — paired with an explicit *"never ask users to paste secret values into chat"* guardrail in both the skill and the `security-hygiene` rule pack — enables Zero-CLI team administration while keeping solo/local token budgets untouched and protecting credentials.

## 2. Scope & Non-Goals

### In Scope
- Add opt-in **`spechatch-incubator-ops`** (`tier="core"`, NOT in default `AgentsConfig().skills`) to `SKILL_CATALOG` and all 5 locale bundles (`skill.spechatch-incubator-ops.body`):
  - **Self-Hosting & Health:** `spechatch incubator init`, `spechatch healthcheck` (`--db`) / `spechatch ping`, `spechatch doctor`.
  - **Team & RBAC Administration:** `spechatch incubator user (list/create/update/activate/deactivate)`, `project (list/show/create/update/activate/deactivate)`, `member (list/add/remove)`, `key (list/create/revoke)`, `audit`, and `spechatch admin (init/reset-password/transfer-superuser)` — always pausing for explicit human confirmation before destructive or privilege-changing actions (`revoke`, `deactivate`, `transfer-superuser`, `reset-password`).
  - **Actionable Webhooks:** `spechatch webhook (list/add/update/toggle/test/deliveries/delete)` for Slack/Discord/CI integrations.
  - **Safe Secret Hygiene (`spechatch secret`):** Inspect configured keys safely via `spechatch secret list` (masked); **NEVER** ask the user to paste raw API keys, tokens, or passwords into chat — provide the exact `spechatch secret put <KEY>` command for the user to execute interactively in their own terminal.
- Enhance `rule.security-hygiene.body` across all 5 locales with a 1-line guardrail prohibiting agents from asking users to paste secrets/tokens into chat.
- Add 5-locale regression assertions in `tests/test_agent_catalog.py` (`SKILL_CATALOG`: `33 → 34`, total: `53 → 54`).

### Out of Scope
- Adding `spechatch-incubator-ops` to `AgentsConfig().skills` defaults (must remain opt-in).
- Wrapping `spechatch serve` daemon lifecycle management or adding new Incubator API endpoints.

## 3. Acceptance Criteria

- [ ] **AC-1:** **GIVEN** `SKILL_CATALOG` and all 5 locale bundles (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `render_skill("spechatch-incubator-ops", cfg, locale=loc)` runs for every locale, **THEN** it renders valid YAML frontmatter with `{{project}}`, covers `spechatch incubator`, `spechatch admin`, `spechatch webhook`, `spechatch healthcheck`, and safe masked `spechatch secret list` guidance (forbidding pasting secrets into chat), and remains opt-in (absent from `AgentsConfig().skills`).
- [ ] **AC-2:** **GIVEN** `render_rule_pack("security-hygiene", cfg, locale=loc)` across all 5 locales, **WHEN** rendered, **THEN** `spechatch-security-hygiene.md` prohibits asking users to paste secrets/tokens into chat and preserves 100% key/placeholder parity (`tests/test_i18n.py`).
- [ ] **AC-3:** **GIVEN** `tests/test_agent_catalog.py` and `tests/test_i18n.py`, **WHEN** `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify` run, **THEN** all checks pass with 0 regressions.

## 4. Edge Cases, Empty States & Error Handling

- **Credential safety:** Neither `spechatch-incubator-ops` nor `security-hygiene` may ever instruct an agent to pass raw secret values on a command line or request them in chat.
- **Destructive RBAC checkpoints:** `spechatch-incubator-ops` must require explicit human confirmation before `key revoke`, `user deactivate`, `project deactivate`, `admin reset-password`, or `admin transfer-superuser`.
- **No hardcoded branches/paths (`BUG-0019`):** Zero hardcoded branch names or default `specs/` paths in any locale.

## 5. Clarifications / Open Questions

- None — grounded in the completed CLI-to-Skills Zero-CLI coverage report.
