---
trigger: always_on
---
<!-- managed-by: spechatch -->

Author and revise specifications under `specs` before implementing code changes in `spechatch`.

## Rules:
- Always read `specs/constitution.md` and review active Architectural Decisions (`specs/decisions` / `spechatch decisions list`) and Lessons Learned (`specs/lessons` / `spechatch lessons list`) before drafting a new spec or architectural plan.
- Place each spec in its configured folder under `specs`:
- `epic` → `specs/epics` (artifacts: EPIC.md)
- `spec` → `specs/` (artifacts: specification.md, plan.md, tasks.md)
- `bugfix` → `specs/bugfixes` (artifacts: single)
- `hotfix` → `specs/hotfixes` (artifacts: single)
- `brainstorm` → `specs/brainstorms` (artifacts: single)
- `nice-to-have` → `specs/nice-to-have` (artifacts: single)
- `code-review` → `specs/reviews` (artifacts: single)
- Resolve ambiguities, edge cases, and error handling before starting implementation.
- For post-merge behavioral changes, revise the spec first so specifications stay aligned with code.
