---
trigger: always_on
---

Always run `make check` before making any git commit — and **always ask the user for confirmation before running `make check`**.

## Rules:
- Always ask the user before executing `make check` (do not run it automatically without confirmation).
- Before executing `git commit`, once confirmed by the user, run `make check`, which executes all required verification steps in one command:
  - `make lint` (`uv run ruff check` and `uv run ruff format --check`)
  - `make typecheck` (`uv run mypy src/spechatch`)
  - `make test` (`uv run pytest`)
- Ensure every check passes with 0 issues before creating the commit.
