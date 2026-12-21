---
id: '000114'
kind: spec
title: TDLE Anti-Fake-Green Test Linting and Release Truth Bundle Attestation
status: done
version: '0.103.0'
created: 2026-12-21 10:57
updated: 2026-12-21 11:01
files:
  - src/spechatch/config.py
  - src/spechatch/test_lint.py
  - src/spechatch/attest.py
  - src/spechatch/verify.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - README.md
  - docs/cli-reference.md
  - docs/project-config-reference.md
scope:
  - src/spechatch/config.py
  - src/spechatch/test_lint.py
  - src/spechatch/attest.py
  - src/spechatch/verify.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - src/spechatch/agents.py
  - README.md
  - docs/cli-reference.md
  - docs/project-config-reference.md
tests:
  required: true
  paths:
    - tests/test_tdle_test_lint.py
    - tests/test_tdle_attest.py
    - tests/test_cli_help_and_man.py
    - tests/test_readme_docs.py
---

# 000114 — TDLE Anti-Fake-Green Test Linting and Release Truth Bundle Attestation

## 1. Intent & Problem

SpecHatch already covers ~90% of Truth-Driven Lifecycle Engineering (TDLE): Git-first Single Source of Truth (SSOT) specifications and `DEC-*` architectural decisions, multi-harness 9-IDE governance, drift/scope guards (`spechatch verify`), and JUnit test attribution (`spechatch test run`).

Two deterministic verification gaps remain for full TDLE parity:
1. **Polyglot Anti-"Fake-Green" Test Linting:** `spechatch verify` confirms that `tests.paths` exist and `spechatch test run` confirms tests pass, but neither statically catches AI-authored "fake-green" shortcuts inside linked test files (empty test bodies, trivial constant assertions like `assert True` / `expect(true).toBe(true)`, unconditional skips, or zero-assertion test functions) across Python, JS/TS, Go, Rust, and PHP.
2. **Release Truth Bundle / Attestation:** Teams and auditors lack a single deterministic, SHA-256-hashed JSON manifest capturing the exact commit's constitution hash, spec & decision content hashes, AC completion counts, verification findings, and optional JUnit/SARIF results — plus a `--verify` check to detect tampering or drift.

## 2. Scope & Non-Goals

### In Scope
- **Config (`spechatch.project.yml`):** Add opt-in `verify.lint_tests: bool = False` on `VerifyConfig` (default `False` to guarantee zero surprise failures on existing repositories).
- **Polyglot Anti-Fake-Green Test Linter (`src/spechatch/test_lint.py`):**
  - Zero-dependency, offline-first static analyzer inspecting linked test files in `tests.paths` across 5 ecosystems:
    - **Python (`*.py`):** Stdlib `ast` analyzer.
    - **JavaScript / TypeScript (`*.js`, `*.jsx`, `*.ts`, `*.tsx`, `*.mjs`, `*.cjs`):** Brace-balanced scanner for Jest/Vitest/Mocha/Playwright `test()` / `it()` / `describe.skip()`.
    - **Go (`*_test.go`):** Brace-balanced scanner for `func Test*(t *testing.T)`.
    - **Rust (`*.rs`):** Brace-balanced scanner for `#[test]` / `#[tokio::test]` functions.
    - **PHP (`*.php`):** Brace-balanced scanner for PHPUnit `function test*()` and Pest `test()` / `it()`.
  - Detects four deterministic anti-patterns:
    - `fake_green_empty_test`: test body with no executable statements.
    - `fake_green_trivial_assert`: constant-truth assertion (`assert True`, `expect(true).toBe(true)`, `assert!(true)`, `$this->assertTrue(true)`, etc.).
    - `fake_green_unconditional_skip`: unconditional skip (`@pytest.mark.skip`, unguarded `pytest.skip()`, `test.skip`/`it.skip`/`xit`/`xtest`, unguarded `t.Skip()`, `#[ignore]`, unguarded `markTestSkipped()`).
    - `fake_green_no_assertions`: test function with zero recognized assertion signals (respecting language-native assertion idioms, helper names containing `assert`/`verify`/`check`/`expect`, and inline `# spechatch: allow-no-assert` / `// spechatch: allow-no-assert` / `allow-fake-green` opt-outs).
  - Unsupported file extensions are skipped cleanly with zero errors.
  - Integrated into `verify_repository(..., lint_tests: bool | None = None)` and `spechatch verify --lint-tests`.
- **Release Truth Bundle (`src/spechatch/attest.py` + `spechatch attest` CLI):**
  - Pydantic-modeled canonical JSON Truth Bundle (`schema_version: 1`) containing: `project`, `mode`, `locale`, `version`, `generated_at`, `git` (`commit`, `branch`, `dirty`), `constitution` (`path`, `sha256`), `roadmap` (`path`, `sha256`, `has_drift`), `decisions` (counts + `content_sha256` per record), `specs` (counts + `content_sha256`, `ac_checked`, `ac_total`, `tests_required`, `tests_paths`), `verification` (live `verify_repository()` summary), optional `junit` (from repeatable `--junit <path>`), optional `sarif` (from repeatable `--sarif <path>`), and deterministic `bundle_sha256` (computed over canonical sorted-key JSON excluding `bundle_sha256` and `generated_at`).
  - `spechatch attest [-o/--output FILE] [--junit FILE]... [--sarif FILE]... [--lint-tests] [--version VER] [--verify FILE] [--json]` CLI subcommand.
  - `--verify <bundle.json>` recomputes `bundle_sha256` to detect tampering AND compares current repo `constitution.sha256` and spec content hashes against the bundle (exit `0` when valid, exit `1` when tampered or drifted).
- **Documentation & Help:**
  - Update `README.md` with TDLE positioning (`Why SpecHatch?` & `Everyday Commands` for `spechatch verify --lint-tests` and `spechatch attest`).
  - Update `docs/cli-reference.md`, `docs/project-config-reference.md`, and `src/spechatch/manpage.py`.

### Out of Scope
- Adding a 12th MCP tool (the native MCP server MUST remain at `11` `full` / `5` `core` tools within existing character budgets).
- External language parsers or AST libraries (tree-sitter, babel, etc.) — all 5 ecosystems use zero-dependency stdlib Python.
- Cryptographic asymmetric signing (GPG / Sigstore / Cosign) of Truth Bundles — SHA-256 content-addressable integrity hashing is in scope; external signature wrappers can sign the emitted JSON file directly.
- Modifying the `spechatch-site` repository without explicit user confirmation.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** specs whose `tests.paths` reference Python, JS/TS, Go, Rust, or PHP test files containing empty tests, trivial constant assertions, unconditional skips, or zero-assertion tests, **WHEN** `spechatch verify --lint-tests` (or `verify.lint_tests: true` in `spechatch.project.yml`) runs, **THEN** SpecHatch reports the corresponding `fake_green_*` findings with POSIX path and line number and exits non-zero in `strict` mode.
- [x] **AC-2:** **GIVEN** valid test files across Python, JS/TS, Go, Rust, and PHP using idiomatic assertions (`assert x == y`, `pytest.raises(...)`, `expect(a).toEqual(b)`, `t.Errorf(...)`, `assert_eq!(a, b)`, `$this->assertSame(...)`, conditional `skipif`, helper assertions, or `spechatch: allow-no-assert`), **WHEN** `spechatch verify --lint-tests` runs, **THEN** zero false-positive `fake_green_*` findings are emitted, and unsupported extensions (e.g., `.rb`, `.txt`) are skipped cleanly.
- [x] **AC-3:** **GIVEN** a project with `verify.lint_tests` unset (default `false`), **WHEN** `spechatch verify` runs without `--lint-tests`, **THEN** anti-fake-green test linting does not run and existing verification behavior is unchanged.
- [x] **AC-4:** **GIVEN** a SpecHatch repository (optionally with JUnit XML and SARIF JSON reports), **WHEN** `spechatch attest -o truth-bundle.json [--junit ...] [--sarif ...] [--lint-tests]` executes, **THEN** it writes a valid `schema_version: 1` JSON Truth Bundle containing `git`, `constitution.sha256`, `roadmap`, `decisions`, `specs` (with `content_sha256` and AC counts), `verification`, optional `junit`/`sarif` summaries, and a deterministic `bundle_sha256` digest.
- [x] **AC-5:** **GIVEN** a generated `truth-bundle.json`, **WHEN** `spechatch attest --verify truth-bundle.json` runs against the unchanged repo, **THEN** it exits `0`; and **WHEN** either the bundle JSON is modified (tampered) or a spec/constitution file changes (drifted), **THEN** `spechatch attest --verify truth-bundle.json` reports the exact mismatch and exits `1`.
- [x] **AC-6:** **GIVEN** updated `README.md`, `docs/cli-reference.md`, `docs/project-config-reference.md`, and `src/spechatch/manpage.py`, **WHEN** `spechatch man attest`, `spechatch attest --help`, and `make check` run, **THEN** all TDLE features are documented, MCP tool count/budgets remain unchanged, and all tests pass.

## 4. Edge Cases, Empty States & Error Handling

- **Unparseable Python test file (`SyntaxError`):** Emit a `fake_green_syntax_error` finding with line number instead of crashing `spechatch verify`.
- **Missing test file in `tests.paths`:** Already caught by `missing_test_file`; `test_lint` skips non-existent paths without duplicate errors.
- **Directory entries in `tests.paths`:** Recursively discover matching test files (`test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`, `*_test.go`, `*.rs`, `*Test.php`) inside the referenced directory.
- **Outside a Git repository:** `spechatch attest` gracefully records `git: { commit: null, branch: null, dirty: null }` instead of crashing.
- **Invalid `--junit` or `--sarif` file path / malformed XML or JSON:** Exit non-zero with a clear, actionable error message.
- **Malformed `--verify` bundle JSON or missing `bundle_sha256`:** Exit `1` with an explicit integrity failure message.
- **Cross-platform paths:** Normalize all recorded paths in `test_lint` findings and Truth Bundles to POSIX (`as_posix()`).

## 5. Clarifications / Open Questions

- None — all scope boundaries, 5-language polyglot rules, opt-in defaults, false-positive guards, and CLI/JSON contracts are resolved above.
