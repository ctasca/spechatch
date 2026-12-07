---
id: '000065'
kind: spec
title: CLI for managing spechatch.project.yml (spechatch config)
status: done
version: 0.62.0
authors:
- ctasca
created: '2026-12-07 11:19'
updated: '2026-12-07 11:36'
files:
  - src/spechatch/config_ops.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
  - README.md
tests:
  required: true
  files:
    - tests/test_config_cli.py
---

# 000065 — CLI for Managing `spechatch.project.yml` (`spechatch config`)

## 1. Problem Statement

`spechatch.project.yml` is the single source of truth for project settings (`locale`, `mode`, `secret_prefix`, `paths`, `counters`, `tests.runners`, `agents.targets`, `agents.compiler.*`, `commands`, `security.scanners`). Today, every change requires opening `spechatch.project.yml` by hand, remembering nested YAML paths and field names, and hoping no typo slips through.

Providing a first-class **`spechatch config`** command group lets humans, scripts, and AI agents inspect, validate, and mutate `spechatch.project.yml` safely from the CLI with full Pydantic validation before touching disk.

## 2. Scope & Subcommands

Introduce `spechatch config <subcommand>` with the following subcommands:

| Subcommand | Purpose |
| :--- | :--- |
| `spechatch config show [--section <path>] [--json]` | Display the validated effective configuration (or a dot-path subtree) as YAML or JSON. |
| `spechatch config get <key> [--json]` | Read a single dot-path value (`agents.compiler.enabled`, `locale`, `agents.targets`, `tests.runners.pytest.command`). Prints scalars as plain text for shell scripting, or YAML/JSON for collections. |
| `spechatch config set <key> <value> [--dry-run] [--json]` | Set a dot-path key with YAML/JSON type coercion, strict schema + unknown-key validation, and atomic write via `render_project_config_yaml`. |
| `spechatch config add <key> <value...> [--dry-run] [--json]` | Idempotently append unique values to a list-typed key (e.g., `agents.targets`, `agents.skills`, `agents.rule_packs`, `tests.required`). |
| `spechatch config remove <key> <value...> [--dry-run] [--json]` | Remove one or more values from a list-typed key. |
| `spechatch config unset <key> [--dry-run] [--json]` | Remove a dynamic map entry (e.g., `tests.runners.pytest`, `security.scanners.bandit`) or reset an optional field (e.g., `secret_prefix`) to its schema default. |
| `spechatch config validate [--json]` | Validate `spechatch.project.yml` against `ProjectConfig` and flag unknown/typo keys. |
| `spechatch config path` | Print the resolved path to `spechatch.project.yml` (honoring `--config` / `SPECHATCH_CONFIG`). |

### Design Invariants & Edge Cases

1. **Zero silent typos:** Mutating or validating a dotted path traverses `ProjectConfig`'s Pydantic model hierarchy and rejects unknown fields on fixed models (e.g., `agents.compiler.enbaled`) with a clear error listing valid sibling keys, while permitting arbitrary string keys inside `dict[str, ...]` fields (`paths.kinds`, `artifacts`, `counters`, `tests.runners`, `statuses.definitions`, `security.scanners`).
2. **Validate-before-write:** Every mutating subcommand (`set`, `add`, `remove`, `unset`) validates the candidate dictionary with `ProjectConfig.model_validate(...)` before writing to disk. On validation failure, `spechatch.project.yml` is untouched and the CLI exits with code `1`.
3. **Smart value parsing for `set`:**
   - Parses `<value>` with `yaml.safe_load` when appropriate so `true`/`false` become `bool`, `12` becomes `int`, `null` becomes `None`, and `[a, b]` becomes `list`.
   - For list-typed targets, accepts either YAML/JSON list syntax (`[cursor, claude]`) or comma-separated syntax (`cursor,claude`).
   - Preserves string values when the target field expects `str` (e.g., `secret_prefix`, `project`, `locale`).
4. **Dry-run support:** `--dry-run` performs full validation and prints the old/new value without modifying `spechatch.project.yml`.
5. **Respects `--config` / `SPECHATCH_CONFIG`:** Uses the same config path resolution (`resolve_config_path`) as all other `spechatch` commands.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** an initialized project with `spechatch.project.yml`, **WHEN** the user runs `spechatch config path`, `spechatch config show`, `spechatch config show --section agents.compiler --json`, and `spechatch config get locale`, **THEN** each exits `0` and outputs the resolved path, YAML/JSON config, filtered subtree, and plain scalar value respectively.
- [x] **AC-2:** **GIVEN** an initialized project, **WHEN** the user runs `spechatch config set agents.compiler.enabled true` and `spechatch config set mode advisory`, **THEN** `spechatch.project.yml` is updated atomically with validated YAML and `spechatch config get agents.compiler.enabled` returns `true`.
- [x] **AC-3:** **GIVEN** a typo or invalid value (e.g., `spechatch config set agents.compiler.enbaled true` or `spechatch config set mode bogus`), **WHEN** the command executes, **THEN** it exits with code `1`, prints an actionable error to `stderr`, and leaves `spechatch.project.yml` completely unchanged.
- [x] **AC-4:** **GIVEN** a list-typed key such as `agents.targets`, **WHEN** the user runs `spechatch config add agents.targets windsurf cline` (including duplicates) and `spechatch config remove agents.targets cursor`, **THEN** items are deduplicated/appended and removed in order, persisted cleanly, and rejected with exit code `1` if the key is not a list.
- [x] **AC-5:** **GIVEN** a dynamic map entry (e.g., `tests.runners.pytest`) or optional field (`secret_prefix`), **WHEN** the user runs `spechatch config unset <key>`, **THEN** the entry is removed or reset to its default; attempting `unset` on a required field (`project`) fails with exit code `1` without modifying the file.
- [x] **AC-6:** **GIVEN** `--dry-run` on `set`, `add`, `remove`, or `unset`, **WHEN** the command executes, **THEN** it validates and reports the change without modifying `spechatch.project.yml` on disk.
- [x] **AC-7:** **GIVEN** a `spechatch.project.yml` file, **WHEN** the user runs `spechatch config validate`, **THEN** it exits `0` on a valid config and exits `1` with clear diagnostics on invalid values or unknown model keys; and `spechatch man config`, `docs/cli-reference.md`, `README.md`, `make check`, and `spechatch verify` all pass with 0 issues.

## 4. Out of Scope

- Interactive TUI / curses form wizard (can be layered on top of `config_ops.py` later if desired).
- Managing `.env` secrets or `SPECHATCH_*` environment variables (already handled by `spechatch secret`).
- Preserving arbitrary inline YAML comments during `set`/`add`/`remove`/`unset` (output is normalized via `render_project_config_yaml`).
