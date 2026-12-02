# 000013 — Atomic Tasks

- [x] **T1 — Blueprint Renderer (`src/spechatch/blueprint.py`):** Implement built-in template, template resolution (`--template` > `.spechatch/templates/blueprint.md` > built-in), placeholder substitution, and file writer with `--force` guard.
- [x] **T2 — CLI & README (`src/spechatch/cli.py`, `README.md`):** Add `spechatch create blueprint --name ... [--template ...] [--output ...] [--force]` and document in `README.md`.
- [x] **T3 — Tests & Verification:** Add `tests/test_create_blueprint.py`, verify `make check`, `spechatch roadmap sync`, and `spechatch verify`.
