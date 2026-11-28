# 000015 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/junit.py`**:
  - Add `detect_git_commit_and_branch(cwd: Path) -> tuple[str | None, str | None]`.
  - Add `run_configured_runners(config, cwd, *, runner_filter=None) -> tuple[list[JUnitCase], list[str]]`: runs selected `tests.runners` with a `TemporaryDirectory` `{report}` path, collects JUnit cases (even when a runner exits non-zero due to test failures), and returns `(cases, runner_errors)`.
- **`src/spechatch/cli.py`**:
  - Route `spechatch test run` to `_cmd_test_run()` (adding `--runner` to `test_parser`), reusing `attribute_cases_to_specs()` and `client.ingest_tests()`.
- **`spechatch.project.yml`, `README.md`, `spechatch-incubator-blueprint.md`**:
  - Update `spechatch.project.yml` pytest runner to include `--extra incubator`.
  - Document `spechatch test run [--runner NAME] [--commit SHA] [--branch NAME] [--remote]` in `README.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies.

## 3. Test Strategy

- `tests/test_junit_ingest_and_webhooks.py`: add end-to-end test for `spechatch test run --remote` (passing + failing specs, auto-detected/explicit commit & branch, `--runner` filter, unknown runner error, and unconfigured runner error).
