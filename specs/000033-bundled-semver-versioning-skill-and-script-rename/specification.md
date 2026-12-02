---
id: '000033'
kind: spec
title: Bundled SemVer Versioning Skill and Script Rename
status: done
version: 0.32.0
authors:
- ctasca
created: '2026-12-01 09:56'
updated: '2026-12-01 10:06'
files:
  - src/spechatch/agents.py
  - src/spechatch/locales/en-US.json
  - src/spechatch/locales/es-ES.json
  - src/spechatch/locales/it-IT.json
  - src/spechatch/locales/fr-FR.json
  - src/spechatch/locales/de-DE.json
  - scripts/bump_semver_version.py
  - Makefile
  - README.md
tests:
  required: true
  files:
    - tests/test_agent_catalog.py
---

# 000033 — Bundled SemVer Versioning Skill and Script Rename

## 1. Intent & Problem

Teams adopting `spechatch` frequently want AI coding agents to follow a consistent Semantic Versioning (SemVer) workflow before committing (`PATCH` vs. `MINOR` vs. `MAJOR`, synchronizing manifests, running quality gates, and staging updated version files). Making this available as an opt-in Tier 1 Methodology skill (`spechatch-semver`) lets any repository enable it in one command (`spechatch agents add spechatch-semver --sync`).

In this repository, renaming `scripts/bump_version.py` to `scripts/bump_semver_version.py` also clarifies that the script enforces SemVer bumping.

## 2. Scope & Non-Goals

### In Scope
- **New Tier 1 Methodology Skill (`spechatch-semver`) & Rule Pack (`always-bump-semver`) in `src/spechatch/agents.py`:**
  - `spechatch-semver` registered in `SKILL_CATALOG` with `tier="methodology"`.
  - `always-bump-semver` registered in `RULE_PACK_CATALOG` with `tier="methodology"`, rendering `spechatch-always-bump-semver-version.md` (`trigger: always_on`) which explicitly references and triggers the `spechatch-semver` skill before every `git commit`.
  - Both localized across all 5 BCP 47 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`) and interpolating `{{project}}`, `{{bump_cmd}}`, and `{{check_cmd}}`.
  - Sync uniformly across all 5 targets (`antigravity`, `cursor`, `claude`, `codex`, `copilot`).
- **Script Rename (`scripts/bump_version.py` → `scripts/bump_semver_version.py`):**
  - Rename file via `git mv`, update `Makefile` (`bump-version` target), update `.agents/rules/always-bump-version-before-commit.md`, and mirror to `.cursor/rules/always-bump-version-before-commit.mdc`.
- **Docs & Tests:**
  - Document `spechatch-semver` in `README.md`.
  - Update `tests/test_agent_catalog.py` to verify `spechatch-semver` catalog membership, entrypoint interpolation, and 5-locale rendering.

### Non-Goals
- Adding a new `spechatch bump` CLI subcommand (intentionally kept skill-only per Option 1).

## 3. Acceptance Criteria

- [x] **AC-1:** `spechatch agents catalog` lists `spechatch-semver` under `methodology`, and `spechatch agents add spechatch-semver --sync` installs it cleanly.
- [x] **AC-2:** `render_skill("spechatch-semver", config, locale=...)` interpolates `{{project}}`, `{{bump_cmd}}`, and `{{check_cmd}}` across all 5 locales.
- [x] **AC-3:** `scripts/bump_semver_version.py` replaces `scripts/bump_version.py`, and `Makefile` + `.agents/rules/always-bump-version-before-commit.md` + `.cursor/rules/always-bump-version-before-commit.mdc` reference it.
- [x] **AC-4:** `tests/test_agent_catalog.py`, `tests/test_i18n.py`, `tests/test_readme_docs.py`, and `spechatch verify` all pass with 0 issues.
