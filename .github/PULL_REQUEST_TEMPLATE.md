## Summary

<!-- Briefly describe what this PR changes and why. -->

- **Related Spec / Bugfix / Hotfix ID:** <!-- e.g. `000086`, `BUG-0014`, `HF-0010`, or `N/A` (docs/chore) -->
- **Related Issue:** <!-- e.g. Fixes #123 -->

## Changes

- ...

## Verification & Quality Gate

- [ ] Targets **`develop`** (not `main`)
- [ ] Follows [CONTRIBUTING.md](./CONTRIBUTING.md) and [specs/constitution.md](./specs/constitution.md)
- [ ] Spec / bugfix / hotfix Acceptance Criteria (`AC-*`) are verified and checked off (if applicable)
- [ ] `specs/ROADMAP.md` is synchronized (`uv run --all-extras spechatch roadmap sync`) and `uv run --all-extras spechatch verify` passes with 0 findings
- [ ] `make check` (`ruff check`, `ruff format --check`, `mypy`, `pytest`) passes with 0 issues
- [ ] `uv run --all-extras spechatch security audit` passes with 0 findings
- [ ] SemVer version bumped across manifests (`pyproject.toml`, `uv.lock`, `README.md`) if releasing a versioned change
- [ ] Docs / `.env.example` updated if CLI flags, MCP tools, or `SPECHATCH_*` settings changed
