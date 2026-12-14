# 000089 — Atomic Tasks

- [x] **T1 — Core extraction models & pluggable language extractors (`src/spechatch/hatch.py`):** Implement Pydantic contracts, `PythonASTExtractor`, `TypeScriptJSExtractor`, `GoExtractor`, `RustExtractor`, `PhpExtractor`, test-file linker, and `discover_brownfield_surfaces()`.
- [x] **T2 — CLI command & text/JSON rendering (`src/spechatch/cli.py`, `src/spechatch/manpage.py`):** Wire `spechatch hatch [PATH ...] [--dry-run] [--json] [--limit N] [--lang-filter LANG]` and manpage documentation.
- [x] **T3 — Polyglot & edge-case tests (`tests/test_hatch_discovery.py`):** Cover Python AST, TS/JS, Go, Rust, PHP (Laravel/Symfony/PHPUnit), path scoping, limits, empty repos, syntax errors, and CLI `--dry-run` / `--json`.
- [x] **T4 — Finalize, verify & sync Incubator:** Mark `000089` `done`, bump `0.80.3` → `0.81.0`, run MCP `spechatch_roadmap_sync` & `spechatch_test_run`, run `make check` and `spechatch verify`, and merge into local `develop` with `(spec 000089, v0.81.0)` / `(v0.81.0)`.
