---
id: '000106'
kind: spec
title: Local Spec and Decision Search (spechatch search and spechatch_context query)
status: done
version: 0.97.0
created: 2026-12-18 15:48
updated: '2026-12-18 15:59'
tests:
  required: true
  paths:
    - tests/test_search.py
---

# 000106 — Local Spec and Decision Search (spechatch search and spechatch_context query)

## 1. Intent & Problem

As a repository matures to dozens or hundreds of specifications, bugfixes, hotfixes, epics, and architectural decisions (`DEC-*`), finding relevant historical context becomes slow and token-expensive. Today, developers and AI agents must either read the entire `specs/ROADMAP.md` or run unstructured `grep` queries across `specs/`, which misses ranking by field relevance (ID, title, acceptance criteria, rejected alternatives), ignores spec metadata filters (`kind`, `status`, `epic`), and returns noisy raw lines.

This specification introduces a fast, deterministic, zero-dependency local search engine over `specs/` and `specs/decisions/`, exposed through:
1. A dedicated CLI command `spechatch search <query>` with human-readable snippets and `--json` output for scripts and agents.
2. An optional `query` parameter on the existing read-only `spechatch_context` MCP tool — keeping the MCP server's **11-tool (`full`) / 5-tool (`core`)** surface, HOL Guard `inherit` read-only policy, and `000094` schema token budget intact.

## 2. Scope & Non-Goals

### In Scope
- New pure-Python deterministic search module (`src/spechatch/search.py`) using zero external dependencies (weighted BM25 + exact ID/phrase boost).
- Indexing and searching all local spec artifacts discovered via `discover_specs` (`specification.md`, `plan.md`, `tasks.md`, `EPIC.md`, and single-file specs across `spec`, `epic`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`, `code-review`) plus local architectural decisions discovered via `collect_decisions` (`DEC-*`, including `scope`, `decision`, `rationale`, and `rejected_alternatives`).
- Structured section awareness (e.g., matching section headings such as Acceptance Criteria, Intent, Plan, Tasks, Rejected Alternatives) with compact excerpt snippets showing the highest-scoring passage and line number.
- New CLI command `spechatch search <query>` supporting:
  - Filters: `--kind` (repeatable or comma-separated, including `decision`), `--status` (repeatable or comma-separated), `--epic <epic-id>`, `--section <name>`, `--limit <n>` (default `10`, max `50`).
  - Output modes: human-readable ranked list with path, status, kind, score, matched section, and snippet; `--json` for machine-readable structured output.
- Extending `spechatch_context` in `src/spechatch/mcp_server.py` with one optional `query: str | None = None` parameter (reusing its existing `kind` and `status` filters) that executes local search and returns compact JSON results (default top `10`, no network/Incubator calls, strictly read-only).
- Updating CLI help/groups, shell autocompletion (`src/spechatch/completion.py`), and man page documentation (`src/spechatch/manpage.py`).
- Automated tests covering ranking determinism, filtering, decision search, CLI output/exit codes, MCP `spechatch_context(query=...)`, and the `000094` MCP schema token budget guard.

### Out of Scope
- Adding a new standalone MCP tool (the MCP server remains strictly 11 tools in `full` and 5 tools in `core`).
- Embedding models, vector databases, SQLite FTS caches, or external search libraries.
- Remote/Incubator full-text search endpoints.
- Searching arbitrary source code outside `specs/` and `specs/decisions/`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repository with multiple local specs (`spec`, `epic`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`) and `DEC-*` architectural decisions, **WHEN** a user runs `spechatch search "<query>"`, **THEN** the system returns deterministically ranked matches ordered by relevance (boosting exact ID, title, and phrase matches over body terms) with each hit displaying ID, kind, status, title, relative file path, matched section/line, and a concise snippet.
- [x] **AC-2:** **GIVEN** a repository containing `DEC-*` architectural decisions with `rejected_alternatives`, `rationale`, and `scope` fields, **WHEN** a user searches for a rejected alternative or governed path with `spechatch search "<term>" --kind decision` (or unfiltered), **THEN** matching `DEC-*` records are returned with `kind: "decision"` and snippets pointing to the matching section.
- [x] **AC-3:** **GIVEN** a search query combined with `--kind`, `--status`, `--epic`, `--section`, or `--limit`, **WHEN** `spechatch search` runs, **THEN** only records matching all specified filters are returned, capped at `--limit`, and `--json` emits a valid JSON payload matching the typed `SearchResponse` Pydantic schema (`query`, `total_matches`, `returned`, `filters`, `results`).
- [x] **AC-4:** **GIVEN** the native MCP server in either `full` or `core` profile, **WHEN** an agent invokes `spechatch_context(query="<term>", kind=..., status=...)`, **THEN** it executes local read-only search and returns the structured `SearchResponse` dictionary without making network calls, while keeping tool counts at `11` (`full`) / `5` (`core`) and staying within the `000094` schema character budget (`<= 18,500` full, `<= 8,500` core).
- [x] **AC-5:** **GIVEN** an empty/whitespace-only query, an invalid `--limit` (`<= 0`), or an unrecognized `--kind`, **WHEN** `spechatch search` or `spechatch_context(query=...)` is invoked, **THEN** the CLI exits non-zero with a clear actionable error message on stderr (and MCP returns a structured error payload) without crashing.
- [x] **AC-6:** **GIVEN** a valid query with zero matching specs or decisions (or an empty `specs/` directory), **WHEN** `spechatch search "<query>"` runs, **THEN** the CLI exits with code `0` and displays a clear empty-state message (or `total_matches: 0, results: []` under `--json`).

## 4. Edge Cases, Empty States & Error Handling

- **Empty or whitespace-only query:** Rejected with exit code `1` and an explicit error message (`Query must not be empty.`); in `spechatch_context`, whitespace-only `query` returns a structured validation error rather than silently falling back to full context.
- **No matches found:** Exit code `0` with a concise `"No matching specs or decisions found for '<query>'."` message (or empty `results: []` in `--json` mode).
- **Zero specs or missing `specs/decisions/`:** Search degrades gracefully over whichever corpus exists; missing `decisions_dir` produces zero decision hits without failing.
- **Multi-file specs (`specification.md`, `plan.md`, `tasks.md`):** All markdown artifacts in a spec folder are indexed and attributed to that spec's ID, deduplicating to one top-ranked hit per spec (reporting the best-matching file and section) so one spec does not crowd out all result slots.
- **Case-insensitivity & punctuation:** Queries such as `DEC-0001`, `000094`, `spechatch_context`, or `pydantic-settings` tokenize cleanly across hyphens/underscores and match case-insensitively.
- **Snippet safety & truncation:** Snippets collapse excessive whitespace, strip raw markdown noise where helpful, and cap length (e.g., `<= 220` chars) so MCP/JSON responses remain token-efficient.
- **Deterministic tie-breaking:** Equal BM25 scores break ties deterministically by `(score desc, kind priority, id asc)` so outputs are 100% reproducible across platforms and runs.
- **Precedence in `spechatch_context`:** When `query` is provided (even if `list_only=True`), search mode takes precedence over `list_only` and full session context.

## 5. Clarifications / Open Questions

- None. All design choices (zero new MCP tools, reuse of `spechatch_context(query=...)`, deterministic pure-Python BM25 scoring, deduplication to one hit per spec/decision) are resolved.
