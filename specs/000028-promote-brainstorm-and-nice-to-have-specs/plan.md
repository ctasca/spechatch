# Plan — 000028: Promote Brainstorm and Nice-to-Have Specs

## Implementation Steps

1. **`src/spechatch/specs.py`**:
   - Add `PROMOTABLE_KINDS = ("brainstorm", "nice-to-have")` and `PROMOTE_TARGET_KINDS = ("spec", "epic")`.
   - Implement `promote_spec(config, cwd, source_id, *, to_kind="spec", title=None, epic_id=None, depends_on=None, version=None, authors=None, explicit_id=None, force=False, locale=None) -> tuple[SpecRecord, SpecRecord]`.
   - Reuse `create_spec()` for target creation, inject `promoted_from` + `## Origin` section into the new spec's primary file, and update the source file's frontmatter (`promoted_to`, `status: done`, `updated`) + append a back-link callout.
2. **`src/spechatch/cli.py`**:
   - Add `"promote"` to `LOCAL_COMMANDS`, register the `promote` subparser in `build_parser()`, and implement `_cmd_promote()` supporting local & `--remote` ID allocation + `sync_roadmap` + remote upsert.
3. **`src/spechatch/mcp_server.py`**:
   - Add `promote()` method to `SpechatchMCPToolset` and register `spechatch_promote` tool.
4. **`src/spechatch/manpage.py` & `src/spechatch/completion.py` & `README.md`**:
   - Add `COMMAND_DOCS["promote"]`, add `"promote"` to `_SPEC_ID_COMMANDS`, and document `spechatch promote` + `spechatch_promote` in `README.md`.
5. **`tests/test_promote.py`**:
   - Cover `promote_spec()`, CLI `run_cli`, MCP `promote`, guards (`already promoted`, `--force`, non-promotable kinds), and `verify_repository()`.
