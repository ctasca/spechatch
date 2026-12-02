# 000037 — Technical Plan

## 1. Architecture & Modules

### 1.1 `src/spechatch/resolve.py` (New Module)
- Pydantic models:
  - `DuplicateRenumberAction(old_id, new_id, old_path, new_path, kept_path)`
  - `ResolveReport(renumbered, roadmap_resolved, roadmap_had_conflicts, prose_conflicts, dry_run, clean, passed)`
- `_has_git_conflict_markers(text: str) -> bool`: detects `<<<<<<< ` / `=======` / `>>>>>>> ` at line start.
- `_find_prose_conflicts(config, cwd) -> list[str]`: scans Markdown files under `specs_dir` (excluding `roadmap_file`) and returns POSIX relative paths containing Git conflict markers.
- `resolve_conflicts(config, cwd, *, keep_paths=None, dry_run=False, locale=None) -> ResolveReport`:
  1. Scan for prose conflicts under `specs/` (excluding `ROADMAP.md`).
  2. Discover specs via `discover_specs(config, cwd)`, group by `spec.id`, and for each group with `len > 1`:
     - Pick `keeper` via `--keep` match or earliest `(created or "9999-99-99", path.as_posix())`.
     - For each non-keeper, compute `new_id = allocate_next_id(config, spec.kind, working_specs)` and (unless `dry_run`) call `rewrite_spec_id_on_disk(spec, new_id, all_specs=working_specs)`.
     - Update `working_specs` so subsequent duplicates allocate distinct IDs.
  3. Check `ROADMAP.md` for conflict markers or drift via `sync_roadmap(config, cwd, dry_run=dry_run, locale=locale)`.
  4. Return `ResolveReport` with `passed = (len(prose_conflicts) == 0)`.

### 1.2 CLI, Man Page & Docs
- `src/spechatch/cli.py`: add `"resolve"` to `LOCAL_COMMANDS`, register `resolve` subparser (`--dry-run`, `--keep` repeatable, `--json`), implement `_cmd_resolve()`.
- `src/spechatch/manpage.py`: add `"resolve": CommandDoc(...)` in `COMMAND_DOCS`.
- `README.md`: document `spechatch resolve` under Spec Authoring & Local Verification and update TOC.

## 2. Data Contracts & Dependencies

- **Zero new dependencies** (reuses `discover_specs`, `allocate_next_id`, `rewrite_spec_id_on_disk`, `sync_roadmap`).
- **Exit codes**: `0` when clean or all conflicts resolved cleanly; `1` when prose conflict markers remain in spec files or config is invalid.

## 3. Test Strategy

- `tests/test_resolve.py`:
  - Clean repo returns `clean=True`, exit `0`.
  - Conflicted `ROADMAP.md` (`<<<<<<<` / `=======` / `>>>>>>>`) is regenerated cleanly and passes `verify_repository()`.
  - Duplicate directory specs (`000001-alpha` vs `000001-beta`) renumber the newer one to `000002` and pass `verify_repository()`.
  - Duplicate single-file specs (`BUG-0001-a.md` vs `BUG-0001-b.md`) renumber cleanly.
  - `--keep` overrides which duplicate retains the original ID.
  - `--dry-run` reports planned actions without modifying disk.
  - Prose conflict markers inside `specification.md` leave the file untouched, report it in `prose_conflicts`, and exit `1`.
  - `--json` outputs valid structured `ResolveReport`.
