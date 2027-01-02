# 000163 — Implementation Plan

## 1. Architecture & Modules

- **`src/spechatch/agents.py`**:
  - Register `CatalogEntry(name="spechatch-incubator-ops", kind="skill", tier="core", summary=...)` in `SKILL_CATALOG` (opt-in, not added to `AgentsConfig().skills` defaults) and wire localized rendering.
- **Locale Bundles (`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`)**:
  - Add `skill.spechatch-incubator-ops.body` across all 5 locales with identical `{{project}}` placeholder.
  - Enhance `rule.security-hygiene.body` across all 5 locales with the safe chat secret-hygiene bullet.

## 2. Data Contracts & Dependencies

- No new dependencies or `ProjectConfig` schema changes.
- `SKILL_CATALOG` grows from `33 → 34` entries; `list_catalog("all")` grows from `53 → 54`.
- Locale catalogs grow by 1 key (`skill.spechatch-incubator-ops.body`) with 100% key and placeholder parity.

## 3. Test Strategy

- Update `tests/test_agent_catalog.py` catalog count and add `test_incubator_ops_skill_and_security_hygiene_secret_guardrail_all_locales()`.
- Run `tests/test_i18n.py`, `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
