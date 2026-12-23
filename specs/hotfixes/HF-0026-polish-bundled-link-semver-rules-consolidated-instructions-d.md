---
id: HF-0026
kind: hotfix
title: Polish bundled link/semver rules, consolidated instructions, decision version prefix, and rule typos
status: done
version: 0.118.1
created: 2026-12-23 13:21
updated: '2026-12-23 13:27'
tests:
  required: true
  files:
    - tests/test_roadmap_decisions.py
    - tests/test_agents_claude_codex.py
    - tests/test_i18n.py
---

# HF-0026 — Polish bundled link/semver rules, consolidated instructions, decision version prefix, and rule typos

## 1. Incident Summary & Impact

Five minor polish defects remained from the post-`v0.117.0` bundled-skill and template audit:
1. `skill.spechatch-link-spec.body` (`en-US`) still says `(or --remote once enabled)` even though `--remote` is shipped.
2. `rule.always-bump-semver.body` across all 5 locales omits the preferred MCP `spechatch_version(action="bump")` call.
3. `_render_consolidated_instructions()` in `src/spechatch/agents.py` (`CLAUDE.md` / `AGENTS.md`) omits `Decisions Directory`.
4. `_format_decision_row()` in `src/spechatch/roadmap.py` unconditionally prepends `v` to `entry.version`, producing `vv0.90.0` when `version` already carries a leading `v`.
5. Repo-local unmanaged rules `.agents/rules/always-uv-add.md` and `.agents/rules/never-work-on-main-branch.md` (and mirrored `.cursor/rules/*.mdc`) contain minor typos (`alway`/`alwways`, `implemenentations`).

## 2. Root Cause & Immediate Fix

- Update `skill.spechatch-link-spec.body` (`en-US`) and `rule.always-bump-semver.body` across all 5 locale JSONs, then run `spechatch agents sync --force`.
- Add `Decisions Directory` (`config.resolved_decisions_dir()`) to `_render_consolidated_instructions()` in `src/spechatch/agents.py`.
- Normalize `entry.version.lstrip("vV")` in `_format_decision_row()` in `src/spechatch/roadmap.py`.
- Fix typos in `.agents/rules/always-uv-add.md` and `.agents/rules/never-work-on-main-branch.md` and mirror to `.cursor/rules/`.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a `DEC-*` entry whose `version` is `"v0.90.0"` or `"0.90.0"`, **WHEN** `ROADMAP.md` is rendered, **THEN** `_format_decision_row` renders `` `v0.90.0` `` without double-prefixing `vv`.
- [x] **AC-2:** **GIVEN** `_render_consolidated_instructions()` (`CLAUDE.md` / `AGENTS.md`), **WHEN** generated, **THEN** `Decisions Directory` is listed alongside Constitution, Specs Directory, and Roadmap File.
- [x] **AC-3:** **GIVEN** all 5 locale catalogs and synced `.agents/` / `.cursor/rules/`, **WHEN** inspected, **THEN** `spechatch-link-spec` no longer says `once enabled`, `rule.always-bump-semver` references `spechatch_version(action="bump")`, and repo rules have zero typos.
