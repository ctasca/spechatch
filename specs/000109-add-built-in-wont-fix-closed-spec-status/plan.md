# 000109 — Technical Plan

## 1. Architecture & Modules

- **Core Config & Frontmatter:**
  - `src/spechatch/config.py`: add `"wont_fix": StatusDefinition(category="closed")` to `_default_status_definitions()`.
  - `src/spechatch/specs.py`: add `closed_reason: str | None = None` to `SpecFrontmatter` (using `_coerce_optional_str`) and `SpecRecord`, and populate it in `discover_specs`.
- **Closed-Status Consumers:**
  - `src/spechatch/ci_init.py`: include `"wont_fix"` in the closed/done exclusion tuple.
  - `src/spechatch/epic_local.py`: add `"wont_fix"` to `_CLOSED_STATUSES`.
  - `src/spechatch/incubator/routes_coordination.py`: add `"wont_fix"` to `_CLOSED_STATUSES`.
  - `src/spechatch/status_view.py`: include `"wont_fix"` in closed-status styling/classification.
- **Incubator DB & API:**
  - `src/spechatch/incubator/models.py`: add `closed_reason: str | None = Field(default=None, nullable=True)` on `SpecLedgerRow`, and include `closed_reason: str | None = None` on ledger upsert/bulk-upsert/response Pydantic schemas.
  - `src/spechatch/incubator/migrations/versions/0011_spec_closed_reason.py`: add nullable `closed_reason` (`sa.Text()`) column to `<prefix>spec_ledger` using `batch_alter_table` for SQLite/PostgreSQL/MySQL compatibility.
  - `src/spechatch/incubator/routes_ledger.py`, `src/spechatch/client.py`, `src/spechatch/roadmap.py`: propagate `closed_reason` during single-spec upsert, bulk roadmap sync, and ledger reads.
- **Reports & Search:**
  - `src/spechatch/understand.py`: add `closed_reason: str | None = None` to `SpecUnderstanding` and render it in text/Markdown output when present.
  - `src/spechatch/roadmap_summary.py`: add `closed_reason: str | None = None` to `SummarySpecItem` and display it in Markdown/HTML/text output when present.
  - `src/spechatch/search.py`: include `closed_reason` in spec `Metadata` section indexing.
- **Repo Adoption & Docs:**
  - `spechatch.project.yml`: add `wont_fix` (`category: closed`) under `statuses.definitions`.
  - `specs/nice-to-have/NTH-0003-ac-level-test-traceability-and-acceptance-criteria-coverage.md`: set `status: wont_fix` and `closed_reason`.
  - `docs/project-config-reference.md`: document `wont_fix` in default statuses if enumerated.

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies; zero CLI flag or MCP schema changes.
- Additive schema changes only:
  - YAML frontmatter: optional `closed_reason: str | None = None`.
  - DB table `<prefix>spec_ledger`: nullable `closed_reason TEXT` via migration `0011_spec_closed_reason.py`.
  - API & report Pydantic schemas (`SpecLedgerResponse`, `SpecUnderstanding`, `SummarySpecItem`): optional `closed_reason: str | None = None`.

## 3. Test Strategy

- **`tests/test_config.py`:** Verify `wont_fix` default status, `SpecFrontmatter` / `SpecRecord` `closed_reason` parsing & blank normalization, `verify_repository`, `ci_init`, `epic_local`, `understand`, `roadmap_summary`, and `search` indexing (AC-1, AC-2, AC-4).
- **`tests/test_incubator_migrations.py`:** Verify migration `0011_spec_closed_reason` upgrades and downgrades cleanly (AC-3).
- **`tests/test_incubator_ledger.py`:** Verify `closed_reason` persists across single-spec upsert, bulk roadmap sync, and ledger API reads, and `wont_fix` is excluded from coordination active specs (AC-2, AC-3).
- **`spechatch_verify` & `make check`:** Verify `NTH-0003` (`wont_fix` + `closed_reason`) and full suite pass with 0 issues (AC-5).
