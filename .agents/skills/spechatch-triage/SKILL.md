---
name: spechatch-triage
description: "Triage bugs and incidents using spechatch search, spechatch link list, bugfix/hotfix allocation, failing regression tests (--lint-tests), and test attribution."
---
<!-- managed-by: spechatch -->

# Bugfix & Hotfix Triage Skill (spechatch)

Follow a disciplined, spec-grounded root-cause and regression workflow when investigating a bug, CI failure, or production incident.

## Workflow
1. **Search Prior Context & External Tickets:** Run `spechatch search "<symptom or module>" --json` to surface related specs, `DEC-*` decisions, and closed rationales, and run `spechatch link list --ref <REF> --json` (or `--remote` with Incubator) if an external Jira/GitHub/Linear ticket is referenced.
2. **Classify & Allocate the Spec:** Decide with the user whether the issue warrants a `bugfix` (standard defect) or `hotfix` (urgent production/CI fix), then allocate via `spechatch_new_spec(kind="bugfix"|"hotfix", title="...")` (then attach external tickets via `spechatch link add <id> <url_or_ref>`) or CLI `spechatch new bugfix|hotfix "..." --link <url_or_ref>`.
3. **Enforce a Real Failing Regression Test First:** Write a minimal automated test that reproduces the failure before applying the fix, link it in `tests.paths`, and verify with `spechatch verify --staged --lint-tests` so no empty or fake-green assertions slip through.
4. **Verify, Attribute & Sync:** Apply the minimal safe fix, run `spechatch test run` (`spechatch_test_run`) to attribute JUnit health, check off all BDD `AC-*` items, and sync `specs/ROADMAP.md` (`spechatch_roadmap_sync`).
