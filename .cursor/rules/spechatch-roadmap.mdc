---
trigger: model_decision
description: "Regenerate specs/ROADMAP.md via spechatch roadmap sync when specs complete or decisions change, attribute linked test results, and check off completed acceptance criteria."
---
<!-- managed-by: spechatch -->

Whenever a spec implementation under `specs` reaches a complete status (`done`) or an architectural decision changes, update the spec frontmatter and regenerate `specs/ROADMAP.md` deterministically.

## Rules:
- Check off (`- [x]`) all completed acceptance criteria (`AC-*`) and task items in the spec before committing.
- For test-required kinds (`epic`, `spec`, `bugfix`, `hotfix`, `code-review`), run `spechatch test run` / `spechatch_test_run` (in addition to canonical project checks) so linked JUnit test health is attributed before marking the spec complete.
- Never hand-edit generated Markdown tables in `specs/ROADMAP.md` — run `spechatch roadmap sync` (or `spechatch_roadmap_sync`) to keep both spec tables and the `## Architectural Decisions` ledger synchronized with SemVer versions, links, and timestamps.
