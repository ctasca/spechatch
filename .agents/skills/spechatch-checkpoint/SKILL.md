---
name: spechatch-checkpoint
description: "Start-of-session readiness checkpoint: gather SDD context, load the spechatch-driven-development workflow, verify MCP server and Incubator health, and check Git branch state."
---
<!-- managed-by: spechatch -->

# Session Readiness Checkpoint (spechatch)

Run this all-in-one start-of-session checkpoint before starting any feature, bugfix, hotfix, or review:

1. **Gather SDD Context (`/spechatch-context`):** Call `spechatch_context` (or run `spechatch status` / `spechatch board --local` if MCP is unavailable) to load the constitution hash, active specs under `specs`, active architectural decisions (`specs/decisions`), active lessons learned (`specs/lessons`), roadmap state (`specs/ROADMAP.md`), and any parse errors. Read `specs/constitution.md` and review active repository rules.
2. **Align on SDD Workflow (`/spechatch-driven-development`):** Load the `spechatch-driven-development` skill to confirm the repository's Spec-Driven Development phases (Specify → Clarify & Inspect → Plan & Tasks with human approval → Implement, Verify & Sync) and canonical project commands.
3. **Verify MCP Server & Incubator Health:** Call `spechatch_doctor` (confirming the native `spechatch` MCP server responds cleanly and Incubator `/health` + database checks pass). If MCP is unavailable, run `spechatch doctor` and `spechatch ping`. Clearly report any unreachable service with actionable recovery commands (`spechatch serve`, `spechatch mcp`, `spechatch doctor`).
4. **Check Git State:** Run `git status` and `git branch` to inspect the working tree and confirm you are on an appropriate branch for this repository's branching convention (avoiding direct edits on protected/default branches unless allowed by repository rules).
5. **Report Readiness Summary:** Present a concise checkpoint covering MCP & Incubator status, active specs/decisions/lessons, Git branch state, and workflow guardrails.
