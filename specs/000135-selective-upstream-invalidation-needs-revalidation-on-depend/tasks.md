# 000135 — Atomic Tasks

- [x] **T1 — Config, `upstream_hashes` frontmatter, invalidation engine & `revalidate_spec`:** Update `VerifyConfig` in `config.py` and implement `upstream_hashes`, `compute_upstream_invalidation`, `revalidate_spec`, and `transition_spec_status` hooks in `specs.py`.
- [x] **T2 — CLI `spechatch revalidate` + manpage & docs:** Wire `spechatch revalidate` in `cli.py`, add `COMMAND_DOCS` in `manpage.py`, regenerate `docs/cli-reference.md`, and update `docs/project-config-reference.md`.
- [x] **T3 — Surface staleness in `verify.py`, `mcp_server.py`, and `roadmap.py`:** Emit `upstream_needs_revalidation`, surface `stale_specs` in `spechatch_context` (0 new MCP tools), and mark stale rows in `ROADMAP.md`.
- [x] **T4 — Live Spec Board badges/Graph edges & Incubator post-commit SSE:** Add `needs_revalidation`/`stale_upstream_ids`/`stale` edge fields in `board_local.py` & `routes_board.py`, render badge & edge highlight in `board.js`/`board.css`, and emit post-commit `spec.needs_revalidation` SSE on Incubator `revise`.
- [x] **T5 — Comprehensive tests & quality gates:** Add `tests/test_upstream_invalidation.py` and run `make format`, `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)`.
