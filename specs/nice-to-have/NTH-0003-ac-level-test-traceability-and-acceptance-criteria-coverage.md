---
id: NTH-0003
kind: nice-to-have
title: AC-Level Test Traceability and Acceptance Criteria Coverage Matrix
status: wont_fix
closed_reason: SpecHatch stays strictly language-agnostic; language-specific test marker parsing (e.g. pytest decorators) is out of vision.
created: 2026-12-14 15:29
updated: '2026-12-19 10:50'
tests:
  required: false
---

# NTH-0003 — AC-Level Test Traceability and Acceptance Criteria Coverage Matrix

## 1. Desire

Today `tests.paths` links a specification to whole test files (e.g. `tests/test_setup_summarize.py`), so `spechatch test run` and `spechatch verify` know that a file ran and passed, **not** whether each individual Acceptance Criterion (`AC-1`, `AC-2`, `AC-3`, ...) is actually exercised by a test. An AI coding agent can still check off `- [x] **AC-4:**` without ever writing a test that verifies `AC-4`.

Add deterministic, framework-agnostic **AC-level test traceability** across `spechatch verify` and `spechatch test run`:
- Parse lightweight, language-agnostic AC markers from linked `tests.paths` files:
  - Inline comments / docstrings (e.g. `# AC-1`, `// AC-2`, `AC-3:` or qualified `000088:AC-1`)
  - Pytest markers (e.g. `@pytest.mark.ac("AC-1")` / `@pytest.mark.ac("000088:AC-1")`)
  - Gherkin / BDD tags (e.g. `@AC-1`, `@000088:AC-1` in `.feature` files)
- Compute an **AC Coverage Matrix** per spec (`covered_acs`, `uncovered_acs`, `ac_to_tests` mapping) surfaced in `spechatch verify`, `spechatch test run` (CLI + JSON + MCP), and `spechatch status`.
- Support an opt-in strict enforcement flag (e.g. `tests.require_ac_traceability: true` in `spechatch.project.yml` or `--strict-ac` on `spechatch verify`) that warns by default and fails verification when a `done` spec has any Acceptance Criterion with zero linked tests.

## 2. Why Later

File-level `tests.paths` attribution + JUnit regression tracking already provide solid spec-level health monitoring today. Retrofitting AC-level markers across existing test suites works best as an opt-in, progressive capability (warn-first, strict opt-in) rather than an immediate breaking gate.

## 3. Trigger to Promote

Promote via `spechatch promote NTH-0003 --to spec` when:
- Teams want auditable, per-requirement proof that every `AC-*` in a spec maps to at least one passing automated test (e.g. regulated industries, strict AI-agent guardrails), or
- We want `spechatch verify` to prevent AI agents from checking off `[x] AC-*` without corresponding test coverage.

## 4. Candidate Acceptance Criteria (for Promotion)

- [ ] **AC-1:** **GIVEN** a spec defining `AC-1`, `AC-2`, and `AC-3` linked via `tests.paths` to test files containing `# AC-1` and `@pytest.mark.ac("AC-2")` (or Gherkin `@AC-2`), **WHEN** `spechatch verify` or `spechatch test run` executes, **THEN** it reports `2/3` ACs covered (`AC-1`, `AC-2`) and flags `AC-3` as uncovered.
- [ ] **AC-2:** **GIVEN** `tests.require_ac_traceability: true` in `spechatch.project.yml` (or `spechatch verify --strict-ac`), **WHEN** a `done` test-required spec has one or more uncovered `AC-*` items, **THEN** `spechatch verify` fails with a clear `uncovered_ac` finding listing the missing AC IDs.
- [ ] **AC-3:** **GIVEN** a project with `tests.require_ac_traceability: false` (default), **WHEN** `spechatch verify` runs on existing repos without AC markers, **THEN** existing verification passes with zero breaking regressions.
- [ ] **AC-4:** **GIVEN** a multi-language repository (Python, TypeScript/JS, Go, Rust, or Gherkin `.feature` files), **WHEN** scanning linked `tests.paths` for AC markers, **THEN** comment-style (`# AC-1`, `// AC-1`), marker-style, and `@AC-1` tags are parsed deterministically without executing external parsers.
