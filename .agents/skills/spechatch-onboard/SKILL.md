---
name: spechatch-onboard
description: "Give a new teammate or brownfield repo a 5-minute SDD tour via setup summarize, config show, board/status, doctor, decisions list, incubator init, and hatch --dry-run."
---
<!-- managed-by: spechatch -->

# 5-Minute Teammate & Brownfield Onboarding Skill (spechatch)

Give a new developer (or a team adopting SpecHatch on an existing codebase) an instant, read-only, grounded tour of how `spechatch` is structured, configured, and governed.

## Workflow
1. **Secret-Free Workspace Overview:** Run `spechatch setup summarize --format json` (or `--format markdown`), `spechatch config show`, and `spechatch doctor` (`spechatch_doctor`) to verify toolchain health, canonical command entrypoints, IDE targets, and Incubator connectivity (or `spechatch incubator init` to scaffold a self-hosted Incubator container).
2. **Roadmap, Epics & Live Board Snapshot:** Run `spechatch status --board`, launch the interactive Live Spec Board via `spechatch board` (or `spechatch board --local`) to explore the Kanban board, Spec Brief inspector drawer, and Reports Hub (roadmap, changelog, burndown/velocity, retrospectives), check multi-spec epics via `spechatch_epic(epic_id=..., action="status"|"next")`, and run `spechatch decisions list --json` / `spechatch lessons list` to surface active `DEC-*` decisions and `LL-*` lessons.
3. **Brownfield Discovery (Read-Only):** If the repo has uncovered source modules or zero specs, run `spechatch hatch --dry-run --json` to preview candidate code surfaces without writing files (pause before running `--write`).
4. **Deep-Dive Pointers:** Offer to run `spechatch understand <ID>` on 1–2 recent flagship specs and remind the teammate of everyday slash commands (`/spechatch-context`, `/spechatch-driven-development`, `/spechatch-planning-poker`, `/spechatch-review`, `/spechatch-retro`, `/spechatch-setup-wizard`, `/spechatch-ask`).
