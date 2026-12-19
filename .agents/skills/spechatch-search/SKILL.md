---
name: spechatch-search
description: "Search local specs, bugfixes, epics, and DEC-* decisions deterministically grounded in spechatch search and spechatch_context(query=...)."
---
<!-- managed-by: spechatch -->

# Local Spec & Decision Search Skill (spechatch)

Search local specifications, epics, bugfixes, hotfixes, brainstorms, nice-to-haves, and `DEC-*` architectural decisions deterministically instead of reading the entire `specs/ROADMAP.md` or grepping `specs/` blindly.

## Workflow
1. **Run Local Search First:** Execute `spechatch search "<query>" --json` with targeted filters (`--kind spec,decision,bugfix`, `--status draft,done,wont_fix,active`, `--epic E-0001`, `--section "Acceptance Criteria"`, `--limit 10`).
2. **MCP Shortcut (Read-Only):** When the `spechatch` MCP server is available and you only need keyword + `kind`/`status` filtering, call `spechatch_context(query="<query>", kind=..., status=...)` directly with zero extra tokens.
3. **Check Past Decisions & Closed Rationales:** Query `--kind decision` to surface `DEC-*` choices and rejected alternatives, and inspect `wont_fix`/`abandoned` specs (`closed_reason`) before proposing similar work.
4. **Open Only Matched Files:** Read only the top `results[].path` files (at `results[].line`) needed to answer the user or plan changes, citing exact spec/decision IDs.
