# 000148 — Atomic Tasks

- [x] **T1 — Config schema & `sync_changelog()` helper:** Add `paths.changelog_file` and `changelog.auto_sync` to `src/spechatch/config.py`, implement `ChangelogSyncResult` + `sync_changelog()` (with CRLF normalization) in `src/spechatch/changelog.py`, and sync `spechatch.project.yml` + `docs/project-config-reference.md`.
- [x] **T2 — CLI & `verify` integration:** Add `--changelog` / `--no-changelog` flags to `roadmap sync` and `version bump` in `src/spechatch/cli.py`, add `changelog_drift` check in `src/spechatch/verify.py`, update `src/spechatch/manpage.py`, and regenerate `docs/cli-reference.md`.
- [x] **T3 — MCP integration:** Add `changelog: bool | None = None` to `spechatch_roadmap_sync` and `spechatch_version` in `src/spechatch/mcp_server.py` within the `<= 18,500`-char schema budget and `>= 20`-char TDQS descriptions.
- [x] **T4 — Tests & quality gates:** Add comprehensive tests in `tests/test_changelog.py`, `tests/test_verify.py`, and `tests/test_mcp_server.py` covering AC-1..AC-4, then run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
