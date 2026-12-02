---
name: spechatch-context
description: "Start-of-session Spec-Driven Development (SDD) orientation for spechatch: loads constitution guardrails, active specs, roadmap state, git branch status, and repo rules."
---
<!-- managed-by: spechatch -->

# Gather SDD Context (`spechatch`)

Run this quick orientation checklist at the start of any work session:

1. **Constitution Guardrails:** Read `specs/constitution.md` to load immutable stack, architecture, and security constraints.
2. **Git State:** Run `git status` and `git branch` to confirm you are on an appropriate feature/chore/fix branch (not `main` or `develop`).
3. **Active Specs & Roadmap:** Inspect `specs/ROADMAP.md` (if present) and active spec folders under `specs` to see in-progress, blocked, or recently completed work.
4. **Repository Rules:** Review active rules in `.agents/rules/` so all workflow gates (testing, branching, SemVer, command entrypoints) are respected.
