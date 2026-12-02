---
name: spechatch-driven-development
description: "End-to-end Spec-Driven Development (SDD) workflow for spechatch using spechatch: constitution guardrails, specify, clarify, plan, atomic tasks, implementation, verification, and roadmap sync."
---
<!-- managed-by: spechatch -->

# Spec-Driven Development (`spechatch`)

Follow this phased SDD workflow for every feature, bugfix, hotfix, or architectural change in `spechatch`.

## Project Layout (from `spechatch.project.yml`)
- **Constitution:** `specs/constitution.md`
- **Specs Directory:** `specs`
- **Roadmap File:** `specs/ROADMAP.md`
- **Enforcement Mode:** `strict`
- **Configured Kinds:** `epic` (`epics`), `spec` (`.`), `bugfix` (`bugfixes`), `hotfix` (`hotfixes`), `brainstorm` (`brainstorms`), `nice-to-have` (`nice-to-have`), `code-review` (`reviews`)
- **Test-Required Kinds:** `epic`, `spec`, `bugfix`, `hotfix`, `code-review`

## Workflow Phases
1. **Constitution (Phase 0):** Read `specs/constitution.md` before drafting or editing specs.
2. **Specify (Phase 1):** Define clear intent, scope/non-goals, and testable acceptance criteria (EARS `WHEN ... SHALL ...` or `Given/When/Then`) in `specs`.
3. **Clarify (Phase 2):** Surface and resolve edge cases, empty states, and error handling — leave zero unresolved `[NEEDS CLARIFICATION]` markers before planning.
4. **Plan & Tasks (Phases 3–4):** Translate intent into `plan.md` (architecture, contracts, tests) and `tasks.md` (small, dependency-ordered chunks), then pause for human checkpoint approval.
5. **Implement & Verify (Phases 5–6):** Execute tasks on a feature branch, run linked tests, check off acceptance criteria, and update `specs/ROADMAP.md` before committing.

## Canonical Project Commands
- `make test` — Run test suite
- `make lint` — Run linters and format checks
- `make format` — Auto-fix lint issues and format code
- `make typecheck` — Run static type checking
- `make check` — Run full quality gate (lint, typecheck, test) *(requires user confirmation)*
- `make bump-version` — Bump SemVer across project manifests
- `make build-wheel` — Build Python distribution wheel
