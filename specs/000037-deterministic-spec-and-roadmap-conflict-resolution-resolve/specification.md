---
id: '000037'
kind: spec
title: Deterministic Spec and Roadmap Conflict Resolution (resolve)
status: done
version: 0.36.0
authors:
- ctasca
created: '2026-12-01 14:38'
updated: '2026-12-01 14:47'
files:
  - src/spechatch/resolve.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - src/spechatch/makefile_gen.py
  - src/spechatch/justfile_gen.py
  - README.md
tests:
  required: true
  files:
    - tests/test_resolve.py
---

# 000037 — Deterministic Spec and Roadmap Conflict Resolution (`resolve`)

## 1. Intent & Problem

When teams use `spechatch` in standalone local mode (without a central Incubator server) — or merge parallel branches that each added a spec — two predictable Git conflicts occur:
1. **`specs/ROADMAP.md` merge conflicts**: Both branches append rows to the generated roadmap table, leaving Git conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`).
2. **Duplicate spec IDs**: Two offline/standalone branches independently allocate the same sequential ID (e.g. `000005-auth` and `000005-search`). Git merges both folders cleanly, but `spechatch verify` fails until one spec is manually renamed, its YAML frontmatter `id:` and `# <id>` headings updated, its cross-references (`depends_on`, `epic_id`) rewritten, and `ROADMAP.md` regenerated.

Meanwhile, automated Git merge drivers can behave unpredictably mid-rebase. An explicit, deterministic **`spechatch resolve`** CLI command solves both conflict classes transparently with `--dry-run` preview while refusing to guess on prose conflicts inside spec bodies.

## 2. Scope & Non-Goals

### In Scope
1. **New Resolution Module (`src/spechatch/resolve.py`)**
   - `ResolveReport` / `DuplicateRenumberAction` Pydantic models for structured human and `--json` output.
   - **Prose conflict detection**: Scan all spec Markdown files under `specs/` for unresolved Git merge conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`) — never auto-edit conflicted spec bodies; record them in `prose_conflicts` and return a non-zero exit code when any exist.
   - **Duplicate spec ID resolution**:
     - Group discovered specs by `spec.id`.
     - For any `spec.id` with `> 1` spec, deterministically select which spec keeps the original ID:
       - If `--keep <path>` matches one of the duplicates, keep that spec.
       - Otherwise, keep the earliest spec by `(created timestamp or '9999-99-99', path.as_posix())`.
     - For each remaining duplicate, allocate the next unused sequential ID via `allocate_next_id()` (respecting the spec's configured counter) and rewrite it on disk using the existing `rewrite_spec_id_on_disk()` helper (renaming folder/file, updating frontmatter `id:`, headings, and `depends_on`/`epic_id` cross-references).
   - **Roadmap regeneration**:
     - Detect whether `specs/ROADMAP.md` contains Git conflict markers (`<<<<<<<`) or has drifted from `specs/`.
     - Regenerate `specs/ROADMAP.md` deterministically via `sync_roadmap()` (unless `--dry-run`).
2. **CLI Command (`spechatch resolve`) & Ergonomics**
   - Register `resolve` in `LOCAL_COMMANDS` in `src/spechatch/cli.py`:
     - `spechatch resolve [--dry-run] [--keep PATH ...] [--json]`
   - Add `CommandDoc` entry for `resolve` in `src/spechatch/manpage.py`.
   - Document `spechatch resolve` in `README.md`.

### Out of Scope
- Custom Git merge drivers (`.gitattributes` / `.git/config` `merge.spechatch-roadmap.driver`) — intentionally avoided so rebases never run hidden side effects.
- Auto-resolving prose Git conflict markers inside `specification.md`, `plan.md`, or `tasks.md`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repository whose `specs/ROADMAP.md` contains Git conflict markers (`<<<<<<<` / `=======` / `>>>>>>>`), **WHEN** a user runs `spechatch resolve`, **THEN** `specs/ROADMAP.md` is regenerated cleanly from `specs/` with 0 conflict markers and exit code `0`.
- [x] **AC-2:** **GIVEN** two specs sharing the same ID (e.g. `000005-auth` created earlier and `000005-search` created later), **WHEN** a user runs `spechatch resolve`, **THEN** `000005-auth` retains `000005`, `000005-search` is renumbered to `000006` (folder, frontmatter `id:`, headings, and `ROADMAP.md` updated), and `spechatch verify` passes with 0 findings.
- [x] **AC-3:** **GIVEN** duplicate spec IDs and `--keep specs/000005-search`, **WHEN** a user runs `spechatch resolve --keep specs/000005-search`, **THEN** `000005-search` retains `000005` and the other duplicate is renumbered instead.
- [x] **AC-4:** **GIVEN** duplicate spec IDs or a conflicted `ROADMAP.md`, **WHEN** a user runs `spechatch resolve --dry-run`, **THEN** the planned renumbering actions and roadmap regeneration are reported (text or `--json`) without modifying any files on disk.
- [x] **AC-5:** **GIVEN** a spec Markdown file (e.g. `specification.md`) containing unresolved Git prose conflict markers (`<<<<<<<`), **WHEN** a user runs `spechatch resolve`, **THEN** the spec file is left completely untouched, its path is reported in `prose_conflicts`, and `spechatch resolve` exits with status `1`.
- [x] **AC-6:** **GIVEN** a clean repository with no conflicts or duplicate IDs, **WHEN** a user runs `spechatch resolve`, **THEN** it reports no conflicts found, modifies nothing, and exits with status `0`.
- [x] **AC-7:** **GIVEN** `spechatch resolve`, `manpage.py`, `README.md`, and `tests/test_resolve.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all tests, lint, typecheck, CLI help/manpage checks, and verification pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Three-way duplicate IDs**: If 3 specs share `000005`, the kept spec stays `000005` and the remaining two are allocated `000006` and `000007` sequentially (updating the working `all_specs` list after each renumber so they never collide with each other).
- **Single-file specs (bugfix/hotfix/brainstorm)**: Works identically for both directory specs (`specs/000005-.../`) and single-file specs (`specs/bugfixes/BUG-0001-...md`) via `rewrite_spec_id_on_disk()`.
- **Conflict markers inside fenced code blocks**: Only treat lines starting with `<<<<<<< `, `=======`, or `>>>>>>> ` at column 0 as Git conflict markers (ignoring inline mentions in prose).

## 5. Clarifications / Open Questions

- Resolved: skip Git merge driver; provide explicit `spechatch resolve [--dry-run] [--keep PATH] [--json]`.
