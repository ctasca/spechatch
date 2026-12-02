"""Executable lifecycle hook runner (`before-spec`, `after-spec`) and Git pre-commit installer."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from spechatch.config import HookCommand, ProjectConfig

HookEvent = Literal["before-spec", "after-spec"]

MANAGED_GIT_HOOK_MARKER = "# managed-by: spechatch"

_PRE_COMMIT_TEMPLATE = """#!/usr/bin/env sh
# managed-by: spechatch
set -e

if command -v uv >/dev/null 2>&1 && [ -f "pyproject.toml" ]; then
  exec uv run spechatch verify --staged
elif command -v spechatch >/dev/null 2>&1; then
  exec spechatch verify --staged
else
  echo "spechatch: CLI not found on PATH (skipping pre-commit check)" >&2
  exit 0
fi
"""


class HookError(Exception):
    """Raised when a blocking lifecycle hook fails or times out, or Git hook install fails."""


class HookPayload(BaseModel):
    """Structured JSON payload passed to lifecycle hooks on stdin."""

    event: HookEvent
    project: str
    kind: str
    spec_id: str | None = None
    title: str | None = None
    status: str | None = None
    tasks_done: int = 0
    tasks_total: int = 0
    cwd: str


class HookResult(BaseModel):
    """Execution result for a single configured hook command."""

    command: str
    skipped: bool = False
    reason: str | None = None
    returncode: int = 0
    stdout: str = ""
    stderr: str = ""


def _hooks_for_event(config: ProjectConfig, event: HookEvent) -> list[HookCommand]:
    if event == "before-spec":
        return list(config.hooks.before_spec)
    return list(config.hooks.after_spec)


def _matches_kind(hook: HookCommand, kind: str) -> bool:
    if not hook.kinds:
        return True
    return kind in hook.kinds


def run_hooks(
    config: ProjectConfig,
    cwd: Path,
    event: HookEvent,
    payload: HookPayload,
    *,
    timeout: float = 30.0,
) -> list[HookResult]:
    """Execute matching hooks for `event` in order.

    - Hooks with a `kinds` filter only execute when `payload.kind` is in `hook.kinds`.
    - Non-zero exits or timeouts on `before-spec` raise `HookError` to abort spec creation.
    """
    results: list[HookResult] = []
    payload_json = payload.model_dump_json()

    for hook in _hooks_for_event(config, event):
        cmd = hook.command.strip()
        if not cmd:
            continue
        if not _matches_kind(hook, payload.kind):
            results.append(
                HookResult(
                    command=cmd,
                    skipped=True,
                    reason=f"kind '{payload.kind}' not in {hook.kinds}",
                )
            )
            continue

        env = dict(os.environ)
        env["SPECHATCH_HOOK_EVENT"] = event
        env["SPECHATCH_PROJECT"] = payload.project
        env["SPECHATCH_SPEC_KIND"] = payload.kind
        if payload.spec_id:
            env["SPECHATCH_SPEC_ID"] = payload.spec_id

        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                input=payload_json,
                text=True,
                capture_output=True,
                cwd=cwd,
                env=env,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise HookError(
                f"Hook '{cmd}' timed out after {timeout:.0f}s during '{event}'."
            ) from exc

        res = HookResult(
            command=cmd,
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
        results.append(res)

        if proc.returncode != 0 and event.startswith("before-"):
            detail = (proc.stderr or proc.stdout).strip()
            suffix = f": {detail}" if detail else ""
            raise HookError(
                f"Hook '{cmd}' failed (exit {proc.returncode}) during '{event}'{suffix}"
            )

    return results


def resolve_git_dir(cwd: Path) -> Path:
    """Resolve the `.git` directory for a repository or Git worktree."""
    dot_git = cwd / ".git"
    if dot_git.is_dir():
        return dot_git
    if dot_git.is_file():
        content = dot_git.read_text(encoding="utf-8").strip()
        if content.startswith("gitdir:"):
            raw_target = content[len("gitdir:") :].strip()
            target = Path(raw_target)
            if not target.is_absolute():
                target = (cwd / target).resolve()
            if target.is_dir():
                return target
    raise HookError(f"Not a Git repository: '{cwd}' does not contain a valid .git directory.")


def install_git_hooks(cwd: Path, *, force: bool = False) -> tuple[Path, str]:
    """Install the managed `# managed-by: spechatch` pre-commit hook (`0755`)."""
    git_dir = resolve_git_dir(cwd)
    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_path = hooks_dir / "pre-commit"

    if hook_path.exists():
        existing = hook_path.read_text(encoding="utf-8")
        if MANAGED_GIT_HOOK_MARKER not in existing and not force:
            raise HookError(
                f"Existing unmanaged pre-commit hook at {hook_path}. Pass --force to overwrite it."
            )
        if existing == _PRE_COMMIT_TEMPLATE:
            _make_executable(hook_path)
            return hook_path, "unchanged"

    hook_path.write_text(_PRE_COMMIT_TEMPLATE, encoding="utf-8")
    _make_executable(hook_path)
    return hook_path, "installed"


def uninstall_git_hooks(cwd: Path) -> tuple[Path, str]:
    """Remove the managed `# managed-by: spechatch` pre-commit hook if present."""
    git_dir = resolve_git_dir(cwd)
    hook_path = git_dir / "hooks" / "pre-commit"
    if not hook_path.exists():
        return hook_path, "not_found"

    existing = hook_path.read_text(encoding="utf-8")
    if MANAGED_GIT_HOOK_MARKER not in existing:
        raise HookError(
            f"Refusing to remove unmanaged pre-commit hook at {hook_path} "
            f"(missing '{MANAGED_GIT_HOOK_MARKER}')."
        )
    hook_path.unlink()
    return hook_path, "removed"


def _make_executable(path: Path) -> None:
    try:
        current = path.stat().st_mode
        path.chmod(current | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH | 0o755)
    except OSError:
        pass
