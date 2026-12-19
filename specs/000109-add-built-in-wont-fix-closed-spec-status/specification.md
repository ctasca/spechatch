---
id: '000109'
kind: spec
title: Add Built-In wont_fix Closed Status and closed_reason Metadata Across CLI, Reports, and Incubator
status: done
version: 0.99.0
created: 2026-12-19 10:35
updated: '2026-12-19 10:54'
tests:
  required: true
  paths:
    - tests/test_config.py
    - tests/test_incubator_migrations.py
    - tests/test_incubator_ledger.py
---

# 000109 — Add Built-In `wont_fix` Closed Status and `closed_reason` Metadata Across CLI, Reports, and Incubator

## 1. Intent & Problem

SpecHatch currently ships with two built-in `closed` statuses: `deferred` (*maybe later*) and `abandoned` (*started or explored, then dropped*). Neither clearly expresses a third common engineering decision: **deliberately rejected as out-of-scope or out-of-vision** (for example, rejecting a language-specific nice-to-have or bugfix in a language-agnostic project such as `NTH-0003`).

In addition, because `SpecFrontmatter` enforces strict schema validation (`extra="forbid"`), specs currently have no first-class `closed_reason` field to document *why* a spec was marked `wont_fix`, `abandoned`, or `deferred` — nor is that reason persisted in the Incubator `spec_ledger` or surfaced in comprehension, summary, or search outputs.

Adding `wont_fix` (`category: closed`, matching existing `snake_case` statuses `in_progress`/`in_review` and avoiding apostrophe quoting friction) as a built-in default status alongside an optional `closed_reason` field across Git frontmatter, Incubator DB (`0011_spec_closed_reason.py`), and generated reports ensures humans, dashboards, and AI agents immediately understand why a spec was closed.

## 2. Scope & Non-Goals

### In Scope
- **Built-in `wont_fix` closed status:**
  - Add `"wont_fix": StatusDefinition(category="closed")` to `_default_status_definitions()` in `src/spechatch/config.py` (`requires_test=False`, `requires_no_ambiguity=False`, `requires_human_approval=False`).
  - Ensure all closed-status sets recognize `"wont_fix"`: `src/spechatch/ci_init.py`, `src/spechatch/epic_local.py`, `src/spechatch/incubator/routes_coordination.py`, and `src/spechatch/status_view.py`.
- **Optional `closed_reason` frontmatter & model field:**
  - Add `closed_reason: str | None = None` to `SpecFrontmatter` and `SpecRecord` in `src/spechatch/specs.py` (stripped; blank string normalizes to `None`).
- **Incubator persistence & API sync:**
  - Add nullable `closed_reason: str | None` (`Text`) column to `SpecLedgerRow` (`spec_ledger`) in `src/spechatch/incubator/models.py`.
  - Add Alembic migration `0011_spec_closed_reason.py` under `src/spechatch/incubator/migrations/versions/` (with clean `upgrade()` and `downgrade()`).
  - Accept and persist `closed_reason` in single-spec upserts (`routes_ledger.py`), bulk roadmap sync (`routes_ledger.py` + `client.py` + `roadmap.py`), and return it in `SpecLedgerRow` / ledger API responses.
- **Reports & discovery integration:**
  - `src/spechatch/understand.py`: include `closed_reason: str | None = None` in `SpecUnderstanding` and display it in text/Markdown/JSON when present.
  - `src/spechatch/roadmap_summary.py`: include `closed_reason: str | None = None` in `SummarySpecItem` and display it in JSON/Markdown/HTML/text when present.
  - `src/spechatch/search.py`: index `closed_reason` under `Metadata` so local & MCP search queries find why specs were rejected.
  - Keep `specs/ROADMAP.md` table columns unchanged (avoiding a mostly-empty column across all rows).
- **Repo adoption & docs:**
  - Add `wont_fix` (`category: closed`) to SpecHatch's own `spechatch.project.yml` and update `NTH-0003` (`specs/nice-to-have/NTH-0003-ac-level-test-traceability-and-acceptance-criteria-coverage.md`) to `status: wont_fix` with an explicit `closed_reason`.
  - Update `docs/project-config-reference.md` if default statuses are enumerated.
- **Tests:** Cover default status, `closed_reason` parsing, migration `0011` upgrade/downgrade, Incubator sync/API round-trip, and report/search surfaces.

### Out of Scope
- Removing or renaming `deferred` or `abandoned`.
- Adding a new `specs/ROADMAP.md` table column.
- Adding a dedicated `/wont-fix` Incubator HTTP endpoint or new webhook event type.
- Supporting punctuation/apostrophes like `won't-fix` as a built-in status name.
- Modifying bundled core agent skills or rules (confirmed zero hardcoded closed-status lists).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a default `ProjectConfig` (or a repo initialized via `spechatch init`), **WHEN** `config.statuses.definitions` is inspected, **THEN** `"wont_fix"` is present with `category == "closed"`, `requires_test is False`, `requires_no_ambiguity is False`, and `requires_human_approval is False`.
- [x] **AC-2:** **GIVEN** a spec or nice-to-have with `status: wont_fix` and `closed_reason: "<reason>"` in YAML frontmatter, **WHEN** parsed by `discover_specs` and validated by `spechatch verify`, **THEN** `SpecRecord.closed_reason` equals `"<reason>"`, validation passes with zero errors, and the spec is excluded from active/open lists in `spechatch_context`, `spechatch epic status --local`, `spechatch ci summary`, and Incubator coordination.
- [x] **AC-3:** **GIVEN** an Incubator database migrated through `0011_spec_closed_reason.py`, **WHEN** a spec with `status: wont_fix` and `closed_reason` is upserted (individually or via bulk `roadmap sync --remote`), **THEN** `spec_ledger.closed_reason` persists the value, returns it in ledger API responses, and `alembic downgrade` / `upgrade` succeeds cleanly across SQLite/PostgreSQL/MySQL.
- [x] **AC-4:** **GIVEN** a closed spec with `closed_reason` set, **WHEN** `spechatch understand <id>`, `spechatch roadmap summarize`, or `spechatch search "<keyword-from-reason>"` runs, **THEN** `understand` and `roadmap summarize` include `closed_reason` in their structured and human-readable outputs, and `search` matches the spec via its `closed_reason`.
- [x] **AC-5:** **GIVEN** SpecHatch's own `spechatch.project.yml` and `NTH-0003` updated to `status: wont_fix` with `closed_reason`, **WHEN** `spechatch verify` and `make check` run, **THEN** `NTH-0003` is excluded from `active_specs`, `specs/ROADMAP.md` renders `wont_fix` cleanly, and all tests pass with zero issues.

## 4. Edge Cases, Empty States & Error Handling

- **Backward compatibility for existing `spechatch.project.yml` and specs:** Existing specs without `closed_reason` parse with `closed_reason=None`; blank/whitespace `closed_reason: "   "` normalizes to `None`; existing `spechatch.project.yml` files with explicit `statuses.definitions` continue loading unchanged.
- **No test or approval gate on `wont_fix`:** Because `wont_fix` is a `closed` status with `requires_test=False`, marking a `spec` or `bugfix` as `wont_fix` does not falsely trigger missing-test verification errors.
- **Migration safety:** `0011_spec_closed_reason.py` uses a nullable `Text` column with `op.batch_alter_table` (for SQLite compatibility) and honors `SPECHATCH_TABLE_PREFIX`, matching migrations `0007`–`0010`.

## 5. Clarifications / Open Questions

- None. Status identifier (`wont_fix`), `closed_reason` persistence (Git frontmatter + Incubator `spec_ledger` column via `0011_spec_closed_reason.py`), and report surfaces (`understand`, `roadmap summarize`, `search`) are all confirmed.
