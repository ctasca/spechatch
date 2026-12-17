---
name: spechatch-roadmap-summarize
description: Generate audience-aware roadmap, release, sprint, or executive summaries grounded in spechatch roadmap summarize.
---
<!-- managed-by: spechatch -->

# Roadmap Summary Skill (spechatch)

Generate audience-tailored portfolio, release, sprint, or executive summaries strictly grounded in SpecHatch roadmap data.

## Workflow
1. **Gather Grounded Roadmap Data First:** Run `spechatch roadmap summarize --format json` (add `--since YYYY-MM-DD`, `--version X.Y.Z`, `--epic E-XXXX`, `--audience executive|pm|technical`, or `--include-decisions` as requested) to retrieve deterministic counts, epic roll-ups, completed/active/blocked specs, and architectural decisions.
2. **Tailor the Narrative to the Audience:**
   - **Executive / PM / Stakeholder:** Highlight delivered value, epic progress, upcoming milestones, and key risks in plain language — omit raw file paths and low-level code identifiers.
   - **Technical / Engineering:** Include spec IDs, version targets, epic dependencies, active blockers, and key `DEC-*` architectural decisions (pair with `spechatch changelog` if release notes are requested).
3. **Stay Strictly Grounded:** Only report specs, versions, counts, and decisions present in the JSON output. If a filter matches zero specs, state that clearly instead of inventing items.
