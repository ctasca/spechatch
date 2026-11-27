# 000003 — Technical Plan

## 1. Architecture & Modules

```text
src/spechatch/
├── templates.py   # Built-in Markdown templates for all 7 kinds + paths.templates_dir override loader
├── specs.py       # SpecRecord model, frontmatter parser, SHA-256 content_hash, counter allocator, `create_spec()`, `discover_specs()`
├── runner.py      # Deterministic `validate_spec()` / `validate_all_specs()` (frontmatter, artifacts, ambiguity, dead links) + optional `--run-linked`
├── roadmap.py     # Deterministic `render_roadmap()`, `sync_roadmap()`, and `diff_roadmap()`
└── cli.py         # Wire `spechatch new`, `spechatch test`, and `spechatch roadmap sync|diff`
```

No new third-party dependencies are required (`hashlib`, `re`, `subprocess`, `difflib`, `datetime`, `pathlib`, `yaml`, `pydantic` are already available).

## 2. Core Data Contracts

### `specs.py`
- `SpecRecord(BaseModel)`:
  - `id: str`
  - `kind: str`
  - `title: str`
  - `status: str`
  - `path: Path` (directory for multi-artifact specs, `.md` file for single-file specs)
  - `primary_file: Path` (`specification.md` / `EPIC.md` / single `.md` file)
  - `epic_id: str | None = None`
  - `depends_on: list[str] = []`
  - `milestone: str | None = None`
  - `authors: list[str] = []`
  - `created: str | None = None`
  - `updated: str | None = None`
  - `tests_required: bool | None = None`
  - `linked_tests: dict[str, list[str]] = {}` (runner name → list of test targets)
  - `tasks_done: int = 0`
  - `tasks_total: int = 0`
  - `content_hash: str` (first 16 hex chars of SHA-256 across all spec files)
- `slugify(title: str) -> str` (lowercase ASCII kebab-case, max 60 chars)
- `allocate_next_id(config: ProjectConfig, kind: str, existing: list[SpecRecord], *, offline: bool = False, slug: str = "", today: date | None = None) -> str`
- `create_spec(...) -> SpecRecord`
- `discover_specs(config: ProjectConfig, cwd: Path) -> tuple[list[SpecRecord], list[str]]` (returns valid records + any parse errors)

### `runner.py`
- `ValidationIssue(BaseModel)`: `spec_id: str`, `path: Path`, `code: str`, `message: str`, `severity: Literal["error", "warning"] = "error"`
- `SpecCheckResult(BaseModel)`: `spec_id: str`, `kind: str`, `status: str`, `passed: bool`, `issues: list[ValidationIssue]`
- `validate_specs(config: ProjectConfig, cwd: Path, *, spec_id: str | None = None, run_linked: bool = False) -> list[SpecCheckResult]`

### `roadmap.py`
- `render_roadmap(config: ProjectConfig, specs: list[SpecRecord], cwd: Path) -> str`
- `sync_roadmap(config: ProjectConfig, cwd: Path, *, dry_run: bool = False) -> tuple[Path, bool, str]` (path, changed, diff)
- `diff_roadmap(config: ProjectConfig, cwd: Path) -> tuple[bool, str]` (has_drift, unified_diff)

## 3. CLI Contract (`src/spechatch/cli.py`)

```text
spechatch new <kind> <title> [--epic ID] [--depends-on ID,ID] [--milestone M] [--author A] [--offline] [--id ID]
spechatch test [SPEC_ID] [--run-linked]
spechatch roadmap sync [--dry-run]
spechatch roadmap diff
```

## 4. Test Strategy
- `tests/test_templates_and_new.py`: counter sharing (`global` vs per-kind `BUG-0001`/`HF-0001`/`E-0001`), multi-artifact vs single-file creation, `--offline` `DRAFT-YYYYMMDD-<slug>`, custom template override, `content_hash` determinism.
- `tests/test_runner_and_validator.py`: valid spec passes, missing artifact fails, `[NEEDS CLARIFICATION]` fails on `clarified`/`active`/`complete` but allowed on `draft`, dead test link fails (including `::test_fn` stripping), `tests.required` with 0 linked tests fails on `done`.
- `tests/test_roadmap.py`: Epics roll-up (`1/2 done`), milestone column, deterministic sorting, `sync` idempotency, `diff` detects missing/drifted rows.
- `tests/test_cli_spec_lifecycle.py`: end-to-end CLI workflow (`init` → `new` → `test` → `roadmap sync` → `roadmap diff`).
