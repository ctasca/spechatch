---
trigger: model_decision
description: "Commit and merge message SemVer suffix conventions and synced manifest list for spechatch releases."
---

Repo-specific SemVer commit conventions for `spechatch` (extends `spechatch-always-bump-semver-version.md`):

## Rules:
- Bumping via `spechatch_version(action="bump", target="patch"|"minor"|"major"|"x.y.z", changelog=True)` (or `make bump-version PART=...`) synchronizes `pyproject.toml`, `uv.lock`, `README.md`, `CHANGELOG.md`, and Incubator — stage all updated files in the commit.
- Always end commit and merge subjects with the bumped SemVer version:
  - Spec / bugfix / hotfix commits: `(spec <id>, v<new_version>)` or `(<id>, v<new_version>)` (e.g. `feat(security): ... (spec 000087, v0.79.0)`, `fix(tests): ... (HF-0011, v0.79.1)`).
  - Non-spec chore/docs commits: `(v<new_version>)`.
  - `--no-ff` merge commits into `develop`: `Merge <branch> into develop (v<new_version>)`.
