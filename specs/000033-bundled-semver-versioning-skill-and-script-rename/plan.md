# Plan — 000033: Bundled SemVer Versioning Skill and Script Rename

1. Add `skill.spechatch-semver.body` to all 5 locale JSON catalogs (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
2. Register `spechatch-semver` in `SKILL_CATALOG` in `src/spechatch/agents.py` and pass `bump_cmd` & `check_cmd` into `t(...)` inside `render_skill()`.
3. Rename `scripts/bump_version.py` → `scripts/bump_semver_version.py` and update references in `Makefile` and `.agents/rules/always-bump-version-before-commit.md` (+ `spechatch rules sync` for `.cursor/rules/`).
4. Update `README.md` and `tests/test_agent_catalog.py`.
