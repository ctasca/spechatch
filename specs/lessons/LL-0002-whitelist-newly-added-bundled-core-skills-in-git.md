---
id: LL-0002
title: Whitelist newly added bundled core skills in .gitignore
status: active
severity: medium
source_spec: '000144'
scope:
- src/spechatch/agents.py
- spechatch.project.yml
- .gitignore
tags:
- skills
- gitignore
version: 0.131.1
created: 2026-12-26 10:47
updated: 2026-12-26 10:47
---

# LL-0002 — Whitelist newly added bundled core skills in .gitignore

## 1. What Happened

When adding a new bundled core skill (e.g. spechatch-pull-request) to SKILL_CATALOG and spechatch.project.yml, spechatch agents sync created .agents/skills/<name>/SKILL.md, but Git silently ignored the directory because .gitignore ignores .agents/skills/* and explicitly whitelists each core skill.

## 2. Root Cause

.gitignore uses a deny-all .agents/skills/* rule paired with explicit !.agents/skills/<name>/ negations, so any newly added bundled skill remains untracked unless its negation line is added to .gitignore.

## 3. Prevention

Whenever adding a new bundled skill to src/spechatch/agents.py and spechatch.project.yml, immediately add !.agents/skills/<skill-name>/ to .gitignore before syncing and committing.

## 4. Verification

Run git status after spechatch agents sync and confirm .agents/skills/<skill-name>/SKILL.md appears as tracked/untracked rather than ignored.
