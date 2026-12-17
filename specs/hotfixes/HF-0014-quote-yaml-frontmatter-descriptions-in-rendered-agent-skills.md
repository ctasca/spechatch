---
id: HF-0014
kind: hotfix
title: Quote YAML frontmatter descriptions in rendered agent skills and rules
status: done
created: 2026-12-17 12:57
updated: 2026-12-17 13:00
tests:
  required: true
  links:
    - tests/test_agent_catalog.py
---

# HF-0014 — Quote YAML frontmatter descriptions in rendered agent skills and rules

## 1. Incident Summary & Impact

Running `spechatch agents sync --dry-run` (or compiling agents via the Universal Agent Compiler) on a repository that has enabled any bundled skill whose catalog `summary` contains a YAML mapping delimiter (`: `) — specifically `spechatch-bdd-testing`, `spechatch-domain-driven-design`, or `spechatch-hatch` — fails immediately with:

`Error: Invalid YAML frontmatter: mapping values are not allowed here`

This blocks `spechatch agents sync` and `spechatch agents compile` for any user enabling those bundled methodology skills.

## 2. Root Cause & Immediate Fix

- **Root cause:** In `src/spechatch/agents.py`, `render_skill()` emitted `description: {description}` unquoted inside YAML frontmatter (and `_render_rule_roadmap()` similarly emitted an unquoted `description:`). Whenever `description` contains `: ` (or other YAML special characters), `yaml.safe_load()` rejects the frontmatter as a malformed nested mapping.
- **Immediate fix:** Encode YAML frontmatter `description:` scalar values using `json.dumps(...)` (valid double-quoted YAML scalar syntax) in `render_skill()` and `_render_rule_roadmap()` in `src/spechatch/agents.py`, and verify all rendered bundled skills and rule packs parse cleanly with `yaml.safe_load()`.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** every bundled skill in `AVAILABLE_SKILLS` (including `spechatch-bdd-testing`, `spechatch-domain-driven-design`, and `spechatch-hatch`) across all 5 supported locales, **WHEN** `render_skill(skill, cfg, locale=loc)` is called and its YAML frontmatter is parsed with `yaml.safe_load()`, **THEN** parsing succeeds with zero errors and yields valid `name` and `description` strings.
- [x] **AC-2:** **GIVEN** every bundled rule pack in `AVAILABLE_RULE_PACKS` across all 5 supported locales, **WHEN** `render_rule_pack(pack, cfg, locale=loc)` is called and each file's YAML frontmatter is parsed with `yaml.safe_load()`, **THEN** parsing succeeds with zero errors.
- [x] **AC-3:** **GIVEN** an initialized project with `spechatch-bdd-testing`, `spechatch-domain-driven-design`, and `spechatch-hatch` enabled, **WHEN** `spechatch agents sync` and `spechatch agents sync --dry-run` execute, **THEN** both exit `0` with zero YAML frontmatter errors.
