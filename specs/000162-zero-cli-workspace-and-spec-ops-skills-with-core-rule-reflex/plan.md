# 000162 — Implementation Plan

## 1. Architecture & Modules

- **`src/spechatch/agents.py`**:
  - Register `spechatch-workspace` (`tier="core"`) and `spechatch-spec-ops` (`tier="core"`) in `SKILL_CATALOG` and wire them in `render_skill()` via `_LOCALIZED_CORE_SKILLS` / localized rendering.
  - Add 1-line `spechatch resolve` and `spechatch revalidate` reflexes to `_render_rule_incubator_lifecycle` (in `spechatch-core`).
- **Locale Bundles (`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`)**:
  - Add `skill.spechatch-workspace.body` and `skill.spechatch-spec-ops.body` across all 5 locales with identical placeholders (`{{project}}`, `{{roadmap_file}}`, `{{specs_dir}}`).

## 2. Data Contracts & Dependencies

- No new external dependencies or `ProjectConfig` schema changes.
- `SKILL_CATALOG` grows from `31 → 33` entries; `list_catalog("all")` grows from `51 → 53`.
- Locale catalogs grow from `121 → 123` keys with 100% key and `{{placeholder}}` parity.

## 3. Test Strategy

- Update `tests/test_agent_catalog.py` catalog counts and add `test_zero_cli_workspace_and_spec_ops_skills_all_locales()`.
- Run `tests/test_i18n.py`, `tests/test_agents_sync.py`, `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
