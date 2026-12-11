# Plan — 000073: Standalone Decision Registry, Configurable Counters, Templates & Anti-Rot Verification

## Architecture & Module Changes

1. **`src/spechatch/config.py`**:
   - Add `decisions_dir: str = "specs/decisions"` to `PathsConfig` (with backward-compatible defaulting to `f"{specs_dir}/decisions"` when omitted).
   - Add `"decision": CounterConfig(counter="decision", prefix="DEC-", start=1, pad=4, step=1)` to `_default_counters()`.
   - Add `resolve_decision_counter()` and `decisions_path(cwd)` helpers on `ProjectConfig`.
2. **`src/spechatch/i18n.py` & `src/spechatch/templates.py` & `src/spechatch/inspect.py`**:
   - Add localized built-in `decision.md` template sections for all 5 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
   - Support `.spechatch/templates/decision.md` override and expose `decision` in `spechatch inspect`.
3. **`src/spechatch/decisions.py`**:
   - Extend `DecisionRecord` & `DecisionEntry` with `specs: list[str]`, `version: str | None`, `created: str | None`, `updated: str | None`, `authors: list[str]`, `source: Literal["standalone", "inline"]`, `file_path: str | None`, `body: str`.
   - Implement `discover_standalone_decisions(config, cwd)` and unified `collect_all_decisions(config, cwd, specs, ...)`.
   - Implement strict counter-format validator `validate_decision_id_format(dec_id, counter_cfg)` and `next_decision_id(entries, counter_cfg)`.
   - Implement `add_standalone_decision(...)`, `add_decision_to_spec(...)` (inline), `supersede_decision(...)` (unified standalone + inline), `deprecate_decision(...)` (unified standalone + inline), `find_matching_repo_files(scope_patterns, cwd)`, and `validate_decisions_integrity(entries, specs, config, cwd)` returning `(errors, warnings)` (including 0-match stale-scope warnings).
4. **`src/spechatch/verify.py`, `src/spechatch/doctor.py`, `src/spechatch/status_view.py`, `src/spechatch/mcp_server.py`**:
   - Wire unified `collect_all_decisions` + `validate_decisions_integrity` into `test` (`validator.py` if needed), `verify.py`, `doctor.py`, `status_view.py`, and `mcp_server.py` (`spechatch_context` only; 0 new tools).
5. **`src/spechatch/cli.py`, `src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`**:
   - Update `spechatch decisions add` (standalone default + positional `[SPEC_ID]` + `--specs` + `--inline` + `--version` + `--author`), add `decisions show` and `decisions deprecate`, update `decisions list` (`--spec` filter).
   - Regenerate `docs/cli-reference.md` and update `README.md`.
6. **`tests/test_decisions.py`**:
   - Update existing tests to 4-digit `DEC-0001` format and add comprehensive tests covering `AC-1` through `AC-6`.
