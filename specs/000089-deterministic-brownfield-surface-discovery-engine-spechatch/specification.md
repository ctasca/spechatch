---
id: 000089
kind: spec
title: Deterministic Brownfield Surface Discovery Engine (spechatch hatch)
status: done
epic_id: E-0006
version: 0.81.0
created: 2026-12-14 15:48
updated: 2026-12-14 15:49
tests:
  required: true
  paths:
    - tests/test_hatch_discovery.py
---

# 000089 — Deterministic Brownfield Surface Discovery Engine (`spechatch hatch`)

## 1. Intent & Problem

Existing ("brownfield") repositories have working code, HTTP routes, CLI commands, data models, and tests — but zero SpecHatch specs. Before scaffolding starter `draft` specs, developers and AI agents need a fast, **100% deterministic, zero-LLM, read-only** discovery engine (`spechatch hatch --dry-run` / `--json`) that analyzes an existing codebase across **Python, TypeScript/JavaScript, Go, Rust, and PHP** and reports ranked candidate spec modules along with their discovered public surfaces and correlated test files.

## 2. Scope & Non-Goals

### In Scope
1. **Typed Extraction Data Contracts (`src/spechatch/hatch.py`)**:
   - Pydantic v2 models:
     - `ExtractedEndpoint(method: str, path: str, handler: str | None, line: int | None)`
     - `ExtractedCommand(name: str, summary: str | None, line: int | None)`
     - `ExtractedModel(name: str, kind: str, line: int | None)`
     - `ModuleCandidate(slug: str, title: str, language: str, source_files: list[str], endpoints: list[ExtractedEndpoint], commands: list[ExtractedCommand], models: list[ExtractedModel], public_symbols: list[str], linked_tests: list[str], score: int)`
     - `HatchDiscoveryReport(project: str, root: str, scanned_files: int, languages: list[str], candidates: list[ModuleCandidate])`
2. **Pluggable Language Extractor Registry (`src/spechatch/hatch.py`)**:
   - `PythonASTExtractor` (stdlib `ast`):
     - FastAPI/Flask/APIRouter decorators (`@router.get/post/put/patch/delete/route`, `@app.get/...`).
     - CLI commands (`@click.command`, `@app.command`, `add_parser("...")` in `argparse`).
     - Pydantic `BaseModel` subclasses & `@dataclass` definitions.
     - Public top-level functions and classes (excluding leading `_`).
   - `TypeScriptJSExtractor` (regex):
     - Express/Fastify/Hono/Router routes (`router.get('/...', ...)`, `app.post('/...', ...)`), Next.js App Router `route.{ts,js}` exports (`export async function GET/POST/...`), exported functions/classes/interfaces.
   - `GoExtractor` (regex):
     - `http.HandleFunc`, Gin/Echo/Chi routes (`.GET("/...", ...)`, `.POST(...)`), exported `func`/`type ... struct`.
   - `RustExtractor` (regex):
     - Actix/Rocket route macros (`#[get("/...")]`, `#[post("/...")]`), Axum `.route("/...", get(...))`, `pub fn` / `pub struct`.
   - `PhpExtractor` (regex):
     - Laravel routes (`Route::get|post|put|patch|delete|apiResource(...)`), Symfony route attributes (`#[Route('/...', methods: [...])]`), Artisan (`protected $signature = '...'`) & Symfony Console (`#[AsCommand(name: '...')]`) commands, `*Controller` / PHP classes.
3. **Test-File Correlation & Candidate Ranking**:
   - Correlate source files to matching test files (`tests/test_<stem>.py`, `test_<stem>.py`, `<stem>.test.{ts,tsx,js,jsx}`, `<stem>.spec.*`, `<stem>_test.go`, `tests/<stem>.rs`, `tests/**/*<Stem>Test.php`) plus Python `from ... import` matching.
   - Skip standard build/vendor directories (`.git`, `.venv`, `venv`, `node_modules`, `vendor`, `target`, `dist`, `build`, `__pycache__`, `.spechatch`, `specs`) and files > 1 MB or binary files.
   - Rank candidates deterministically by signal richness (`endpoints`, `commands`, `models`, `linked_tests`, `public_symbols`) then path for stable reproducible output.
4. **CLI Surface (`spechatch hatch`)**:
   - Register `spechatch hatch [PATH ...] [--dry-run] [--json] [--limit N] [--lang-filter LANG]` in `src/spechatch/cli.py`.
   - In Child Spec 1 (`000089`), `spechatch hatch` runs in read-only discovery mode (`--dry-run` / default preview or `--json`) and prints a clear summary table (or JSON) of discovered candidates, endpoints, commands, models, and linked tests without mutating disk. *(Draft spec writing is added in Child Spec 2.)*
   - Register `hatch` in `src/spechatch/manpage.py` and `src/spechatch/completion.py` (if applicable).

### Out of Scope
- Writing `draft` spec files to disk (`specification.md`, `plan.md`, `tasks.md`) — handled in Child Spec 2 of `E-0006`.
- Interactive `-i` picker, `spechatch setup wizard` integration, and MCP tool exposure — handled in Child Specs 2–3.
- External LLM calls or third-party parser dependencies (Tree-sitter, etc.).

## 3. Acceptance Criteria (GIVEN / WHEN / THEN)

- [x] **AC-1:** **GIVEN** a Python repository containing FastAPI/Flask routes, `argparse`/Click commands, Pydantic models, and `tests/test_<module>.py`, **WHEN** `discover_brownfield_surfaces(cwd)` or `spechatch hatch --json` executes, **THEN** it extracts all routes, commands, models, and correlates the matching test files using stdlib `ast` without modifying any files.
- [x] **AC-2:** **GIVEN** a polyglot repository with TypeScript/JS (Express/Next.js), Go (Gin/net-http), Rust (Actix/Axum), and PHP (Laravel/Symfony routes, Artisan commands, `*Test.php`), **WHEN** `spechatch hatch --json` executes, **THEN** each language's endpoints, commands/handlers, models/classes, and sibling test files are discovered accurately.
- [x] **AC-3:** **GIVEN** explicit target path(s) (`spechatch hatch src/payments`) or `--limit N`, **WHEN** `spechatch hatch --dry-run` or `--json` runs, **THEN** discovery scopes strictly to the requested path(s) and caps returned candidates to `N` in deterministic rank order.
- [x] **AC-4:** **GIVEN** an empty repository or a directory containing only skipped/vendor/binary files (`.venv`, `node_modules`, `vendor`, `target`), **WHEN** `spechatch hatch --dry-run` runs, **THEN** it exits `0` cleanly with `candidates == []` and a clear empty-state message.
- [x] **AC-5:** **GIVEN** a syntactically invalid Python file or unreadable/non-UTF-8 file, **WHEN** `discover_brownfield_surfaces()` runs, **THEN** it skips the broken file gracefully without crashing and continues analyzing valid files.
- [x] **AC-6:** **GIVEN** the updated codebase and test suite, **WHEN** `make check` and `spechatch verify` execute, **THEN** all linters, type checks, tests, and strict spec verifications pass with zero errors.

## 4. Edge Cases, Empty States & Error Handling

- **Invalid target path:** Passing a nonexistent path to `spechatch hatch <missing>` prints a clear error to `stderr` and exits `1`.
- **Syntax errors / binary files:** `ast.parse` `SyntaxError` and `UnicodeDecodeError` / `OSError` are caught and skipped safely.
- **Large vendor trees:** `.git`, `.venv`, `node_modules`, `vendor`, `target`, `dist`, `build`, `specs` are pruned during `os.walk` so scanning stays fast.
- **Zero-signal utility files:** Empty `__init__.py` or files with zero endpoints, commands, models, or public symbols are excluded from candidates so output stays high-signal.

## 5. Clarifications / Open Questions

- None. Child Spec 1 strictly owns deterministic read-only surface discovery and CLI preview (`--dry-run` / `--json`), keeping a clean boundary before Child Spec 2 adds draft spec scaffolding.
