# 000040 — Technical Plan

1. Create `src/spechatch/changelog.py` with:
   - `parse_semver_key(ver)` for accurate SemVer descending sort.
   - `build_changelog(config, cwd, *, version=None, include_unreleased=False, base_dir=None) -> ChangelogReport`.
   - `render_changelog_markdown(report, *, single_version=False) -> str` (Keep a Changelog format).
   - `write_changelog(output_path, content)` using UTF-8 + `newline="\n"`.
2. Wire `spechatch changelog` in `src/spechatch/cli.py` (`LOCAL_COMMANDS`, subparser, `_cmd_changelog` handler).
3. Add `changelog` to `COMMAND_DOCS` in `src/spechatch/manpage.py` and document it in `README.md`.
4. Upgrade `.github/workflows/ci.yml` and `.github/workflows/release.yml` to `actions/checkout@v7`, `astral-sh/setup-uv@v10`, and `softprops/action-gh-release@v3`.
5. Add `tests/test_changelog.py` and update `tests/test_ci_and_packaging.py` to assert Node 24-native action versions.
6. Generate `CHANGELOG.md` at repo root and verify locally.
