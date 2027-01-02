---
name: spechatch-triage
description: "Triage bugs and incidents using spechatch search, spechatch link list, bugfix/hotfix allocation, failing regression tests (--lint-tests), and test attribution."
---
<!-- managed-by: spechatch -->

# Bugfix & Hotfix Triage Skill (spechatch)

Follow a disciplined, spec-grounded root-cause and regression workflow when investigating a bug, CI failure, or production incident.

## Workflow
1. **Search Prior Context, Lessons & External Tickets:** Run `spechatch search "<symptom or module>" --json` and `spechatch lessons list` to surface related specs, `DEC-*` decisions, file-scoped `LL-*` lessons (also auto-matched by `error_signature` during `spechatch test run`), and closed rationales, plus `spechatch link list --ref <REF> --json` (or `--remote` with Incubator) if an external Jira/GitHub/Linear ticket is referenced.
2. **Classify, Allocate & Walk the Lifecycle:** Decide with the user whether the issue warrants a `bugfix` (standard defect) or `hotfix` (urgent production/CI fix), allocate via `spechatch_new_spec(kind="bugfix"|"hotfix", title="...")` (or CLI `spechatch new bugfix|hotfix "..." --link <url_or_ref>`), and walk the full lifecycle (`clarified` → `approved` → `in_progress`) via `spechatch_spec_lifecycle` before editing code.
3. **Enforce a Real Failing Regression Test First:** Write a minimal automated test that reproduces the failure before applying the fix, link it in `tests.paths`, and verify with `spechatch verify --staged --lint-tests` so no empty or fake-green assertions slip through.
4. **Verify, Attribute & Sync:** Apply the minimal safe fix, run `spechatch test run` (`spechatch_test_run`) to attribute JUnit health, check off all BDD `AC-*` items, and sync `specs/ROADMAP.md` (`spechatch_roadmap_sync`).
