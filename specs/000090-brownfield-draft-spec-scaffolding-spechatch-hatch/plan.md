# 000090 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/hatch.py`**:
   - Add `HatchedSpecResult` and `HatchRunReport` Pydantic models.
   - Add `_existing_hatched_sources(config, cwd) -> set[str]` scanning existing spec frontmatter (`hatched_from:`) so re-running `spechatch hatch` is idempotent.
   - Add `_render_hatched_specification(spec_id, cand, frontmatter_block)` and `_render_hatched_plan(spec_id, cand)` producing `spechatch inspect`-conforming Markdown pre-filled with discovered endpoints, commands, models, public symbols, starter `GIVEN / WHEN / THEN` ACs, and `[NEEDS CLARIFICATION]` markers.
   - Add `hatch_candidates(config, cwd, candidates, *, dry_run=False, force=False, epic_id=None, authors=None, locale=None) -> HatchRunReport` using `create_spec()`, injecting `tests.paths` & `hatched_from` cleanly into frontmatter, overwriting the generated `specification.md` & `plan.md` with the enriched brownfield drafts, and syncing `specs/ROADMAP.md` via `sync_roadmap()`.
   - Add `render_hatch_run_text(report: HatchRunReport) -> str`.

2. **`src/spechatch/cli.py`**:
   - Extend `hatch_parser` with `--write`, `--all`, `-i`/`--interactive`, `--force`, `--epic`, and `--lang`.
   - In `_cmd_hatch()`:
     - When none of `--write`, `--all`, `-i` is set: preserve `000089` read-only discovery output verbatim.
     - When `--write`, `--all`, or `-i` is set: require `spechatch.project.yml` (exit `1` with helpful message if missing), run interactive multi-select via `StdlibAnsiPrompter` when `-i` is active, call `hatch_candidates(..., dry_run=args.dry_run)`, and print JSON or human summary.

3. **`src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`**:
   - Update `hatch` docs and regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- Reuses `create_spec()` (`src/spechatch/specs.py`), `sync_roadmap()` (`src/spechatch/roadmap.py`), and `StdlibAnsiPrompter` (`src/spechatch/wizard.py`).
- Zero new external dependencies.

## 3. Test Strategy

- **`tests/test_hatch_scaffolding.py`**:
  - End-to-end `spechatch hatch <path> --write` and `--all` on Python & PHP brownfield repos.
  - Assert `inspect_specs()` returns `passed=True` (`0` findings) and `clarify_spec()` finds `[NEEDS CLARIFICATION]` markers on hatched specs.
  - Assert `tests.paths` pre-linking, `specs/ROADMAP.md` updated, idempotent skip on second run, `--force` override, `--dry-run` no-op, uninitialized repo exit `1`, and `-i` interactive selection with a scripted prompter.
