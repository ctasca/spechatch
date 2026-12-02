# 000009 — Atomic Tasks

- [x] **T1 — Frontmatter `files`/`contracts` & JUnit `executed_count > 0` Gate:** Update `src/spechatch/specs.py` and `src/spechatch/runner.py`.
- [x] **T2 — Staged Verification & Drift Guard Engine (`src/spechatch/verify.py`):** Implement `get_staged_files()`, `detect_spec_drift()`, and `verify_repository()` with `advisory | strict` mode enforcement.
- [x] **T3 — CLI `spechatch verify` Command (`src/spechatch/cli.py`):** Wire `verify [--staged] [--run-linked] [--no-roadmap] [--json]`.
- [x] **T4 — Tests & Verification:** Add `tests/test_verify_and_drift.py`, verify `make check`, `spechatch test`, and `spechatch roadmap sync`.
