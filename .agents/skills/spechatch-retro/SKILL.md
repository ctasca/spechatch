---
name: spechatch-retro
description: "Run evidence-based sprint, release, or epic retrospectives grounded in spechatch retro and turn friction/defect findings into LL-* lessons or DEC-* decisions."
---
<!-- managed-by: spechatch -->

# Evidence-Based Retrospective Skill (spechatch)

Run deterministic sprint, release, or epic retrospectives grounded in `spechatch retro` lifecycle data and convert findings into durable guardrails.

## Workflow
1. **Gather Grounded Evidence:** Run `spechatch retro --format json` (add `--since 7d|2w|1m`, `--from YYYY-MM-DD`, `--to YYYY-MM-DD`, `--epic E-XXXX`, or `-o PATH` as needed) to retrieve delivery counts, defect ratio, friction hotspots (repair-loop stalls, post-merge `Change Delta` revisions, blocked/stale specs), and captured memory.
2. **Present the Retrospective:** Summarize What Went Well (shipped specs, smooth velocity), Friction & Defects (hotspots, defect ratio), and Memory Gaps (`defects_without_lessons`).
3. **Close the Loop:** For any `BUG-*` or `HF-*` missing a lesson, offer to record one via `spechatch lessons add --source-spec <ID> ...` (or promote recurring patterns into `DEC-*` decisions / rules with user confirmation).
