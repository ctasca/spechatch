# AGENTS.md — AI Agent Instructions for `spechatch`

This repository follows **Spec-Driven Development (SDD)** governed by `spechatch`.

## Required Orientation
1. Read [`specs/constitution.md`](specs/constitution.md) for immutable stack, architecture, and security guardrails.
2. Call `spechatch_context` (MCP) or run `uv run spechatch status` to load active specs, active architectural decisions (`DEC-*`), scoped retrospective lessons (`LL-*`), and roadmap state.
3. Review repository rules under [`.agents/rules/`](.agents/rules/) and skills under [`.agents/skills/`](.agents/skills/).

## Core Guardrails
- **Spec-First:** Allocate every feature, bugfix, or hotfix via `spechatch_new_spec` / `spechatch new` with BDD `GIVEN / WHEN / THEN` acceptance criteria before implementing code.
- **Status Transitions:** Transition spec statuses via `spechatch_spec_lifecycle(action="transition", spec_id=..., status=...)` or `spechatch transition <id> <status>` — never hand-edit `status:` without syncing.
- **Human Checkpoints:** Always obtain human approval before transitioning specs into `approved` or `done`.
- **GitFlow & SemVer:** Branch from `develop` (never commit directly to `main` or `develop`), bump SemVer via `spechatch_version(action="bump", changelog=True)` / `make bump-version` so manifests and `CHANGELOG.md` stay synchronized.
- **Canonical Commands (always via `make` / `uv run`):**
  - `make lint` — `ruff check` & `ruff format --check`
  - `make typecheck` — `mypy src/spechatch`
  - `make test` / `spechatch_test_run` — full `pytest` suite with spec attribution
  - `make bump-version` / `spechatch_version` — synchronized SemVer bump
- **Typed Settings:** Always read `SPECHATCH_*` environment variables through `SpechatchSettings` (`get_settings()` in `src/spechatch/settings.py`).
- **MCP Surface Budget:** Maintain **11 tools (`full`) / 5 tools (`core`)** within `<= 18,500` / `<= 8,500` schema character budgets.
