# 000133 — Atomic Tasks

- [x] **T1 — Add `match_error_signature` in `lessons.py` and `details` + `match_failed_cases_to_lessons` in `junit.py`:** Preserve `<failure>`/`<error>` traceback body text and deterministically match active `LL-*` error signatures.
- [x] **T2 — Surface matched lessons in CLI (`test ingest` / `test run`) and MCP (`spechatch_test_run`):** Print matched lessons under failing tests (and unattributed failures) in `cli.py` and include `matched_lessons` in `mcp_server.py`.
- [x] **T3 — Add comprehensive unit & integration tests (`tests/test_lessons_junit_matching.py`):** Cover XML `details` parsing, substring/regex matching, retired/promoted exclusion, CLI output, and MCP output.
- [x] **T4 — Run quality gates & verify `000133`:** Run `make format`, `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)`.
