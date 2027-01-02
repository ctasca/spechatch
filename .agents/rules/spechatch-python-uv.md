---
trigger: always_on
---
<!-- managed-by: spechatch -->

Use `uv` and strict modern Python tooling in `spechatch`.

## Rules:
- Always invoke Python tools via `uv run` (never bare `python`, `pytest`, `ruff`, or `mypy`).
- Always add dependencies with `uv add` (never hand-edit `pyproject.toml` dependencies directly), ask for confirmation before installing new packages, and keep `pyproject.toml` and `uv.lock` synchronized.
- Maintain type annotations and pass formatting, linting, and static type checks with 0 issues.
