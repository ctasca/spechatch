---
name: spechatch-understand
description: "Explain what was implemented for any spec, epic, bugfix, or hotfix (technical or non-technical) grounded in spechatch understand."
---
<!-- managed-by: spechatch -->

# Spec Comprehension Skill (spechatch)

Explain what was actually implemented for any SpecHatch spec, epic, bugfix, or hotfix ID in either a technical or non-technical brief.

## Workflow
1. **Gather Grounded Evidence First:** Run `spechatch understand <ID> --format json` (pass `--no-git` only if outside a Git repo) to retrieve the structured spec summary, epic child roll-up, verified Acceptance Criteria, Git commits and diff stats, extracted code surfaces, and linked test counts.
2. **Match the Requested Audience:**
   - **Technical (default):** Walk through architecture/plan highlights, linked decisions (`DEC-*`), owned/modified files, extracted endpoints/commands/models, test suites, and commit history. Run `spechatch understand <ID> --audience technical` if the user wants the raw deterministic report.
   - **Non-technical (PM / stakeholder / executive):** Translate the verified `THEN` outcomes and epic deliverables into clear plain-English user impact and delivery status, omitting raw file paths, diff stats, and low-level code symbols. Run `spechatch understand <ID> --audience non-technical` for a deterministic brief.
3. **Stay Strictly Grounded:** Only cite files, behaviors, commits, and test counts present in the evidence bundle or verified directly on disk. If a spec is still `draft` with no commits, state clearly that it has not been implemented yet.
