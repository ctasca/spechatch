# 000114 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/config.py`**:
  - Extend `VerifyConfig` with `lint_tests: bool = False`.
- **`src/spechatch/test_lint.py` (new module)**:
  - Implement `TestLintFinding(BaseModel)` and per-ecosystem analyzers:
    - Python (`*.py`): stdlib `ast` analyzer.
    - JS/TS (`*.js`, `*.jsx`, `*.ts`, `*.tsx`, `*.mjs`, `*.cjs`): comment-aware brace-balanced block scanner for `test`/`it`/`describe.skip`/`xit`/`xtest`.
    - Go (`*_test.go`): brace-balanced scanner for `func Test*(t *testing.T)`.
    - Rust (`*.rs`): brace-balanced scanner for `#[test]` / `#[tokio::test]` functions.
    - PHP (`*.php`): brace-balanced scanner for PHPUnit `function test*()` and Pest `test()`/`it()`.
  - Implement `lint_linked_tests(config: ProjectConfig, specs: list[SpecRecord], cwd: Path, *, spec_id: str | None = None) -> list[TestLintFinding]` resolving files & directories in `tests.paths`, deduplicating paths, skipping unsupported extensions cleanly, and honoring inline opt-out comments (`spechatch: allow-no-assert`, `spechatch: allow-fake-green`).
- **`src/spechatch/verify.py`**:
  - Add `lint_tests: bool | None = None` parameter to `verify_repository()`; resolve effective setting via `config.verify.lint_tests if lint_tests is None else lint_tests`.
  - When enabled, convert `TestLintFinding` entries into `VerifyFinding` entries (severity `error` in `strict` mode, `warning` otherwise) and append to `findings`.
- **`src/spechatch/attest.py` (new module)**:
  - Pydantic models: `GitAttestation`, `FileDigest`, `RoadmapAttestation`, `DecisionAttestation`, `SpecAttestation`, `VerificationAttestation`, `JUnitAttestation`, `SarifAttestation`, `TruthBundle`, `AttestVerifyResult`.
  - `compute_bundle_sha256(bundle: TruthBundle) -> str`: canonical sorted-key JSON digest excluding `bundle_sha256` and `generated_at`.
  - `build_truth_bundle(config, cwd, *, junit_paths=(), sarif_paths=(), lint_tests=None, version_override=None) -> TruthBundle`: collects Git metadata, constitution SHA-256, roadmap drift & SHA-256, decisions, specs (with `content_sha256` and `[x]`/`[ ]` AC counts), live `verify_repository()` summary, optional JUnit XML summary (via stdlib `xml.etree.ElementTree`), and optional SARIF 2.1.0 JSON summary.
  - `verify_truth_bundle(bundle_path: Path, config: ProjectConfig, cwd: Path) -> AttestVerifyResult`: checks `bundle_sha256` integrity and compares live `constitution.sha256` + spec `content_sha256` hashes against the bundle.
- **`src/spechatch/cli.py` & `src/spechatch/manpage.py`**:
  - Add `--lint-tests` flag to `spechatch verify`.
  - Add `spechatch attest` subcommand (`-o/--output`, `--junit`, `--sarif`, `--lint-tests`, `--version`, `--verify`, `--json`).
  - Add `attest` manpage entry and update `verify` manpage entry in `src/spechatch/manpage.py`.
- **Docs & README**:
  - Update `README.md`, `docs/cli-reference.md`, and `docs/project-config-reference.md`.

## 2. Data Contracts & Dependencies

- **Zero new dependencies:** Uses only Python stdlib (`ast`, `hashlib`, `json`, `re`, `subprocess`, `xml.etree.ElementTree`) + existing `pydantic`.
- **Project Config (`spechatch.project.yml`):**
  ```yaml
  verify:
    live_spec_drift: false
    strict_scope: false
    lint_tests: false
  ```
- **Truth Bundle JSON Contract (`schema_version: 1`):**
  - Top-level keys: `schema_version`, `project`, `mode`, `locale`, `version`, `generated_at`, `git`, `constitution`, `roadmap`, `decisions`, `specs`, `verification`, `junit`, `sarif`, `bundle_sha256`.
  - `bundle_sha256` is deterministic across runs on identical repo state because `generated_at` and `bundle_sha256` are excluded before hashing.
- **MCP Surface:** Unchanged (`11` `full` / `5` `core` tools, strictly within `18,500` / `8,500` char budgets).

## 3. Test Strategy

- `tests/test_tdle_test_lint.py`: Unit & CLI tests covering all 4 `fake_green_*` rules across Python, JS/TS, Go, Rust, and PHP, Python `SyntaxError` handling, valid idiomatic test patterns with zero false positives, inline opt-out comments, directory expansion, unsupported-extension skipping, `verify.lint_tests` opt-in default (`false`), and `spechatch verify --lint-tests`.
- `tests/test_tdle_attest.py`: Unit & CLI tests covering `build_truth_bundle()`, deterministic `bundle_sha256`, `--output`, `--junit` XML parsing, `--sarif` JSON parsing, `--lint-tests`, `--verify` passing on unchanged repo, `--verify` failing on tampered bundle JSON, and `--verify` failing on drifted spec/constitution.
- `tests/test_cli_help_and_man.py` & `tests/test_readme_docs.py`: Verify `spechatch attest --help`, `spechatch man attest`, and updated README/docs links.
