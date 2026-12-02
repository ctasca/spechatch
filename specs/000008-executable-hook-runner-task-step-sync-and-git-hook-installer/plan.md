# 000008 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/config.py`**:
  - Add `kinds: list[str] | None = None` to `HookCommand`.
  - Simplify `HooksConfig` to `before_spec` (`before-spec`) and `after_spec` (`after-spec`).
- **`src/spechatch/hooks.py`** *(new)*:
  - `HookEvent = Literal["before-spec", "after-spec"]`
  - `HookPayload(BaseModel)`, `HookResult(BaseModel)`, `HookError(Exception)`.
  - `run_hooks(config, cwd, event, payload, *, timeout=30.0) -> list[HookResult]`: filters by `hook.kinds`, skips built-in placeholders, executes custom commands with JSON `stdin`, raises `HookError` on `before-spec` failure/timeout.
  - `install_git_hooks(cwd, *, force=False)` & `uninstall_git_hooks(cwd)` with `.git` worktree resolution and `# managed-by: spechatch` guard.
- **`src/spechatch/cli.py`**:
  - Wire `before-spec` and `after-spec` hooks + `--no-hooks` into `_cmd_new`.
  - Add `spechatch step <spec_id> [--remote]` and `spechatch install-hooks [--force] [--uninstall]`.

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies.
- Managed Git hook marker: `# managed-by: spechatch` in `.git/hooks/pre-commit`.

## 3. Test Strategy

- `tests/test_hooks_and_step.py`:
  - `spechatch init` emits simplified `hooks:` (`before-spec`, `after-spec` only).
  - Custom `before-spec` / `after-spec` hooks with and without `kinds:` filter receive JSON `HookPayload` on `stdin`.
  - Failing `before-spec` hook aborts `spechatch new` without creating files; `--no-hooks` bypasses it.
  - `spechatch step <spec_id>` reports `tasks_done/tasks_total` and upserts to incubator when `--remote` is passed.
  - `spechatch install-hooks` creates `0755` managed hook, is idempotent, refuses unmanaged overwrite without `--force`, supports worktree `.git` files, and uninstalls cleanly with `--uninstall`.
