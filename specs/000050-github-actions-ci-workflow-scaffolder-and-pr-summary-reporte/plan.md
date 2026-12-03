# 000050 — Plan

1. **Core Module (`src/spechatch/ci_init.py`)**:
   - Define `TouchedSpecSummary` and `CISummary` Pydantic models.
   - Implement `render_github_verify_workflow()` and `write_ci_workflow()` with safe overwrite guard (`--force`) and `--dry-run`.
   - Implement `get_changed_files_since(cwd, base_ref)`, `count_acceptance_criteria(path)`, `build_ci_summary()`, and `render_ci_summary_markdown()` with idempotent `<!-- spechatch-ci-summary -->` marker.
2. **CLI & Manpage (`src/spechatch/cli.py`, `src/spechatch/manpage.py`)**:
   - Add `"ci"` to `LOCAL_COMMANDS` in `cli.py`.
   - Add `_cmd_ci()` and `ci` subparser (`init`, `summary`) in alphabetical order.
   - Add `COMMAND_DOCS["ci"]` in `manpage.py`.
3. **Docs & Tests**:
   - Document `spechatch ci init` and `spechatch ci summary` in `README.md`, `docs/getting-started.md`, and regenerate `docs/cli-reference.md`.
   - Add `tests/test_ci_init_and_summary.py` covering YAML validity, flags, overwrite guard, PR summary Markdown/JSON rendering, AC counting, and CLI exit codes.
