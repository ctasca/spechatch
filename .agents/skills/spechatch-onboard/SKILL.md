---
name: spechatch-onboard
description: "Give a new teammate or brownfield repo a 5-minute SDD tour via setup summarize, status --board, doctor, decisions list, and hatch --dry-run."
---
<!-- managed-by: spechatch -->

# 5-Minute Teammate & Brownfield Onboarding Skill (spechatch)

Give a new developer (or a team adopting SpecHatch on an existing codebase) an instant, read-only, grounded tour of how `spechatch` is structured, configured, and governed.

## Workflow
1. **Secret-Free Workspace Overview:** Run `spechatch setup summarize --format json` (or `--format markdown`) and `spechatch doctor` to verify toolchain health, canonical command entrypoints, IDE targets, and Incubator connectivity.
2. **Roadmap & Active Work Snapshot:** Run `spechatch status --board` and `spechatch decisions list --json` to show active epics/specs, current release version, and key `DEC-*` architectural decisions (including rejected alternatives).
3. **Brownfield Discovery (Read-Only):** If the repo has uncovered source modules or zero specs, run `spechatch hatch --dry-run --json` to preview candidate code surfaces without writing files (pause before running `--write`).
4. **Deep-Dive Pointers:** Offer to run `spechatch understand <ID>` on 1–2 recent flagship specs and remind the teammate of everyday slash commands (`/spechatch-context`, `/spechatch-driven-development`, `/spechatch-review`, `/spechatch-ask`).
