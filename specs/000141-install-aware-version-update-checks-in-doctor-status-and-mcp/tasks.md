# 000141 — Atomic Tasks

- [x] **T1 — Add `SPECHATCH_NO_UPDATE_CHECK` & `version_check.py`:** Add typed `no_update_check` field in `src/spechatch/settings.py` (sync `.env.example` & `docs/project-config-reference.md`) and implement `src/spechatch/version_check.py` with PEP 610 editable detection, 24h cache, PyPI check, and Incubator skew detection.
- [x] **T2 — Wire into `doctor`, `status`, and `spechatch_context`:** Add `version` check to `src/spechatch/doctor.py`, interactive `stderr` nudge to `_cmd_status()` in `src/spechatch/cli.py`, and cache-only `update_available` field to `spechatch_context` in `src/spechatch/mcp_server.py`.
- [x] **T3 — Tests & verification:** Add `tests/test_version_check.py` covering AC-1..AC-5; run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
