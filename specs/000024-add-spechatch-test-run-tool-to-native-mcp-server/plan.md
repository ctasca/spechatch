# 000024 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/mcp_server.py`**:
  - Import `JUnitParseError`, `attribute_cases_to_specs`, `detect_git_commit_and_branch`, `run_configured_runners` from `spechatch.junit`.
  - Add `SpechatchMCPToolset.test_run(runner=None, commit=None, branch=None, remote=None) -> dict[str, Any]`.
  - Register `@mcp.tool() def spechatch_test_run(...)` in `create_mcp_server()`.
- **`README.md`**:
  - Mention `spechatch_test_run` in the `spechatch mcp` documentation.

## 2. Data Contracts & Dependencies

- Zero new dependencies; reuses `src/spechatch/junit.py` and `IncubatorClient.ingest_tests()`.

## 3. Test Strategy

- `tests/test_mcp_auto_sync.py` (or `tests/test_mcp_server.py`):
  - Local `test_run` executing a fast configured Python JUnit writer runner, attributing passing and failing test cases to linked specs.
  - Remote `test_run` with `SPECHATCH_INCUBATOR_AUTO_SYNC=true` ingesting `healthy` / `regressed` to TestClient Incubator and verifying `/roadmap` reflects `health == "healthy"`.
  - Unreachable Incubator: graceful local fallback with `"warning"` under implicit auto-sync, strict `"error"` under explicit `remote=True`.
  - Missing/unknown runner returns `{"error": ...}`.
