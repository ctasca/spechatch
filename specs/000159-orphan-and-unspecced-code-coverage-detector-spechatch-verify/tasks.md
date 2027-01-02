# 000159 — Atomic Tasks

- [x] **T1 — Add `VerifyConfig` coverage fields & sync config/docs (`LL-0001`):** Add `DEFAULT_COVERAGE_IGNORE`, `VerifyConfig.coverage`, and `VerifyConfig.coverage_ignore` in `src/spechatch/config.py`, and update `spechatch.project.yml` and `docs/project-config-reference.md`.
- [x] **T2 — Implement 3-bucket coverage detector in `src/spechatch/verify.py`:** Add `CoverageSummary`, `_evaluate_spec_coverage()`, `unspecced_code_change` findings with `expected`/`current`/`commit`, and `coverage`/`allow_orphan` params on `verify_repository()`.
- [x] **T3 — Wire CLI, CI PR comment/summary, and MCP `spechatch_verify`:** Add `--coverage` & `--allow-orphan` to `verify` and `ci pr-comment`, render coverage in `ci_init.py` and `ci_pr_comment.py`, and add `coverage: bool = False` to `spechatch_verify` in `mcp_server.py` within schema budgets.
- [x] **T4 — Tests, docs & quality gates (`DEC-0001`):** Write `tests/test_verify_coverage.py`, add concurrency check in `tests/test_concurrent_mcp_incubator_simulation.py`, regenerate `docs/cli-reference.md`, and pass `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
