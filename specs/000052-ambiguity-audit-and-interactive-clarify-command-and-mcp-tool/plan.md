# 000052 — Plan

1. **Core Module (`src/spechatch/clarify.py`)**:
   - Models: `ClarificationMarker`, `ClarifyFinding`, `ClarifyReport`, `ClarifyError`.
   - `audit_spec_clarity()` scanning primary spec + sibling `plan.md` for `[NEEDS CLARIFICATION...]`, `TBD`/`TODO`, `AC-*` presence, `GIVEN`/`WHEN`/`THEN`, vague AC words, and `Out of Scope` / `Non-Goals`.
   - `apply_clarifications()` replacing numbered markers, appending `## Clarifications` Q&A log, and gating `status: clarified` transition.
2. **CLI, Completion, Manpage & MCP**:
   - Wire `spechatch clarify <spec_id>` in `cli.py` + `LOCAL_COMMANDS` + `_SPEC_ID_COMMANDS` in `completion.py`.
   - Add `COMMAND_DOCS["clarify"]` in `manpage.py`.
   - Register 16th MCP tool `spechatch_clarify` in `mcp_server.py`.
3. **Docs & Tests**:
   - Update `README.md` (16 MCP tools, `clarify` CLI section), `docs/ai-agents-and-mcp.md`, and run `spechatch man --markdown -o docs/cli-reference.md`.
   - Add `tests/test_clarify.py` and update `tests/test_mcp_server.py`.
