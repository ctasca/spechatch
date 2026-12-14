# 000089 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/hatch.py`** (new module):
   - Pydantic v2 models: `ExtractedEndpoint`, `ExtractedCommand`, `ExtractedModel`, `ModuleCandidate`, `HatchDiscoveryReport`.
   - `LanguageExtractor` protocol (`language: str`, `extensions: tuple[str, ...]`, `extract(path: Path, text: str) -> _FileSurface`).
   - Built-in extractors:
     - `PythonASTExtractor` (`.py`) — stdlib `ast` visitor for routes, CLI commands, Pydantic/dataclass models, public defs/classes, and imported module names.
     - `TypeScriptJSExtractor` (`.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`) — regex for Express/Fastify/Hono/Next.js routes, exported functions/classes/interfaces.
     - `GoExtractor` (`.go`, excluding `*_test.go`) — regex for `http.HandleFunc`/Gin/Echo/Chi routes, exported `func`/`struct`.
     - `RustExtractor` (`.rs`) — regex for Actix/Rocket/Axum routes, `pub fn`/`pub struct`.
     - `PhpExtractor` (`.php`, excluding `*Test.php`) — regex for Laravel `Route::*`, Symfony `#[Route(...)]`, Artisan `$signature` / Symfony `#[AsCommand]`, PHP `class` definitions.
   - Test-file discovery & correlation (`_index_test_files`, `_match_tests_for_file`) supporting Python, TS/JS, Go, Rust, and PHP conventions plus Python import references.
   - `discover_brownfield_surfaces(cwd: Path, *, paths: list[str] | None = None, limit: int | None = None, lang_filter: str | None = None) -> HatchDiscoveryReport`.
   - `render_hatch_discovery_text(report: HatchDiscoveryReport) -> str` for clean terminal table/summary output.

2. **`src/spechatch/cli.py`**:
   - Register `hatch` subcommand (`paths` nargs `*`, `--dry-run`, `--json`, `--limit`, `--lang-filter`) and `_cmd_hatch()` handler.
   - Validate target paths (exit `1` on missing path), invoke `discover_brownfield_surfaces()`, emit JSON or human summary.

3. **`src/spechatch/manpage.py`**:
   - Add `hatch` entry so CLI help/manpage tests stay consistent.

## 2. Data Contracts & Dependencies

- Zero new external dependencies (uses Python stdlib `ast`, `re`, `os`, `pathlib`, plus existing `pydantic`).
- Strictly read-only in `000089`; Child Spec 2 will build directly on `HatchDiscoveryReport` and `ModuleCandidate` to scaffold draft specs.

## 3. Test Strategy

- **`tests/test_hatch_discovery.py`**:
  - Python AST extraction (FastAPI routes, Click/argparse CLI, Pydantic/dataclass models, `tests/test_*.py` correlation + import matching).
  - Polyglot extraction across TypeScript/JS, Go, Rust, and PHP (Laravel routes + Symfony `#[Route]` + Artisan `$signature` + `*Test.php`).
  - Path scoping, `--limit`, `--lang-filter`, deterministic ordering, vendor directory pruning, empty repo, invalid Python syntax tolerance, and missing path exit code `1`.
  - CLI `--dry-run` and `--json` integration tests via `run_cli(["hatch", ...])`.
