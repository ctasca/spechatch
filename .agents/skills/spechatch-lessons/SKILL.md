---
name: spechatch-lessons
description: "Capture, query, retire, and promote file-scoped retrospective lessons learned (LL-*) grounded in spechatch lessons."
---
<!-- managed-by: spechatch -->

# Lessons Learned Memory Skill (spechatch)

Capture, query, retire, and promote file-scoped retrospective lessons (`LL-*`) in `specs/lessons` so recurring bugs, platform gotchas, and regressions never repeat.

## Workflow
1. **Query Before Editing:** Call `spechatch_context(touched_files=[...])` or run `spechatch lessons list --path <file> --json` / `spechatch search "<topic>" --kind lesson` to surface scoped `LL-*` guardrails.
2. **Capture Real Gotchas:** After fixing a non-trivial bugfix, hotfix, or platform quirk, run `spechatch lessons add --title "..." --severity high --source-spec HF-0001 --scope "src/..." --what-happened "..." --root-cause "..." --prevention "..." --verification "..."` (optionally `--error-signature "..."`).
3. **Keep Memory Clean:** Never dump trivial typos; retire obsolete lessons with `spechatch lessons retire LL-0001 --reason "..."`.
4. **Promote Recurring Patterns:** When a lesson repeats across specs, promote it into a durable guardrail via `spechatch lessons promote LL-0001 --to rule` (or `--to decision`) — always confirm with the user before writing to `.agents/rules/`.
