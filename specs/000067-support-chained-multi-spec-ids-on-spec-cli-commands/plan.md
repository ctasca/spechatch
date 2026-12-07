# Plan — 000067: Support Chained Multi-Spec IDs on Spec CLI Commands

1. Add `_expand_spec_ids(raw_ids: list[str]) -> list[str]` in `src/spechatch/cli.py` to split comma-separated entries, strip whitespace, and deduplicate while preserving order.
2. Extend `inspect_specs(...)` in `src/spechatch/inspect_specs.py` with optional `spec_ids: list[str] | None = None` (keeping `spec_id: str | None = None` fully backwards-compatible) and erroring if any requested ID is missing.
3. Update `step`, `clarify`, `inspect`, `claim`, and `approve` parsers and command handlers in `src/spechatch/cli.py`:
   - `step`: `nargs="+"`, loop over expanded IDs, return `1` if any fails.
   - `clarify`: `nargs="+"`, guard `--interactive`/`--answer` when `len(ids) > 1`, preserve single-spec `--json`, emit `{"count", "passed", "specs"}` when `len(ids) > 1`.
   - `inspect`: `nargs="*"`, pass `spec_ids` to `inspect_specs(...)`.
   - `claim` & `approve`: `nargs="+"`, loop over expanded IDs, return `1` if any fails.
4. Update `src/spechatch/manpage.py` examples for `step`, `clarify`, `inspect`, `claim`, `approve` and regenerate `docs/cli-reference.md`.
5. Add comprehensive tests in `tests/test_multi_spec_cli.py` covering `AC-1` through `AC-5`.
