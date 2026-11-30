# 000025 — Atomic Tasks

- [x] **T1 — Implement `src/spechatch/makefile_gen.py`:** Runner auto-detection, TAB-safe `sh-*` target block renderer (Local SDD + optional Incubator groups + `sh-help`), standalone creation, and idempotent `--append` managed-block updater.
- [x] **T2 — Wire `spechatch create makefile` in `src/spechatch/cli.py`:** Add `makefile` subparser under `create` with `--output`, `--runner`, `--local-only`, `--append`, and `--force`.
- [x] **T3 — Dogfood in `Makefile`, add tests & update `README.md`:** Append the managed `sh-*` block to this repo's `Makefile`, add `tests/test_create_makefile.py`, update `README.md`, and verify with `make sh-help` and `spechatch verify`.
