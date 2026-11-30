# 000024 — Atomic Tasks

- [x] **T1 — Add `test_run` & `spechatch_test_run` to `src/spechatch/mcp_server.py`:** Wire `run_configured_runners`, `attribute_cases_to_specs`, `detect_git_commit_and_branch`, and `_resolve_remote` into `SpechatchMCPToolset` and `create_mcp_server`.
- [x] **T2 — Tests & docs:** Add unit & remote-ingest tests for `spechatch_test_run` (local, auto-sync, graceful fallback, strict error, unknown runner), update `README.md`, and verify with `spechatch verify`.
