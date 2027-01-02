# 000164 — Implementation Plan

## 1. Architecture & Modules

- **`src/spechatch/config.py`**:
  - Update `AgentsConfig.skills` default factory to include `spechatch-workspace`, `spechatch-spec-ops`, `spechatch-pull-request`, and `spechatch-lessons` and omit `spechatch-sync-cursor` (which remains an optional catalog skill).
- **Locale Bundles (`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`)**:
  - Refresh `skill.spechatch-setup-wizard.body` optional skill suggestions (`spechatch-retro`, `spechatch-planning-poker`, `spechatch-hatch`, `spechatch-ask`, `spechatch-incubator-ops`).
- **Repository Dogfooding (`spechatch.project.yml`, `.gitignore`, `.agents/skills/`)**:
  - Enable `spechatch-workspace` and `spechatch-spec-ops`, whitelist both in `.gitignore` (`LL-0002`), sync `.agents/`, and refresh global `spechatch-setup-wizard`.

## 2. Data Contracts & Dependencies

- Backward-compatible default-list update in `AgentsConfig`; no schema version change or breaking config migration.

## 3. Test Strategy

- Update default-skill count/membership assertions in `tests/test_agents_sync.py` and `tests/test_config.py`.
- Run `make lint`, `make typecheck`, `spechatch_test_run`, `spechatch_verify`, and `spechatch doctor --tokens --skip-remote`.
