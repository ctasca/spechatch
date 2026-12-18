# 000103 — Atomic Tasks

- [x] **T1 — Sync Makefile generator (`src/spechatch/makefile_gen.py`):** Add all modern Local SDD `sh-*` targets, `.PHONY` entries, `sh-help` lines, and updated flags (`TOKENS`, `LOCAL`, `AUTH`).
- [x] **T2 — Sync Justfile generator (`src/spechatch/justfile_gen.py`):** Mirror all newly added Local SDD `sh-*` recipes while preserving `--local-only` and cross-platform behavior.
- [x] **T3 — Add optional Makefile/Justfile append flow to Setup Wizard (`src/spechatch/wizard.py`):** Prompt for optional shortcut generation, detect existing `Makefile`/`justfile`, offer `append` (default) / `overwrite` / `skip`, support `--dry-run`, and handle malformed markers gracefully.
- [x] **T4 — Tests & verification (`tests/test_create_makefile.py`, `tests/test_create_justfile.py`, `tests/test_setup_wizard.py`):** Cover AC-1 through AC-6, sync `specs/ROADMAP.md`, and verify lint, typecheck, and test suite.
