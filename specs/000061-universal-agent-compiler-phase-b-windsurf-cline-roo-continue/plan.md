# 000061 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/settings.py` (+ `.env.example`, `README.md`)**
   - Add `agent_targets: str | None = None` (`SPECHATCH_AGENT_TARGETS`) to `SpechatchSettings` and `_OptionalSettingsFields`.
   - Keep `.env.example` and `README.md` in sync (verified by `tests/test_readme_docs.py`).
2. **`src/spechatch/agent_compiler.py`**
   - Add `gitignore_patterns: tuple[str, ...]` class attribute on `TargetAdapter` and all 5 existing adapters.
   - Implement `WindsurfAdapter`, `ClineAdapter`, `RooAdapter`, and `ContinueAdapter` and register them in `ADAPTER_REGISTRY` (9 total targets).
   - Add `resolve_compiler_targets(config, cwd, *, cli_targets=None, global_env=None) -> list[str]`.
   - Add `_ensure_gitignore_patterns(cwd, patterns)` (idempotent, preserves user lines).
   - Add `check_agent_compiler_drift(config, cwd, *, targets=None, global_env=None) -> list[str]` (runs `compile_and_sync_agents(..., dry_run=True)` and returns paths where `action != "unchanged"`).
3. **`src/spechatch/verify.py`**
   - In `verify_repository()`: when `config.agents.compiler.enabled` is `True` and `not config.agents.compiler.gitignore_targets`, call `check_agent_compiler_drift(config, cwd)` and emit `VerificationFinding(code="agent_compiler_drift", ...)` (`error` in `strict` mode, `warning` in `advisory` mode).
4. **`src/spechatch/cli.py` (+ `docs/cli-reference.md`)**
   - Add `check` subcommand under `spechatch agents` (`spechatch agents check [--targets ...]`).
   - Pass `global_env` into `compile_and_sync_agents()` so `SPECHATCH_AGENT_TARGETS` resolves cleanly from `~/.config/spechatch/.env` and `.spechatch/.env`.
   - Regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- **Environment Variable:** `SPECHATCH_AGENT_TARGETS` (comma-separated IDE target names, e.g. `cursor,claude,windsurf`).
- **No new external dependencies.**

## 3. Test Strategy

- `tests/test_agent_compiler.py`:
  - Test `windsurf`, `cline`, `roo`, `continue` adapters across all 4 scopes + skill index.
  - Test `spechatch agents check` + `verify_repository()` drift detection and recovery.
  - Test `gitignore_targets: true` `.gitignore` idempotency + `SPECHATCH_AGENT_TARGETS` precedence vs `gitignore_targets: false` team-wide compilation.
- `tests/test_readme_docs.py`: confirms `SPECHATCH_AGENT_TARGETS` is documented in `.env.example` & `README.md` and `docs/cli-reference.md` matches `cli.py`.
