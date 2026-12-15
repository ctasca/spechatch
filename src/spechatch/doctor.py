"""Single-command workspace diagnostics (`spechatch doctor`) for SDD repositories."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.agents import list_rules, list_skills
from spechatch.client import IncubatorClient, IncubatorClientError
from spechatch.completion import default_completion_path
from spechatch.config import ConfigError, ProjectConfig, load_project_config
from spechatch.decisions import (
    check_stale_decision_scopes,
    collect_decisions,
    validate_decisions_integrity,
)
from spechatch.hooks import MANAGED_GIT_HOOK_MARKER, HookError, resolve_git_dir
from spechatch.secrets import global_secrets_path, local_secrets_path
from spechatch.settings import SpechatchSettings, load_settings
from spechatch.specs import discover_specs
from spechatch.verify import VerifyError, verify_repository

CheckStatus = Literal["ok", "warn", "error"]


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


class DoctorCheck(BaseModel):
    """Result of a single diagnostic check."""

    name: str
    status: CheckStatus
    summary: str
    hint: str | None = None


class DoctorReport(BaseModel):
    """Aggregated diagnostic report produced by `run_doctor()`."""

    checks: list[DoctorCheck] = Field(default_factory=list)
    passed: bool = True
    error_count: int = 0
    warn_count: int = 0


def _check_config(config_path: Path) -> tuple[DoctorCheck, ProjectConfig | None]:
    if not config_path.is_file():
        return (
            DoctorCheck(
                name="config",
                status="error",
                summary=f"Missing {config_path.name}",
                hint="Run 'spechatch init --scan' to generate spechatch.project.yml.",
            ),
            None,
        )
    try:
        cfg = load_project_config(config_path)
    except ConfigError as exc:
        return (
            DoctorCheck(
                name="config",
                status="error",
                summary=f"Invalid {config_path.name}: {exc}",
                hint="Fix syntax/schema errors in spechatch.project.yml.",
            ),
            None,
        )
    return (
        DoctorCheck(
            name="config",
            status="ok",
            summary=(
                f"{config_path.name} valid "
                f"(project={cfg.project}, locale={cfg.locale}, mode={cfg.mode})"
            ),
        ),
        cfg,
    )


def _check_constitution(config: ProjectConfig, cwd: Path) -> DoctorCheck:
    raw_path = Path(config.paths.constitution_file)
    const_path = raw_path if raw_path.is_absolute() else cwd / raw_path
    if not const_path.is_file() or not const_path.read_text(encoding="utf-8").strip():
        return DoctorCheck(
            name="constitution",
            status="warn",
            summary=f"Missing or empty {config.paths.constitution_file}",
            hint="Run 'spechatch constitute --scan' to scaffold your project constitution.",
        )
    return DoctorCheck(
        name="constitution",
        status="ok",
        summary=f"Found {config.paths.constitution_file}",
    )


def _check_specs(config: ProjectConfig, cwd: Path) -> DoctorCheck:
    try:
        report = verify_repository(config, cwd, staged=False, run_linked=False, check_roadmap=True)
    except VerifyError as exc:
        return DoctorCheck(
            name="specs",
            status="error",
            summary=f"Spec verification failed: {exc}",
            hint="Inspect specs/ and run 'spechatch verify'.",
        )
    if report.passed:
        return DoctorCheck(
            name="specs",
            status="ok",
            summary=f"{report.specs_checked} spec(s) verified, 0 finding(s) (roadmap in sync)",
        )
    status: CheckStatus = "error" if config.mode == "strict" else "warn"
    return DoctorCheck(
        name="specs",
        status=status,
        summary=f"{report.specs_checked} spec(s) checked, {len(report.findings)} finding(s)",
        hint="Run 'spechatch verify' (and 'spechatch roadmap sync' if roadmap drifted).",
    )


def _check_git_hooks(cwd: Path) -> DoctorCheck:
    try:
        git_dir = resolve_git_dir(cwd)
    except HookError:
        return DoctorCheck(
            name="git-hooks",
            status="warn",
            summary="Not inside a Git repository (pre-commit hook skipped)",
            hint="Initialize Git and run 'spechatch install-hooks' to enable pre-commit checks.",
        )
    pre_commit = git_dir / "hooks" / "pre-commit"
    if not pre_commit.is_file():
        return DoctorCheck(
            name="git-hooks",
            status="warn",
            summary="Managed pre-commit hook is not installed",
            hint="Run 'spechatch install-hooks' to enable automatic staged verification.",
        )
    content = pre_commit.read_text(encoding="utf-8", errors="replace")
    if MANAGED_GIT_HOOK_MARKER in content:
        return DoctorCheck(
            name="git-hooks",
            status="ok",
            summary="Managed pre-commit hook installed",
        )
    return DoctorCheck(
        name="git-hooks",
        status="warn",
        summary="Custom unmanaged pre-commit hook present",
        hint="Ensure it invokes 'spechatch verify --staged' or run 'spechatch install-hooks --force'.",
    )


def _check_decisions(config: ProjectConfig, cwd: Path) -> DoctorCheck:
    specs, _ = discover_specs(config, cwd)
    all_decisions = collect_decisions(specs, status="all", config=config, cwd=cwd)
    active = [d for d in all_decisions if d.status == "active"]
    integrity_errors = validate_decisions_integrity(specs, config=config, cwd=cwd)
    if integrity_errors:
        return DoctorCheck(
            name="decisions",
            status="error",
            summary=f"{len(integrity_errors)} decision integrity error(s) across {len(all_decisions)} decision(s)",
            hint=integrity_errors[0][1],
        )
    stale_warnings = check_stale_decision_scopes(active, cwd)
    if stale_warnings:
        return DoctorCheck(
            name="decisions",
            status="warn",
            summary=(
                f"{len(active)} active / {len(all_decisions)} total decision(s); "
                f"{len(stale_warnings)} stale scope glob(s) match 0 files"
            ),
            hint=stale_warnings[0][1],
        )
    return DoctorCheck(
        name="decisions",
        status="ok",
        summary=f"{len(active)} active / {len(all_decisions)} total decision(s) healthy",
    )


def _check_agents(config: ProjectConfig, cwd: Path) -> DoctorCheck:
    statuses = list_skills(config, cwd) + list_rules(config, cwd)
    drifted = [s for s in statuses if s.status in ("drifted", "missing")]
    if drifted:
        return DoctorCheck(
            name="agents",
            status="warn",
            summary=f"{len(drifted)}/{len(statuses)} agent skill/rule file(s) missing or drifted",
            hint="Run 'spechatch agents sync' to synchronize managed skills and rules.",
        )
    return DoctorCheck(
        name="agents",
        status="ok",
        summary=f"{len(statuses)} agent skill/rule file(s) in sync",
    )


def _check_secrets(
    cwd: Path,
    *,
    global_env: Path | None,
    settings: SpechatchSettings,
) -> DoctorCheck:
    g_path = global_env or global_secrets_path()
    l_path = local_secrets_path(cwd)
    bad_perms: list[str] = []
    if os.name != "nt":
        for path in (g_path, l_path):
            if _safe_is_file(path):
                try:
                    mode = path.stat().st_mode & 0o777
                except OSError:
                    continue
                if mode & 0o077:
                    bad_perms.append(f"{path} ({oct(mode)})")

    author_state = settings.author or "unset"
    auto_sync_state = "on" if settings.incubator_auto_sync else "off"
    api_key_state = "configured" if settings.effective_api_key else "unset"
    summary = f"author={author_state}, auto_sync={auto_sync_state}, api_key={api_key_state}"

    if bad_perms:
        return DoctorCheck(
            name="secrets",
            status="warn",
            summary=f"Loose permissions on secret file(s): {', '.join(bad_perms)} ({summary})",
            hint="Run 'chmod 0600' on secret .env files.",
        )
    return DoctorCheck(
        name="secrets",
        status="ok",
        summary=summary,
    )


def _check_shell_docs(*, is_windows: bool = False) -> DoctorCheck:
    if is_windows:
        ps_installed = _safe_is_file(default_completion_path("powershell"))
        if ps_installed:
            return DoctorCheck(
                name="shell-docs",
                status="ok",
                summary="completions=powershell, man=n/a (Windows)",
            )
        return DoctorCheck(
            name="shell-docs",
            status="warn",
            summary="completions=none, man=n/a (Windows; use 'spechatch <cmd> --help')",
            hint="Optional ergonomics: spechatch completion powershell --install",
        )

    installed_completions = [
        shell for shell in ("zsh", "bash", "fish") if _safe_is_file(default_completion_path(shell))
    ]
    man_installed = _safe_is_file(Path.home() / ".local" / "share" / "man" / "man1" / "spechatch.1")

    parts: list[str] = []
    hints: list[str] = []
    if installed_completions:
        parts.append(f"completions={','.join(installed_completions)}")
    else:
        parts.append("completions=none")
        hints.append("spechatch completion zsh --install")

    if man_installed:
        parts.append("man=installed")
    else:
        parts.append("man=not-installed")
        hints.append("spechatch man --install")

    if not installed_completions or not man_installed:
        return DoctorCheck(
            name="shell-docs",
            status="warn",
            summary=", ".join(parts),
            hint="Optional ergonomics: " + " ; ".join(hints),
        )
    return DoctorCheck(
        name="shell-docs",
        status="ok",
        summary=", ".join(parts),
    )


def _check_windows_console(*, stdout_encoding: str | None) -> DoctorCheck:
    enc = stdout_encoding or getattr(sys.stdout, "encoding", None) or "utf-8"
    normalized = enc.lower().replace("-", "").replace("_", "")
    if "utf8" in normalized:
        return DoctorCheck(
            name="console",
            status="ok",
            summary=f"encoding={enc}",
        )
    return DoctorCheck(
        name="console",
        status="warn",
        summary=f"Non-UTF-8 Windows console encoding ({enc})",
        hint="Use Windows Terminal / PowerShell 7+ (pwsh) or set PYTHONUTF8=1 for full Unicode output.",
    )


def _check_incubator(
    settings: SpechatchSettings,
    *,
    timeout: float,
    secret_prefix: str | None = None,
) -> DoctorCheck:
    client = IncubatorClient(
        base_url=settings.url,
        api_key=settings.effective_api_key,
        timeout=timeout,
    )
    try:
        data = client.health()
    except IncubatorClientError as exc:
        return DoctorCheck(
            name="incubator",
            status="warn",
            summary=f"Unreachable at {settings.url} ({exc})",
            hint="Start the server with 'spechatch serve' or pass '--skip-remote' for offline checks.",
        )

    is_ok = data.get("status") == "ok" and data.get("db_status", "ok") == "ok"
    if not is_ok:
        return DoctorCheck(
            name="incubator",
            status="error",
            summary=(
                f"Degraded at {settings.url} "
                f"(db={data.get('db_status', 'error')}: {data.get('db_error') or 'probe failed'})"
            ),
            hint="Run 'spechatch ping --db' to diagnose database connectivity.",
        )

    base_summary = (
        f"Reachable at {settings.url} "
        f"(v{data.get('version', '?')}, http={data.get('http_latency_ms', 0):.1f}ms, "
        f"db={data.get('db_latency_ms', 0):.1f}ms)"
    )
    auth_enabled = bool(data.get("auth_enabled", False))
    if not auth_enabled:
        return DoctorCheck(
            name="incubator",
            status="ok",
            summary=base_summary,
        )

    key_var = f"SPECHATCH_{secret_prefix}_API_KEY" if secret_prefix else "SPECHATCH_API_KEY"
    if not settings.effective_api_key:
        return DoctorCheck(
            name="incubator",
            status="error",
            summary=f"{base_summary} — authentication required but no API key is configured",
            hint=(
                "Configure an Incubator API key with "
                f"'spechatch secret put API_KEY <shk_...> --global --shared' (or '{key_var}')."
            ),
        )

    try:
        principal = client.auth_me()
    except IncubatorClientError as exc:
        if exc.status_code == 401:
            return DoctorCheck(
                name="incubator",
                status="error",
                summary=f"{base_summary} — API key rejected (HTTP 401: Invalid API key)",
                hint=(
                    f"The active API key ({key_var} or SPECHATCH_API_KEY) is not valid for {settings.url}. "
                    "One Incubator serves all projects — reuse your working key via "
                    "'spechatch secret delete API_KEY --global && "
                    "spechatch secret put API_KEY <working_shk_key> --global --shared'."
                ),
            )
        return DoctorCheck(
            name="incubator",
            status="warn",
            summary=f"{base_summary} — auth check failed ({exc})",
            hint="Verify Incubator connectivity and credentials.",
        )

    username = str(principal.get("username") or "authenticated")
    return DoctorCheck(
        name="incubator",
        status="ok",
        summary=f"{base_summary}, auth={username}",
    )


def run_doctor(
    cwd: Path,
    *,
    config_path: Path | None = None,
    global_env: Path | None = None,
    skip_remote: bool = False,
    timeout: float = 5.0,
    strict: bool = False,
    is_windows: bool | None = None,
    stdout_encoding: str | None = None,
) -> DoctorReport:
    """Run all workspace diagnostic checks and return a structured `DoctorReport`."""
    resolved_cwd = cwd.resolve()
    windows = (os.name == "nt") if is_windows is None else is_windows
    settings = load_settings(cwd=resolved_cwd, global_env=global_env)
    effective_cfg_path = config_path or (
        settings.config if settings.config.is_absolute() else resolved_cwd / settings.config
    )

    checks: list[DoctorCheck] = []
    cfg_check, config = _check_config(effective_cfg_path)
    checks.append(cfg_check)

    if config is not None:
        checks.append(_check_constitution(config, resolved_cwd))
        checks.append(_check_specs(config, resolved_cwd))
        checks.append(_check_decisions(config, resolved_cwd))
        checks.append(_check_git_hooks(resolved_cwd))
        checks.append(_check_agents(config, resolved_cwd))
    else:
        checks.append(_check_git_hooks(resolved_cwd))

    checks.append(_check_secrets(resolved_cwd, global_env=global_env, settings=settings))
    checks.append(_check_shell_docs(is_windows=windows))
    if windows:
        checks.append(_check_windows_console(stdout_encoding=stdout_encoding))
    if not skip_remote:
        checks.append(
            _check_incubator(
                settings,
                timeout=timeout,
                secret_prefix=config.secret_prefix if config is not None else None,
            )
        )

    error_count = sum(1 for c in checks if c.status == "error")
    warn_count = sum(1 for c in checks if c.status == "warn")
    passed = error_count == 0 and (not strict or warn_count == 0)
    return DoctorReport(
        checks=checks,
        passed=passed,
        error_count=error_count,
        warn_count=warn_count,
    )
