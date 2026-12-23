# 000130 — Technical Plan

## 1. Architecture & Modules

- `src/spechatch/agents.py`: Add `CatalogEntry(name="spechatch-blueprint", kind="skill", tier="methodology", summary=...)` to `SKILL_CATALOG` (right alongside `spechatch-hatch`). `AVAILABLE_SKILLS` and `render_skill()` automatically discover localized catalog skills via `skill.<name>.body`.
- `src/spechatch/locales/{en-US,de-DE,es-ES,fr-FR,it-IT}.json`: Add `skill.spechatch-blueprint.body` with idiomatic translations and identical `{{project}}` placeholder.
- `tests/test_agent_catalog.py`: Add `spechatch-blueprint` to `test_catalog_contains_all_core_methodology_and_tooling_entries` and add `test_optional_blueprint_skill_all_locales_and_add_sync` mirroring `test_optional_hatch_skill_all_locales_and_add_sync`.

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero MCP tool changes.
- 1 new locale key (`skill.spechatch-blueprint.body`) across all 5 locale JSON catalogs (`83` keys total).

## 3. Test Strategy

- `tests/test_agent_catalog.py`: Catalog registration, opt-in default exclusion, all-5-locale rendering, YAML frontmatter validation, and `agents add` + `agents sync` CLI integration.
- `tests/test_i18n.py`: 5-locale key and `{{placeholder}}` parity.
- `make lint`, `make typecheck`, and `spechatch_test_run(remote=True)`.
