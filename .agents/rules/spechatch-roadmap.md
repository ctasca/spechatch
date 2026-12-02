---
trigger: model_decision
description: Register completed specs in specs/ROADMAP.md with SemVer version, spec link, description, and completion timestamp, and check off completed acceptance criteria.
---
<!-- managed-by: spechatch -->

Whenever a spec implementation under `specs` reaches a complete status (`done`), update the spec and register it in `specs/ROADMAP.md` (creating the file if needed).

## Rules:
- Check off (`- [x]`) all completed acceptance criteria and task items in the spec before committing.
- For test-required kinds (`epic`, `spec`, `bugfix`, `hotfix`, `code-review`), ensure all linked tests pass before marking the spec complete.
- Record an entry in `specs/ROADMAP.md` with:
  1. **Version**: The SemVer version in which the spec shipped.
  2. **Spec**: Relative link to the spec file or folder.
  3. **Description**: Concise summary of what was implemented.
  4. **Completed At**: Completion timestamp (`YYYY-MM-DD HH:MM` or ISO 8601).
