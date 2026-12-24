# 000136 — Atomic Tasks

- [x] **T1 — Config `VerifyConfig` limits & per-spec `limits:` frontmatter:** Add `max_attempts` and `stall_threshold` to `VerifyConfig` and optional `SpecLimits` to `SpecFrontmatter`/`SpecRecord`.
- [x] **T2 — Implement `src/spechatch/repair_loop.py`:** Build persisted `.spechatch/runs/<spec_id>.json` attempt/defect ledger, stall/exhaustion detection, and `build_review_package` / `render_review_package_markdown`.
- [x] **T3 — Wire CLI `--review-package`, MCP `repair_loop` surfacing, and docs:** Add `--review-package` to `spechatch understand`, surface `repair_loop` in `mcp_server.py` (0 new tools), regenerate `docs/cli-reference.md`, and update `docs/project-config-reference.md`.
- [x] **T4 — Local Board `needs_human` badge & `spec.stalled` SSE hook:** Expose `needs_human`/`repair_verdict` in `board_local.py` and render badge + SSE listener in `board.js`/`board.css`.
- [x] **T5 — Comprehensive tests & quality gates:** Add `tests/test_repair_loop_and_review_package.py` and run `make format`, `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)`.
