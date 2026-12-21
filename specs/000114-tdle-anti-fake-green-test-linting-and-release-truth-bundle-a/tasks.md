# 000114 — Atomic Tasks

- [x] **T1 — Extend `VerifyConfig` (`verify.lint_tests`):** Add opt-in `lint_tests: bool = False` to `VerifyConfig` in `src/spechatch/config.py`.
- [x] **T2 — Implement polyglot anti-fake-green test linter:** Create `src/spechatch/test_lint.py` covering Python (`ast`), JS/TS, Go, Rust, and PHP (`fake_green_empty_test`, `fake_green_trivial_assert`, `fake_green_unconditional_skip`, `fake_green_no_assertions`, `fake_green_syntax_error`), valid-assertion & inline-opt-out guards, and wire into `verify_repository()` in `src/spechatch/verify.py`.
- [x] **T3 — Implement Release Truth Bundle & verifier:** Create `src/spechatch/attest.py` with Pydantic `TruthBundle` schema, deterministic `bundle_sha256`, optional JUnit XML & SARIF JSON ingestion, and `verify_truth_bundle()` tamper + drift detection.
- [x] **T4 — Wire CLI & manpages:** Add `--lint-tests` to `spechatch verify`, add `spechatch attest` subcommand in `src/spechatch/cli.py`, and update `src/spechatch/manpage.py`.
- [x] **T5 — Update README & docs:** Document TDLE parity, `spechatch verify --lint-tests`, `verify.lint_tests`, and `spechatch attest` in `README.md`, `docs/cli-reference.md`, and `docs/project-config-reference.md`.
- [x] **T6 — Tests & verification:** Add `tests/test_tdle_test_lint.py` and `tests/test_tdle_attest.py`, run `spechatch_test_run(remote=True)`, `spechatch verify`, and user-confirmed `make check`.
