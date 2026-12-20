# 000113 — Implementation Plan

## 1. Architecture Overview

Extend the local SpecHatch frontmatter schema and verification engine (`src/spechatch/specs.py`, `src/spechatch/verify.py`, `src/spechatch/cli.py`, `src/spechatch/mcp_server.py`) with zero new dependencies and zero new MCP tools:

1. **Opt-In Config & Frontmatter Model (`src/spechatch/config.py`, `src/spechatch/wizard.py`, `src/spechatch/specs.py`):**
   - Add `VerifyConfig(BaseModel)` (`live_spec_drift: bool = False`, `strict_scope: bool = False`) as `verify: VerifyConfig = Field(default_factory=VerifyConfig)` on `ProjectConfig` (automatically supported by `spechatch config set|get|show|validate`).
   - Add an opt-in interactive prompt in `spechatch setup` (`src/spechatch/wizard.py`, `default=False`) to enable `verify.live_spec_drift`.
   - Add `scope: list[str] = Field(default_factory=list)` to `SpecFrontmatter` (coerced with `_coerce_str_list`) and `scope: list[str] = field(default_factory=list)` to `SpecRecord`.
2. **Git Diff Inspection & Scope/Drift Detectors (`src/spechatch/verify.py`):**
   - Add `get_diff_files(cwd: Path, base: str) -> list[str]` running strictly three-dot merge-base `git diff --name-only --diff-filter=ACMRD <base>...HEAD` (accepting any user-supplied Git ref, raising `VerifyError` on invalid ref, never falling back to two-dot diff).
   - Define `IMPLEMENTATION_KINDS = frozenset({"spec", "bugfix", "hotfix"})` so `epic`, `brainstorm`, `nice-to-have`, `code-review`, and standalone `DEC-*` never trigger false-positive `living_spec_drift` or `spec_scope_creep` (an `epic` is evaluated only when explicitly targeted via `--spec E-XXXX`).
   - Extend `detect_spec_drift(...)` to check `spec.scope` on `complete` `IMPLEMENTATION_KINDS` specs using `scope_matches_path(spec.scope, changed_file, match_empty=False)` and emit `living_spec_drift`, suppressing files already covered by an active (`category == "active"`, `kind in IMPLEMENTATION_KINDS`) spec's `scope:`/`files:` and deduplicating against `spec_drift` on `(spec_id, path)`.
   - Add `detect_spec_scope_creep(config, specs, changed_files, *, spec_id=None, strict_scope=False) -> list[VerifyFinding]` with team-safe active-spec resolution (`--spec` override → touched active specs → union only if all active specs are scoped), excluding housekeeping paths (`specs/`, `tests/`, `docs/`, `.github/`, agent dirs, `Makefile`, `Justfile`, `Taskfile.yml`, `Dockerfile`, `.dockerignore`, manifests/lockfiles, `README.md`, `CHANGELOG.md`, `.gitignore`, `.env.example`).
   - Extend `verify_repository(...)` with `diff_base: str | None = None`, `spec_id: str | None = None`, and `strict_scope: bool = False`, combining `staged` and `diff_base` changed files cleanly into `VerifyReport.staged_files` (deduplicated).
3. **CLI & MCP Wiring (`src/spechatch/cli.py`, `src/spechatch/mcp_server.py`):**
   - Add `--diff BASE`, `--spec SPEC_ID`, and `--strict-scope` options to `spechatch verify` parser and `_cmd_verify`.
   - Add `diff_base: str | None = None`, `spec_id: str | None = None`, and `strict_scope: bool = False` to `spechatch_verify` MCP tool (preserving `11` full / `5` core tools and schema char budgets).
4. **Core Skill, Docs & Tests:**
   - Update `spechatch-driven-development` in `src/spechatch/agents.py` (and sync `.agents/skills/spechatch-driven-development/SKILL.md`) to document optional `scope:` globs, `verify.live_spec_drift`, and `spechatch verify --diff <base>` / `--strict-scope`.
   - Document `verify:` (`live_spec_drift`, `strict_scope`) in `docs/project-config-reference.md`, add `--diff` / `--spec` / `--strict-scope` examples in `src/spechatch/manpage.py`, and regenerate `docs/cli-reference.md` via `uv run spechatch man --markdown`.
   - Add comprehensive unit & CLI tests in `tests/test_verify_and_drift.py`, `tests/test_spec_frontmatter.py`, `tests/test_config_cli.py`, `tests/test_setup_wizard.py`, and `tests/test_mcp_server.py`.

## 2. Verification Strategy

- `tests/test_spec_frontmatter.py`: Validate `scope:` list parsing, normalization, and backward compatibility.
- `tests/test_verify_and_drift.py`: Cover `AC-1` (`living_spec_drift` with `--staged` and `--diff <base>`), `AC-2` (suppressed when spec/bugfix/hotfix is in diff), `AC-3` (`spec_scope_creep` warning vs `--strict-scope` error), `AC-4` (housekeeping exclusions), deduplication between `files:` and `scope:`, invalid `--diff` ref error, and zero-regression for unscoped specs (`AC-5`).
- `tests/test_mcp_server.py`: Verify `spechatch_verify(diff_base=..., strict_scope=...)` and confirm MCP tool count + schema character budgets stay green.
- Full `make check` (`ruff`, `mypy`, `pytest`) + `spechatch verify --staged`.
