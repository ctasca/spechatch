# spechatch — Project Constitution

<!-- managed-by: spechatch (starter template; edit freely for your project) -->

> **Phase 0 Guardrails:** This document defines the persistent engineering principles,
> technology constraints, security rules, and quality gates that govern all human and AI
> agent work in this repository.

## 1. Purpose & SDD Principles

- **Specification as Source of Truth:** Define intent (`specification.md`), architecture
  (`plan.md`), and atomic tasks (`tasks.md`) before writing implementation code.
- **Eliminate the Ambiguity Tax:** Resolve edge cases, empty states, and error handling
  during clarification before moving to implementation.
- **Human Orchestration:** AI agents draft and execute bounded tasks; humans review and
  approve phase checkpoints.
- **Living Specifications:** Post-merge behavioral changes start by revising the spec first.

## 2. Technology Stack & Tooling

- **Languages:** Python
- **Frameworks / Libraries:** pydantic-settings
- **Package Managers:** uv

## 3. Architecture & Coding Standards

- Keep modules focused, strongly typed, and covered by automated tests.
- Prefer explicit contracts and schemas over ad-hoc dictionaries or untyped payloads.
- Keep changes scoped to the active spec; avoid unrelated refactors in feature PRs.

## 4. Security & Configuration Guardrails

- Never hardcode secrets, tokens, or credentials in source code or spec files.
- Read runtime environment variables through typed configuration settings rather than
  scattered raw environment lookups.
- Validate all external inputs at system boundaries.

## 5. Canonical Commands & Quality Gates

### `make` (`Makefile`) (strict: always use this entrypoint)

- `make test` — Run test suite
- `make lint` — Run linters and format checks
- `make format` — Auto-fix lint issues and format code
- `make typecheck` — Run static type checking
- `make check` — Run full quality gate (lint, typecheck, test) *(requires user confirmation)*
- `make bump-version` — Bump SemVer across project manifests
- `make build-wheel` — Build Python distribution wheel

### Configured Test Runners

- **pytest:** `uv run pytest {targets} --junitxml={report}`

## 6. Spec & Branching Governance

- **Enforcement Mode:** `strict`
- **Specs Directory:** `specs`
- **Roadmap File:** `specs/ROADMAP.md`
- **Constitution File:** `specs/constitution.md`
- **Test-Required Kinds:** `epic`, `spec`, `bugfix`, `hotfix`, `code-review`
