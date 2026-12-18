# 000106 — Technical Plan

## 1. Architecture & Modules

### New Module: `src/spechatch/search.py`
Pure-Python, zero-dependency deterministic local search engine over `specs/` and `specs/decisions/`:
- **Corpus Loader:**
  - Uses `discover_specs(config, cwd)` to enumerate all local spec records and reads their markdown artifacts (`specification.md`, `plan.md`, `tasks.md`, `EPIC.md`, or single-file markdown).
  - Uses `collect_decisions(config, cwd)` to enumerate all `DEC-*` architectural decisions, indexing `id`, `title`, `status`, `scope`, `tags`, `decision`, `rationale`, `rejected_alternatives`, and markdown body.
- **Section & Passage Parser:**
  - Splits each markdown document into heading-delimited sections (`## ...` / `### ...`) preserving starting 1-based line numbers so matches report both the relative file path, section title, and line number.
- **Tokenizer & Scorer:**
  - Lightweight multilingual-safe tokenizer (reusing the stopword/tokenization principles from `src/spechatch/ask.py`, preserving hyphenated/underscored IDs like `DEC-0001`, `NTH-0004`, `000094`, `spechatch_context`).
  - Field-weighted BM25 (`k1=1.5`, `b=0.75`) over `(id, title, headings, body)` with deterministic exact-ID and exact-phrase bonuses.
  - Aggregates multi-file spec hits to a single highest-scoring `SearchHit` per spec ID (including best-matching artifact path, section, line number, and compact `<= 220` char snippet).
  - Deterministic tie-breaking: `(-score, kind_rank, id)`.

### Updated Modules
- **`src/spechatch/cli.py`:**
  - Add `spechatch search <query>` command (placed in the inspection/discovery command group) with `--kind`, `--status`, `--epic`, `--section`, `--limit`, and `--json`.
  - Register `search` in grouped CLI help.
- **`src/spechatch/mcp_server.py`:**
  - Add `SpechatchMCPToolset.search_specs(query, kind=None, status=None, limit=10)` calling `search_repository(...)`.
  - Add optional `query: Annotated[str | None, Field(description="Search local specs and DEC-* decisions by keyword.")] = None` to `spechatch_context`.
  - Update `kind`/`status` descriptions minimally to note `(list_only/query)` while keeping `full` (`<= 18,500` chars) and `core` (`<= 8,500` chars) well inside `000094` schema token budget limits.
  - Zero new MCP tools registered (`11` in `full`, `5` in `core`), preserving HOL Guard `mcp.spechatch.json` compatibility.
- **`src/spechatch/completion.py` & `src/spechatch/manpage.py`:**
  - Add `search` command and options (`--kind`, `--status`, `--epic`, `--section`, `--limit`, `--json`) to shell autocompletion and man page / markdown CLI reference generation.

## 2. Data Contracts & Dependencies

No new third-party dependencies. Uses `pydantic.BaseModel` for typed contracts:

```python
class SearchHit(BaseModel):
    id: str
    kind: str  # spec, epic, bugfix, hotfix, brainstorm, nice-to-have, code-review, decision
    title: str
    status: str
    score: float
    path: str  # POSIX repo-relative path to best-matching file
    epic_id: str | None = None
    section: str | None = None
    line: int | None = None
    snippet: str


class SearchFilters(BaseModel):
    kinds: list[str] = Field(default_factory=list)
    statuses: list[str] = Field(default_factory=list)
    epic: str | None = None
    section: str | None = None
    limit: int = 10


class SearchResponse(BaseModel):
    query: str
    total_matches: int
    returned: int
    filters: SearchFilters
    results: list[SearchHit]
```

### CLI Contract
`spechatch search <query> [--kind KIND]... [--status STATUS]... [--epic EPIC_ID] [--section SECTION] [--limit N] [--json]`
- Default `--limit`: `10` (valid range `1..50`).
- Valid `--kind` values: configured spec kinds from `spechatch.project.yml` plus `"decision"`.
- Exit codes: `0` on success (including zero matches), `1` on invalid query/filter/limit or missing project config.

### MCP Contract (`spechatch_context`)
- Existing parameters unchanged; adds `query: str | None = None`.
- When `query is not None`: validates non-empty query, runs local `search_specs(query=query, kind=kind, status=status, limit=10)`, returns `SearchResponse.model_dump(mode="json")`.

## 3. Test Strategy

- **`tests/test_search.py`:**
  - Unit tests for `search_repository`: exact ID boost, title vs. body weighting, phrase boost, multi-file spec deduplication, deterministic tie-breaking, snippet truncation, and empty/missing corpus handling (AC-1, AC-6).
  - Decision search tests: matching `DEC-*` title, `rationale`, `rejected_alternatives`, and `scope` globs with `--kind decision` and unfiltered search (AC-2).
  - Filter & CLI tests: `--kind`, `--status`, `--epic`, `--section`, `--limit`, `--json` schema validation, invalid `--limit` / `--kind` / empty query exit codes (AC-3, AC-5, AC-6).
  - MCP integration tests: `spechatch_context(query=...)` with `kind`/`status` filters, whitespace query error handling, and confirmation of zero network calls (AC-4, AC-5).
- **`tests/test_mcp_server.py`:**
  - Verify existing `test_mcp_schema_token_budget_stays_compact` (`11` full / `5` core tools, `<= 18,500` / `<= 8,500` chars) and TDQS parameter description checks continue to pass with zero threshold increases (AC-4).
