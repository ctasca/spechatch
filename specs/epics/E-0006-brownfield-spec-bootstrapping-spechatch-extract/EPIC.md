---
id: E-0006
kind: epic
title: Brownfield Spec Bootstrapping (spechatch hatch)
status: done
version: 0.83.0
created: 2026-12-14 15:40
updated: 2026-12-14 16:20
tests:
  required: true
  paths:
    - tests/test_hatch_discovery.py
    - tests/test_hatch_scaffolding.py
    - tests/test_setup_wizard.py
    - tests/test_setup_summarize.py
---

# E-0006 — Brownfield Spec Bootstrapping (`spechatch hatch`)

## 1. Goal

Eliminate the biggest adoption barrier for Spec-Driven Development on existing ("brownfield") codebases: starting with 0 specs on an established repository.

Introduce a **100% deterministic, zero-LLM** `spechatch hatch` command (and pluggable extraction engine) that inspects existing source modules, HTTP routes, CLI commands, data models/schemas, and automated test files across **Python, TypeScript/JavaScript, Go, Rust, and PHP**, then scaffolds starter `draft` specifications pre-filled with discovered surfaces, linked `tests.paths`, skeleton `GIVEN / WHEN / THEN` acceptance criteria, and targeted `[NEEDS CLARIFICATION]` markers so `spechatch clarify` can immediately guide human + AI teams into living specs.

## 2. Scope & Non-Goals

### In Scope
1. **Child Spec 1 — Deterministic Surface Extraction Engine (`spechatch hatch --dry-run` / `--json`)**:
   - Typed Pydantic models (`ExtractedEndpoint`, `ExtractedCommand`, `ExtractedModel`, `ModuleCandidate`, `ExtractionReport`).
   - Pluggable language extractor registry (`PythonASTExtractor` using stdlib `ast`, plus deterministic regex extractors for `TypeScriptJSExtractor`, `GoExtractor`, `RustExtractor`, and `PhpExtractor` covering Laravel/Symfony/PHPUnit/Pest).
   - Automatic test-file correlation (`tests/test_<stem>.py`, `*.test.*`, `*_test.go`, `*Test.php`, and Python import matching) and deterministic candidate ranking.
   - Read-only `--dry-run` (human summary) and `--json` (machine-readable inventory) output.
2. **Child Spec 2 — Draft Spec Scaffolding (`spechatch hatch <path>` / `--all` / `-i`)**:
   - Allocate real `draft` specs using SpecHatch's existing counter/template machinery (local or `--remote` Incubator allocation, honoring all 5 locales).
   - Pre-link discovered test files into `tests.paths` frontmatter.
   - Populate `specification.md` (discovered routes/CLI/models, skeleton `GIVEN / WHEN / THEN` ACs derived from surface + existing test names, targeted `[NEEDS CLARIFICATION]` markers for undocumented error handling/auth/edge cases), `plan.md` (existing module inventory), and `tasks.md`.
   - Support `--limit`, `-i`/`--interactive` picker (reusing `WizardPrompter`), `--dry-run`, and idempotent skip/warning when a candidate module is already covered by an existing spec.
3. **Child Spec 3 — Setup Wizard, Summarize, MCP & Docs Integration**:
   - Optional brownfield prompt in `spechatch setup wizard` when an existing repo has source code and `0` specs.
   - Brownfield hint in `spechatch setup summarize` when `specs_total == 0` and source files exist.
   - Update `docs/getting-started.md`, `docs/cli-reference.md`, and bundled `spechatch-driven-development` skill with the Brownfield onboarding workflow.

### Out of Scope
- Calling external LLMs or cloud AI APIs inside `spechatch hatch` (extraction must remain 100% local, offline, deterministic, and zero-cost).
- Full compiler-grade semantic parsing for non-Python languages (Tree-sitter or external language runtimes are not required; stdlib regex + file heuristics keep installs zero-dependency).
- Modifying existing production source code or auto-generating new test files.

## 3. Shared Architecture & Contracts

- **Core module:** `src/spechatch/hatch.py` (data models, pluggable `LanguageExtractor` protocol, registry for Python/TS-JS/Go/Rust/PHP, test-file linker, and draft spec renderer).
- **Supported language extractors (v1):**
  - **Python (stdlib `ast`):** FastAPI/Flask/Django routes, `argparse`/Click/Typer CLI commands & flags, Pydantic `BaseModel`/dataclass schemas, public functions/classes, `pytest`/`unittest` files (`tests/test_*.py`).
  - **TypeScript / JavaScript:** Express/Fastify/Next.js routes, exported handlers/functions, `*.test.{ts,tsx,js,jsx}` / `*.spec.*`.
  - **Go:** `http.HandleFunc` / Gin / Echo / Chi routes, exported funcs/structs, `*_test.go`.
  - **Rust:** Axum / Actix / Rocket route attributes/handlers, `pub fn` / `pub struct`, `tests/*.rs` and inline `#[test]`.
  - **PHP:** Laravel `Route::get|post|put|patch|delete|apiResource(...)`, Symfony `#[Route(...)]`, Artisan `$signature` / Symfony `#[AsCommand]`, `*Controller` classes, PHPUnit/Pest `*Test.php` (`tests/Feature/`, `tests/Unit/`).
- **CLI entrypoint:** `spechatch hatch [PATH ...] [--all] [--dry-run] [--json] [--limit N] [-i|--interactive] [--remote] [--lang LOCALE]`.
- **Non-destructive guarantee:** Never overwrites existing specs; respects `.gitignore` / standard skip directories (`.git`, `.venv`, `node_modules`, `vendor`, `target`, `dist`, `build`).

## 4. Integration Acceptance Criteria

- [x] **IAC-1:** **GIVEN** an existing Python, TS/JS, Go, Rust, or PHP repository with zero specs, **WHEN** a user runs `spechatch hatch --dry-run` or `spechatch hatch --json`, **THEN** SpecHatch deterministically discovers candidate modules, routes/commands/models, and matching test files without writing any files or making network calls.
- [x] **IAC-2:** **GIVEN** a target path or `--all` selection, **WHEN** a user runs `spechatch hatch <path>`, **THEN** SpecHatch scaffolds valid `draft` specs with pre-linked `tests.paths`, discovered surface summaries, starter `GIVEN / WHEN / THEN` ACs, and `[NEEDS CLARIFICATION]` markers that pass `spechatch inspect` and are immediately actionable via `spechatch clarify`.
- [x] **IAC-3:** **GIVEN** a PHP (Laravel/Symfony) repository with routes, controllers, and `*Test.php` files, **WHEN** `spechatch hatch --json` executes, **THEN** routes, Artisan/Console commands, and matching `*Test.php` test paths are discovered accurately.
- [x] **IAC-4:** **GIVEN** a brownfield repository with existing source files and `0` specs, **WHEN** a user runs `spechatch setup wizard` or `spechatch setup summarize`, **THEN** SpecHatch surfaces the brownfield `spechatch hatch` onboarding path cleanly.
- [x] **IAC-5:** **GIVEN** all child specs of `E-0006` are complete, **WHEN** `make check` and `spechatch verify` execute, **THEN** all linters, type checks, tests, and strict spec verifications pass with zero errors.
