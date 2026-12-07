# Tasks — 000067: Support Chained Multi-Spec IDs on Spec CLI Commands

- [x] **T-1:** Add `spec_ids: list[str] | None = None` support to `inspect_specs()` in `src/spechatch/inspect_specs.py`.
- [x] **T-2:** Add `_expand_spec_ids()` and multi-spec support for `step`, `clarify`, `inspect`, `claim`, and `approve` in `src/spechatch/cli.py`.
- [x] **T-3:** Update `src/spechatch/manpage.py` and regenerate `docs/cli-reference.md`.
- [x] **T-4:** Add tests in `tests/test_multi_spec_cli.py` covering `AC-1` through `AC-5`.
- [x] **T-5:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
