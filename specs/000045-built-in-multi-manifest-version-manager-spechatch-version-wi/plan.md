# 000045 — Technical Plan

1. Create `src/spechatch/versioning.py` implementing SemVer + CalVer calculation, section-scoped TOML (`pyproject.toml`, `Cargo.toml`), JSON (`package.json`, `package-lock.json`), `VERSION`, and `README.md` badge updaters, plus `uv lock --offline` sync.
2. Wire `spechatch version [show | bump]` in `src/spechatch/cli.py` (`LOCAL_COMMANDS`), `src/spechatch/manpage.py` (`COMMAND_DOCS`), and `README.md`.
3. Update `Makefile` `bump-version` target to dogfood `uv run --all-extras spechatch version bump`.
4. Add unit tests in `tests/test_versioning.py` and verify locally.
