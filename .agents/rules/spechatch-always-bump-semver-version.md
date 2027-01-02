---
trigger: always_on
---
<!-- managed-by: spechatch -->

Always bump the Semantic Versioning (SemVer) version before executing any `git commit` in `spechatch`.

## Rules:
- Activate and follow the `spechatch-semver` skill (`PATCH`, `MINOR`, or `MAJOR`) before every commit.
- Prefer `spechatch_version(action="bump", changelog=True)` via MCP when available, or run `make bump-version` to keep all project version manifests and `CHANGELOG.md` synchronized and stage them together in the commit.
- If tests already passed after the final code/test edit, do not re-run the full test suite after a manifest/docs-only version bump — run `spechatch verify` instead.
