# 000124 — Atomic Tasks

- [x] **T1 — Implement core `transition_spec_status` helper and `spechatch transition` CLI:** Add validated frontmatter status transition + `ROADMAP.md` regeneration in `src/spechatch/specs.py` (sharing frontmatter updater with `clarify.py`) and wire `spechatch transition <id> <status>` in `src/spechatch/cli.py`.
- [x] **T2 — Add `action="transition"` to `spechatch_spec_lifecycle` MCP tool:** Wire `SpechatchToolset.transition()` and `status` parameter in `src/spechatch/mcp_server.py` while keeping 11/5 tool counts and `<= 18,500` / `<= 8,500` schema budgets intact.
- [x] **T3 — Update bundled SDD skill & lifecycle rule and sync repo agents:** Update `_render_skill_sdd` and `_render_rule_incubator_lifecycle` in `src/spechatch/agents.py` and sync `.agents/` and `.cursor/rules/`.
- [x] **T4 — Add `--local` board fingerprint endpoint and live polling:** Implement `compute_local_board_fingerprint` + `/board/fingerprint` in `src/spechatch/board_local.py` and `startLocalPoll()` in `src/spechatch/incubator/static/board.js`.
- [x] **T5 — Add automated tests and verify quality gates:** Add tests in `tests/test_spec_transition.py`, `tests/test_mcp_server.py`, `tests/test_agents_sync.py`, and `tests/test_board_ui_and_cli.py`; run `make lint`, `make typecheck`, and `spechatch_test_run`.
