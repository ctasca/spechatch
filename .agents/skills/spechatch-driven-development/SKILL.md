---
name: spechatch-driven-development
description: "End-to-end Spec-Driven Development (SDD) workflow for spechatch using spechatch: constitution guardrails, active architectural decisions, specify, clarify, inspect, plan, atomic tasks, implementation, verification, and roadmap sync."
---
<!-- managed-by: spechatch -->

# Spec-Driven Development (`spechatch`)

Follow this phased SDD workflow for every feature, bugfix, hotfix, or architectural change in `spechatch`.

## Project Layout (from `spechatch.project.yml`)
- **Constitution:** `specs/constitution.md`
- **Specs Directory:** `specs`
- **Decisions Directory:** `specs/decisions`
- **Lessons Directory:** `specs/lessons`
- **Roadmap File:** `specs/ROADMAP.md`
- **Enforcement Mode:** `strict`
- **Configured Kinds:** `epic` (`epics`), `spec` (`.`), `bugfix` (`bugfixes`), `hotfix` (`hotfixes`), `brainstorm` (`brainstorms`), `nice-to-have` (`nice-to-have`), `code-review` (`reviews`)
- **Test-Required Kinds:** `epic`, `spec`, `bugfix`, `hotfix`, `code-review`

## Workflow Phases
1. **Constitution, Decisions & Lessons (Phase 0):** Read `specs/constitution.md` and call `spechatch_context` (or run `spechatch decisions list` / `spechatch lessons list`) to load active architectural decisions, rejected alternatives, and scoped retrospective lessons (`LL-*`) before drafting or editing code.
2. **Specify (Phase 1):** Allocate specs via `spechatch new` / `spechatch_new_spec` (never invent ad-hoc IDs) — or bootstrap starter draft specs on an existing brownfield codebase with `spechatch hatch --dry-run` / `spechatch hatch -i`; define clear intent, scope/non-goals, and testable BDD (`GIVEN / WHEN / THEN`) or EARS acceptance criteria in `specs`.
3. **Clarify & Inspect (Phase 2):** Run `spechatch clarify <id>` / `spechatch_clarify` and `spechatch inspect <id>` / `spechatch_verify(mode="inspect")` — resolve edge cases, empty states, and error handling with zero unresolved `[NEEDS CLARIFICATION]` markers or template conformance errors.
4. **Plan, Estimate & Tasks (Phases 3–4):** Translate intent into `plan.md` (architecture, contracts, tests) and `tasks.md` (small, dependency-ordered chunks), optionally size complexity with `/spechatch-planning-poker` / `spechatch estimate <id> <points>`, then pause for human checkpoint approval. For multi-spec epics, inspect progress or claim the next unblocked child via `spechatch_epic(epic_id=..., action="status"|"next")`.
5. **Implement, Verify & Sync (Phases 5–6):** Always transition spec statuses via `spechatch_spec_lifecycle(action="transition", spec_id=..., status=...)` (or `spechatch transition <id> <status>`) — never hand-edit `status:` without syncing — so `specs/ROADMAP.md`, Incubator, and the Live Spec Board (`spechatch board` / `spechatch board --local`) reflect every phase (`approved`, `in_progress`, `in_review`, `done`) in real time. Execute tasks on a feature branch; run `spechatch verify --staged --lint-tests` / `spechatch_verify(mode="verify", staged=True)` (or `spechatch verify --diff <base> --lint-tests --coverage` / `spechatch ci pr-comment` in CI/PRs; `scope:` globs enforce `verify.live_spec_drift`, `verify.strict_scope`, `verify.lint_tests`, and `verify.coverage` alongside governed-file decision & lesson reminders); run `spechatch test run` / `spechatch_test_run` for test-required kinds (`epic`, `spec`, `bugfix`, `hotfix`, `code-review`) so JUnit health is attributed; check off acceptance criteria; and sync `specs/ROADMAP.md` / `CHANGELOG.md` via `spechatch roadmap sync` / `spechatch_roadmap_sync` and `spechatch_version(action="bump", changelog=True)` before committing.

## Canonical Project Commands
- `make test` — Run test suite
- `make lint` — Run linters and format checks
- `make format` — Auto-fix lint issues and format code
- `make typecheck` — Run static type checking
- `make check` — Run full quality gate (lint, typecheck, test) *(requires user confirmation)*
- `make bump-version` — Bump SemVer across project manifests
- `make build-wheel` — Build Python distribution wheel
