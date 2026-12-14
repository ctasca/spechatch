---
id: 000090
kind: spec
title: Brownfield Draft Spec Scaffolding (spechatch hatch)
status: done
epic_id: E-0006
depends_on:
  - "000089"
version: 0.82.0
created: 2026-12-14 16:04
updated: 2026-12-14 16:05
tests:
  required: true
  paths:
    - tests/test_hatch_scaffolding.py
    - tests/test_hatch_discovery.py
---

# 000090 — Brownfield Draft Spec Scaffolding (`spechatch hatch`)

## 1. Intent & Problem

Spec `000089` delivered read-only brownfield surface discovery (`spechatch hatch --dry-run` / `--json`). To make brownfield onboarding genuinely actionable, developers and AI agents need `spechatch hatch` to scaffold real `draft` specs on disk (`specification.md`, `plan.md`, `tasks.md`) from discovered `ModuleCandidate` entries — pre-linked to existing `tests.paths`, pre-filled with discovered routes/CLI commands/models, skeleton `GIVEN / WHEN / THEN` ACs, and targeted `[NEEDS CLARIFICATION]` markers ready for `spechatch clarify`.

## 2. Scope & Non-Goals

### In Scope
1. **Draft Spec Scaffolding Engine (`src/spechatch/hatch.py`)**:
   - Pydantic result models: `HatchedSpecResult(spec_id, title, path, source_files, linked_tests, status: Literal["created", "skipped_existing", "dry_run"])` and `HatchRunReport(project, dry_run, created_count, skipped_count, results)`.
   - `hatch_candidates(config, cwd, candidates, *, dry_run=False, force=False, epic_id=None, authors=None, locale=None, remote_id_allocator=None) -> HatchRunReport`:
     - Checks existing specs for `hatched_from:` (or direct source-file match) to skip already-hatched modules idempotently unless `force=True`.
     - Allocates sequential IDs via `create_spec()` (or optional remote allocator), honoring `spechatch.project.yml` counters and configured `locale`.
     - Enriches `specification.md` (preserving all standard headings so `spechatch inspect` passes, pre-populating `tests.paths` and `hatched_from` frontmatter, discovered surface summary, starter `GIVEN / WHEN / THEN` ACs, and targeted `[NEEDS CLARIFICATION]` markers).
     - Enriches `plan.md` (source files, endpoints/commands/models inventory, and linked test strategy) and `tasks.md`.
     - Calls `sync_roadmap(config, cwd)` after creating one or more specs so `specs/ROADMAP.md` stays drift-free.
2. **CLI Scaffolding Flags (`src/spechatch/cli.py`, `src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`)**:
   - Extend `spechatch hatch`:
     - `--write`: scaffold `draft` specs for discovered candidates (matching `PATH ...` / `--limit` / `--lang-filter`).
     - `--all`: scaffold `draft` specs for all discovered candidates (up to `--limit` if given).
     - `-i` / `--interactive`: interactive multi-select picker (reusing `WizardPrompter` from `src/spechatch/wizard.py`) to choose which discovered candidates to hatch.
     - `--force`: re-hatch candidates even if an existing spec already covers that source file.
     - `--epic EPIC_ID`: optionally attach hatched specs under an epic.
     - `--lang LOCALE`: optional template locale override.
     - `--dry-run`: always keeps execution strictly read-only even when combined with `--write` or `--all`.
   - Preserve read-only default when none of `--write`, `--all`, or `-i` is passed (100% backward compatible with `000089`).
3. **Regression Tests (`tests/test_hatch_scaffolding.py`)**:
   - Verify created `draft` specs pass `spechatch inspect` and surface actionable markers in `spechatch clarify`.
   - Verify `tests.paths` pre-linking, idempotent skip on re-run, `--force` override, `--dry-run` safety, `-i` interactive selection with scripted prompter, and `specs/ROADMAP.md` auto-sync.

### Out of Scope
- `spechatch setup wizard` / `spechatch setup summarize` brownfield prompts and `spechatch-driven-development` skill updates (handled in Child Spec 3 of `E-0006`).
- External LLM calls or mutating existing production source files.

## 3. Acceptance Criteria (GIVEN / WHEN / THEN)

- [x] **AC-1:** **GIVEN** an initialized repository with discovered Python or PHP/TS/Go/Rust candidates, **WHEN** a user runs `spechatch hatch <path> --write` (or `spechatch hatch --all`), **THEN** SpecHatch scaffolds valid `draft` spec directories (`specification.md`, `plan.md`, `tasks.md`) with `tests.paths` pre-linked, discovered routes/commands/models documented, starter `GIVEN / WHEN / THEN` ACs, and `[NEEDS CLARIFICATION]` markers, and updates `specs/ROADMAP.md`.
- [x] **AC-2:** **GIVEN** a newly hatched `draft` spec, **WHEN** `spechatch inspect <id>` and `spechatch clarify <id>` execute, **THEN** `spechatch inspect` reports `conforms: true` (0 findings) and `spechatch clarify` detects the generated `[NEEDS CLARIFICATION]` markers.
- [x] **AC-3:** **GIVEN** a module already hatched into an existing spec (`hatched_from`), **WHEN** `spechatch hatch --all` runs a second time without `--force`, **THEN** it skips the already-hatched module (`skipped_existing`) without creating duplicate specs; passing `--force` scaffolds a new spec.
- [x] **AC-4:** **GIVEN** `--all --dry-run` or `--write --dry-run`, **WHEN** `spechatch hatch` runs, **THEN** zero spec files are created or modified and the output previews the candidates that would be hatched.
- [x] **AC-5:** **GIVEN** `-i` / `--interactive` with a multi-select prompter selecting a subset of candidates, **WHEN** `spechatch hatch -i` runs, **THEN** only the selected candidates are scaffolded into `draft` specs.
- [x] **AC-6:** **GIVEN** the updated codebase and test suite, **WHEN** `make check` and `spechatch verify` execute, **THEN** all linters, type checks, tests, and strict spec verifications pass with zero errors.

## 4. Edge Cases, Empty States & Error Handling

- **Uninitialized repository (missing `spechatch.project.yml`):** Read-only discovery (`--dry-run` / `--json`) still works without `spechatch.project.yml`, while `--write` / `--all` / `-i` returns exit code `1` with a clear hint to run `spechatch setup wizard` or `spechatch init` first.
- **Zero candidates discovered:** `--write` / `--all` / `-i` exits `0` cleanly with no files created.
- **Candidate with zero linked tests:** `tests.paths` is omitted (not written as an empty list) and `plan.md` notes a `[NEEDS CLARIFICATION]` reminder to add test coverage.
- **Interactive prompt cancelled / empty selection:** Exits `0` cleanly with `0` specs created.

## 5. Clarifications / Open Questions

- None. Builds directly on `000089`'s `HatchDiscoveryReport` and `create_spec()`.
