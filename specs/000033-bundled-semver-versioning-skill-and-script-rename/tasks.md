# Tasks — 000033: Bundled SemVer Versioning Skill and Script Rename

- [x] Add `skill.spechatch-semver.body` across all 5 locale JSON files
- [x] Register `spechatch-semver` in `SKILL_CATALOG` and interpolate `bump_cmd` / `check_cmd` in `src/spechatch/agents.py`
- [x] Rename `scripts/bump_version.py` → `scripts/bump_semver_version.py` and update `Makefile` + `.agents/rules/` + `.cursor/rules/`
- [x] Update `README.md` and `tests/test_agent_catalog.py`
