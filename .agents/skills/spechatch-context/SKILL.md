---
name: spechatch-context
description: "Start-of-session Spec-Driven Development (SDD) orientation for spechatch: runs spechatch_context/status, loads constitution guardrails, active architectural decisions, scoped lessons learned (LL-*), active specs, roadmap/drift health, git branch status, and repo rules."
---
<!-- managed-by: spechatch -->

# Gather SDD Context (`spechatch`)

Run this quick orientation checklist at the start of any work session:

1. **Automated Orientation (MCP / CLI):** Call `spechatch_context` (passing `spec_id` or `touched_files` when known) — or run `spechatch status` / `spechatch board --local` if MCP is unavailable — to load constitution hash, active specs, active architectural decisions, and any parse errors in one step.
2. **Constitution Guardrails:** Read `specs/constitution.md` to load immutable stack, architecture, and security constraints.
3. **Active Architectural Decisions & Lessons Learned:** Review `active_decisions` (`spechatch decisions list` / `specs/decisions`) and `active_lessons` (`spechatch lessons list` / `specs/lessons`) to respect deliberate choices, **rejected alternatives**, and file-scoped retrospective guardrails (`LL-*`) before editing code.
4. **Git State:** Run `git status` and `git branch` to inspect the working tree and confirm you are on an appropriate branch for this repository's branching convention (avoiding direct edits on protected/default branches unless allowed by repository rules).
5. **Active Specs, Epics, Roadmap & Health:** Inspect `specs/ROADMAP.md` (if present) and active spec folders under `specs` (or call `spechatch_epic(epic_id=..., action="status"|"next")` for multi-spec epics); run `spechatch verify` / `spechatch_verify`, `spechatch doctor` / `spechatch_doctor`, or `spechatch config show` if drift, stale decision scopes, or connectivity issues are flagged.
6. **Repository Rules:** Review active rules in `.agents/rules/` so all workflow gates (testing, branching, SemVer, command entrypoints) are respected.
