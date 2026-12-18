# 000106 — Atomic Tasks

- [x] **T1 — Local Search Engine (`src/spechatch/search.py`):** Implement typed Pydantic contracts (`SearchHit`, `SearchFilters`, `SearchResponse`), markdown section splitter, deterministic BM25 + exact-ID/phrase scorer, multi-file spec deduplication, and `DEC-*` decision indexing.
- [x] **T2 — CLI Command, Completion & Man Page (`cli.py`, `completion.py`, `manpage.py`):** Add `spechatch search <query>` with `--kind`, `--status`, `--epic`, `--section`, `--limit`, and `--json`, plus grouped help, shell autocompletion, and man page docs.
- [x] **T3 — MCP Integration (`src/spechatch/mcp_server.py`):** Add `toolset.search_specs(...)` and optional `query` parameter to `spechatch_context` while keeping 11/5 tool counts and `000094` schema token budgets intact.
- [x] **T4 — Tests & Verification (`tests/test_search.py`):** Add comprehensive unit, CLI, and MCP tests covering AC-1 through AC-6, verify `test_mcp_schema_token_budget_stays_compact`, run `spechatch test run`, and sync `specs/ROADMAP.md`.
