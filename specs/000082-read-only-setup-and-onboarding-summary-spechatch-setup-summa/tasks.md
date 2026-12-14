# 000082 — Atomic Tasks

- [x] **T1 — Build `setup_summary` collector and renderers:** Create `src/spechatch/setup_summary.py` with `SetupSummary`, `collect_setup_summary`, credential-stripping URL sanitizer, and `text`/`markdown`/`json` renderers.
- [x] **T2 — Wire `spechatch setup summarize` CLI & docs:** Add `summarize` subcommand under `setup` in `src/spechatch/cli.py`, update `src/spechatch/manpage.py`, and regenerate `docs/cli-reference.md`.
- [x] **T3 — Add comprehensive tests:** Create `tests/test_setup_summarize.py` covering `AC-1`–`AC-5` including secret redaction and uninitialized repo handling.
- [x] **T4 — Verify gates & finalize:** Run `spechatch verify`, `spechatch_test_run(remote=true)`, check off `AC-1`–`AC-5`, bump MINOR version (`0.75.0`) via MCP `spechatch_version`, sync via MCP `spechatch_roadmap_sync`, and confirm `make check` with the user before committing.
