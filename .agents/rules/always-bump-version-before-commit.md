---
trigger: always_on
---

Always bump the application version number before making any git commit.

## Rules:
- Before executing `git commit`, always determine the Semantic Versioning (SemVer) bump:
  - **PATCH** (`x.y.Z`): Bug fixes, styling adjustments, refactors, responsive fixes, type fixes.
  - **MINOR** (`x.Y.0`): New features, new endpoints, new components, backward-compatible additions.
  - **MAJOR** (`X.0.0`): Incompatible API or architectural breaking changes.
- Synchronize the new version across all project manifests, `CHANGELOG.md`, and Incubator at once:
  - **Preferred (when the `spechatch` MCP server is available):** call `spechatch_version(action="bump", target="patch" | "minor" | "major" | "x.y.z", changelog=True)` so `CHANGELOG.md` and Incubator `auto_sync` update together reliably even from sandboxed terminals.
  - **CLI fallback (when MCP is unavailable):**
    - `make bump-version` or `make bump-version PART=patch` (for patch bumps)
    - `make bump-version PART=minor` (for minor bumps)
    - `make bump-version PART=major` (for major bumps)
    - `make bump-version VERSION=x.y.z` (for explicit target version)
- The built-in bumper (`spechatch_version` MCP tool or `make bump-version`) automatically synchronizes:
  1. `pyproject.toml`: Updates `version = "<new_version>"`.
  2. `uv.lock`: Runs `uv sync` to update the lockfile.
  3. `README.md`: Updates version badge `![Version](https://img.shields.io/badge/version-<new_version>-6366f1)`.
  4. Incubator `current_version` (when `auto_sync` is enabled).
- Regenerate `CHANGELOG.md` from specs (`uv run spechatch changelog -o CHANGELOG.md`) whenever shipping a versioned spec, bugfix, or hotfix so `CHANGELOG.md` stays in sync with `pyproject.toml` and `specs/ROADMAP.md`.
- Ensure all checks pass before committing (avoid running `mypy`/`pytest` twice):
  - If `make lint`, `make typecheck`, and `spechatch_test_run` (or `make test`) have already passed after the final **code/test** edit (`src/`, `tests/`), do **not** re-run `spechatch_test_run`, `make test`, or `make check` after a manifest/docs-only version bump (`pyproject.toml`, `uv.lock`, `README.md`, `CHANGELOG.md`, `specs/ROADMAP.md`, spec frontmatter) — only run `uv run spechatch verify` (and `make lint` if Python files changed).
  - Otherwise, ask the user for confirmation before running `make check` (executes `lint`, `typecheck`, `test` with 0 issues).
- Stage all updated version files (`pyproject.toml`, `uv.lock`, `README.md`, and `CHANGELOG.md` when updated) as part of the commit.
- Always include the bumped SemVer version in commit and merge subjects:
  - Feature/bugfix/hotfix commits: end with `(spec <id>, v<new_version>)` or `(<id>, v<new_version>)` (e.g. `feat(security): ... (spec 000087, v0.79.0)`, `fix(tests): ... (HF-0011, v0.79.1)`).
  - Non-spec chore/docs commits: end with `(v<new_version>)` (e.g. `chore(community): ... (v0.78.1)`).
  - `--no-ff` merge commits into `develop`: end with `(v<new_version>)` (e.g. `Merge hotfix/HF-0011-... into develop (v0.79.1)`).
