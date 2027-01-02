# 000160 — Technical Plan

## 1. Architecture & Modules

- **Repo-local Markdown & env files:**
  - `.env.example`: fix `all 19 tools` → `all 11 tools`.
  - `specs/constitution.md`: update Sections 1, 3, 4, 6 (`LL-*`, `specs/lessons`, offline commands, `docs/project-config-reference.md`, `spechatch_version(changelog=True)`).
  - `AGENTS.md`: mention `LL-*` lessons and `spechatch_version(changelog=True)`.
  - `.agents/rules/always-bump-version-before-commit.md`: document `spechatch_version(action="bump", target=..., changelog=True)`.
- **`src/spechatch/agents.py`:**
  - Update `_render_skill_sdd` (`spechatch-driven-development`) for `/spechatch-planning-poker`, `--coverage` / `verify.coverage`, and `spechatch ci pr-comment`.
  - Update `_render_rule_incubator_lifecycle` (`spechatch-incubator-lifecycle.md`) for lazy MCP server checking and `spechatch_version(changelog=True)`.
- **All 5 Locale Bundles (`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`):**
  - Update `skill.spechatch-review.body`, `skill.spechatch-release.body`, `skill.spechatch-onboard.body`, `skill.spechatch-triage.body`, `skill.spechatch-pull-request.body`, `skill.spechatch-setup-wizard.body`, `constitution.header`, and `blueprint.body` cleanly with identical `{{placeholder}}` sets across all 5 locales and zero hardcoded `main`/`develop`/`specs/ROADMAP.md`/`specs/constitution.md`.
- **Resync Managed Files:**
  - Run `uv run spechatch agents sync` to update `.agents/skills/*/SKILL.md` and `.agents/rules/spechatch-*.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero CLI/MCP schema changes; zero DB migrations.

## 3. Test Strategy

- Add focused assertions in `tests/test_agent_catalog.py` verifying the refreshed `v0.143.0` references (`spechatch ci pr-comment`, `--coverage`, `changelog=True`, `LL-*`, `/spechatch-planning-poker`) in rendered skills/rules across all 5 locales.
- Run `make lint`, `make typecheck`, `spechatch_test_run` (including `test_i18n.py`, `test_agent_catalog.py`, `test_constitution_sync.py`, `test_readme_docs.py`), and `spechatch_verify`.
