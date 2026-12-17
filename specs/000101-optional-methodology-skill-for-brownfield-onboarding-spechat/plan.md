# 000101 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/agents.py`:**
  - Add `CatalogEntry(name="spechatch-hatch", kind="skill", tier="methodology", summary=...)` to `SKILL_CATALOG`.
  - `_LOCALIZED_SKILLS` automatically includes all `tier != "core"` skills, so `render_skill("spechatch-hatch", ...)` and `spechatch setup wizard` optional packs pick it up automatically.
- **`src/spechatch/locales/{en-US,it-IT,de-DE,es-ES,fr-FR}.json`:**
  - Add `"skill.spechatch-hatch.body"` in all 5 locales with verified `spechatch hatch` and `spechatch clarify` CLI flags and `{{project}}` interpolation.

## 2. Data Contracts & Dependencies

- **Catalog counts:** `16` skills in `SKILL_CATALOG` (`6` core + `10` methodology), `19` rule packs, `35` total entries in `list_catalog("all")`.
- **Dependencies:** Zero new dependencies.

## 3. Test Strategy

- **`tests/test_agent_catalog.py`:**
  - Update catalog count assertions (`15 → 16` skills, `34 → 35` total) and add `"spechatch-hatch"` assertion.
  - Add `test_optional_hatch_skill_all_locales_and_add_sync` verifying `AC-1` through `AC-3` (tier=`methodology`, absent from `AgentsConfig().skills`, renders across all 5 locales with verified flags, and installs/syncs cleanly via `spechatch agents add spechatch-hatch` + `spechatch agents sync`).
- **Quality Gate:** Run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
