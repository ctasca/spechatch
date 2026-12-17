# 000100 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/agents.py`:**
  - Add `CatalogEntry(name="spechatch-roadmap-summarize", kind="skill", tier="core", ...)` and `CatalogEntry(name="spechatch-decisions", kind="skill", tier="core", ...)` to `SKILL_CATALOG`.
  - Extend the localized core skill branch in `render_skill()` (`_LOCALIZED_CORE_SKILLS = {"spechatch-understand", "spechatch-roadmap-summarize", "spechatch-decisions"}`) so all 3 localized core skills render through `t(f"skill.{name}.body", locale=active_locale, ...)` with `MANAGED_MARKER` and frontmatter.
- **`src/spechatch/config.py`:**
  - Add `"spechatch-roadmap-summarize"` and `"spechatch-decisions"` to `AgentsConfig.skills` default list.
- **`src/spechatch/locales/{en-US,it-IT,de-DE,es-ES,fr-FR}.json`:**
  - Add `"skill.spechatch-roadmap-summarize.body"` and `"skill.spechatch-decisions.body"` in all 5 languages (including `{{project}}`).
- **Workspace Sync (`spechatch.project.yml` & `.agents/skills/`):**
  - Add both skills to `spechatch.project.yml` under `agents.skills` and run `uv run spechatch agents sync`.

## 2. Data Contracts & Dependencies

- **Core skill count:** `6` core skills (`spechatch-driven-development`, `spechatch-context`, `spechatch-sync-cursor`, `spechatch-understand`, `spechatch-roadmap-summarize`, `spechatch-decisions`); `15` total skills in `SKILL_CATALOG`; `34` total entries in `list_catalog("all")`.
- **Dependencies:** Zero new dependencies.

## 3. Test Strategy

- **`tests/test_agent_catalog.py`:**
  - Update catalog count assertions (`13 → 15` skills, `32 → 34` total).
  - Add `test_core_roadmap_summarize_and_decisions_skills_all_locales_and_sync` verifying `AC-1` through `AC-5` (tier=`core`, in `AgentsConfig().skills`, renders across all 5 locales with grounded CLI commands, and syncs cleanly to `.agents/skills/`).
- **Existing tests (`tests/test_i18n.py`, `tests/test_agents_sync.py`, `tests/test_doctor_and_cli_auto_sync.py`):** Verify zero regressions across all existing suites (checking if any test asserts hardcoded synced file counts like `7/7`!).
- **Quality Gate:** Run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
