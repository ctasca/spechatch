# 000083 — Atomic Tasks

- [x] **T1 — Build `self_update` module:** Create `src/spechatch/self_update.py` with `SelfUpdatePlan`, `detect_install_method`, `fetch_latest_pypi_version`, SemVer comparison, and safe `shell=False` execution with post-upgrade hints.
- [x] **T2 — Wire `spechatch setup self-update` CLI & docs:** Register `self-update` under `setup` in `src/spechatch/cli.py`, update `src/spechatch/manpage.py`, and regenerate `docs/cli-reference.md`.
- [x] **T3 — Add comprehensive tests:** Create `tests/test_setup_self_update.py` covering `AC-1`–`AC-5` and network error handling (all PyPI/subprocess calls mocked).
- [x] **T4 — Verify gates & complete Epic `E-0005`:** Run `spechatch verify`, `spechatch_test_run(remote=true)`, check off `AC-1`–`AC-5` in `000083` and `AC-1`–`AC-4` in `E-0005`, bump MINOR version (`0.76.0`) via MCP `spechatch_version`, sync via MCP `spechatch_roadmap_sync`, and confirm `make check` with the user before committing.
