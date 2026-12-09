# Implementation Plan — 000070: First-Class Architectural Decision Memory

## Architecture & Module Breakdown

1. **`src/spechatch/decisions.py` (new focused module):**
   - `DecisionError(Exception)`
   - `DecisionStatus = Literal["active", "superseded", "deprecated"]`
   - `DecisionRecord(BaseModel)`: `id`, `status`, `choice`, `rejected: list[str]`, `reason`, `scope: list[str]`, `superseded_by: str | None = None` (with Pydantic validators normalizing string → single-element list for `rejected` and `scope`).
   - `DecisionEntry(BaseModel)`: flattened view combining `DecisionRecord` fields with `spec_id`, `spec_title`, `spec_path`, and optional `matches_spec_scope: bool | None`.
   - `parse_decisions_from_frontmatter(raw: Any) -> tuple[list[DecisionRecord], list[str]]`: safely parses `decisions:` from YAML frontmatter without crashing discovery.
   - `next_decision_id(specs: list[SpecRecord]) -> str`: scans existing `DEC-NNN` IDs and allocates `DEC-{max+1:03d}`.
   - `collect_decisions(specs, *, status="active", scope_file=None, spec_id=None) -> list[DecisionEntry]`
   - `validate_decisions(specs) -> list[VerifyFinding]` (or typed validation tuples mapped in `verify.py`).
   - `add_decision_to_spec(...)` & `supersede_decision_in_specs(...)`: atomic frontmatter-only YAML update preserving the Markdown body.

2. **`src/spechatch/specs.py`:**
   - Add `decisions: list[DecisionRecord] = Field(default_factory=list)` to `SpecRecord`.
   - Parse `fm.get("decisions")` inside `discover_specs()`, appending any schema errors to `parse_errors`.

3. **`src/spechatch/mcp_server.py`:**
   - In `SpechatchMCPToolset.context()`, collect active decisions via `collect_decisions(specs, status="active")`.
   - When `spec_id` is passed, compute `matches_spec_scope` against that spec's `files` + `contracts` and sort matching decisions first.
   - Include `"active_decisions"` in the returned dict.

4. **`src/spechatch/verify.py`:**
   - Call decision integrity validation (`duplicate_decision_id`, `dangling_decision_supersedes` as `severity="error"`).
   - When `staged_files` are present, emit non-blocking `VerifyFinding(code="active_decision_scope", severity="warning", ...)` for each staged file matching an active decision's non-empty `scope`.

5. **`src/spechatch/cli.py`, `src/spechatch/completion.py`, `src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`:**
   - Add `spechatch decisions` subparser with `list`, `add`, and `supersede` subcommands.
   - Wire shell completion for `decisions` subcommands and spec IDs.
   - Document in `manpage.py`, regenerate `docs/cli-reference.md`, and add a concise section in `README.md`.

6. **`tests/test_decisions.py`:**
   - Unit + CLI + MCP + Verify tests covering `AC-1` through `AC-6`.
