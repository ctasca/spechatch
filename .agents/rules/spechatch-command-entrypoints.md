---
trigger: always_on
---
<!-- managed-by: spechatch -->

Canonical command entrypoints for `spechatch` (generated from `spechatch.project.yml`).

## Rules:
- You **MUST** execute project tasks exclusively through the declared canonical entrypoint(s) below and NEVER invoke raw underlying commands directly.
- Inspect the entrypoint file before running a task; if a workflow is missing, propose adding a target rather than bypassing it.

### `make` (`Makefile`)
- **Do not run raw:** `pytest`, `ruff`, `mypy`
- `make test` — Run test suite
- `make lint` — Run linters and format checks
- `make format` — Auto-fix lint issues and format code
- `make typecheck` — Run static type checking
- `make check` — Run full quality gate (lint, typecheck, test) *(ask user for confirmation first)*
- `make bump-version` — Bump SemVer across project manifests
- `make build-wheel` — Build Python distribution wheel
