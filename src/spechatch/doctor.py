"""Single-command workspace diagnostics (`spechatch doctor`) for SDD repositories."""

from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable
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
from spechatch.sandbox import SandboxError, compile_sandbox_policies
from spechatch.secrets import global_secrets_path, local_secrets_path
from spechatch.settings import SpechatchSettings, load_settings
from spechatch.specs import discover_specs, parse_frontmatter
from spechatch.verify import VerifyError, verify_repository
from spechatch.version_check import check_for_update

DEFAULT_TOKEN_BUDGET: int = 4000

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


class TokenBreakdownItem(BaseModel):
    """Estimated static context token footprint for a single workspace layer."""

    layer: str
    count: int = 0
    chars: int = 0
    est_tokens: int = 0
    note: str = ""


class TokenBudgetReport(BaseModel):
    """Deterministic static per-session AI context token footprint report."""

    items: list[TokenBreakdownItem] = Field(default_factory=list)
    always_on_tokens: int = 0
    mcp_profile: str = "full"
    mcp_tokens: int = 0
    total_session_tokens: int = 0
    core_mcp_tokens: int | None = None
    full_mcp_tokens: int | None = None
    budget_limit: int = DEFAULT_TOKEN_BUDGET
    exceeded: bool = False


class DoctorReport(BaseModel):
    """Aggregated diagnostic report produced by `run_doctor()`."""

    checks: list[DoctorCheck] = Field(default_factory=list)
    passed: bool = True
    error_count: int = 0
    warn_count: int = 0
    token_budget: TokenBudgetReport | None = None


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


def _check_sandbox(
    config: ProjectConfig,
    cwd: Path,
    *,
    platform_name: str | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> DoctorCheck:
    """Check OS sandbox runtime prerequisites and drift against compiled IDE sandbox configs."""
    if not config.sandbox.enabled:
        return DoctorCheck(
            name="sandbox",
            status="ok",
            summary="Sandbox policy compilation is opt-in (disabled).",
        )

    if not config.sandbox.targets:
        return DoctorCheck(
            name="sandbox",
            status="warn",
            summary="Sandbox is enabled but `sandbox.targets` is empty.",
            hint="Add IDE targets via 'spechatch config add sandbox.targets claude-code cursor jetbrains'.",
        )

    plat = (platform_name or sys.platform).lower()
    os_note = ""
    os_warn: str | None = None
    os_hint: str | None = None

    if plat == "darwin":
        if which_fn("sandbox-exec") is None:
            os_warn = "macOS `sandbox-exec` binary not found on PATH"
            os_hint = "Ensure standard macOS `/usr/bin/sandbox-exec` is available on PATH."
        else:
            os_note = "macOS sandbox-exec ready"
    elif plat.startswith("linux"):
        missing_bins = [b for b in ("bwrap", "socat") if which_fn(b) is None]
        if missing_bins:
            os_warn = f"Linux OS sandbox prerequisite(s) missing: {', '.join(missing_bins)}"
            os_hint = "Install Bubblewrap and socat (e.g. 'sudo apt-get install bubblewrap socat')."
        else:
            os_note = "Linux bwrap+socat ready"
    elif plat in ("win32", "nt", "cygwin", "msys"):
        os_note = "Windows (uses AppContainer / WSL2 for OS sandboxing)"
    else:
        os_note = f"platform={plat}"

    try:
        report = compile_sandbox_policies(config, cwd, check_only=True)
    except SandboxError as exc:
        return DoctorCheck(
            name="sandbox",
            status="error",
            summary=f"Sandbox config check failed: {exc}",
            hint="Fix the malformed IDE sandbox file or run 'spechatch sandbox compile'.",
        )

    targets_label = ", ".join(report.targets)
    if report.drift_count > 0:
        return DoctorCheck(
            name="sandbox",
            status="warn",
            summary=f"{report.drift_count} sandbox file(s) drifted for target(s): {targets_label}.",
            hint="Run 'spechatch sandbox compile' to sync IDE sandbox configs.",
        )

    if os_warn is not None:
        return DoctorCheck(
            name="sandbox",
            status="warn",
            summary=f"Sandbox configs synced ({targets_label}), but {os_warn}.",
            hint=os_hint,
        )

    return DoctorCheck(
        name="sandbox",
        status="ok",
        summary=f"{len(report.files)} sandbox file(s) in sync ({targets_label}; {os_note}).",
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


def _check_incubator_with_version(
    settings: SpechatchSettings,
    *,
    timeout: float,
    secret_prefix: str | None = None,
) -> tuple[DoctorCheck, str | None]:
    client = IncubatorClient(
        base_url=settings.url,
        api_key=settings.effective_api_key,
        timeout=timeout,
    )
    try:
        data = client.health()
    except IncubatorClientError as exc:
        return (
            DoctorCheck(
                name="incubator",
                status="warn",
                summary=f"Unreachable at {settings.url} ({exc})",
                hint="Start the server with 'spechatch serve' or pass '--skip-remote' for offline checks.",
            ),
            None,
        )

    raw_ver = data.get("version")
    server_version = str(raw_ver) if isinstance(raw_ver, str) and raw_ver.strip() else None

    is_ok = data.get("status") == "ok" and data.get("db_status", "ok") == "ok"
    if not is_ok:
        return (
            DoctorCheck(
                name="incubator",
                status="error",
                summary=(
                    f"Degraded at {settings.url} "
                    f"(db={data.get('db_status', 'error')}: {data.get('db_error') or 'probe failed'})"
                ),
                hint="Run 'spechatch ping --db' to diagnose database connectivity.",
            ),
            server_version,
        )

    base_summary = (
        f"Reachable at {settings.url} "
        f"(v{data.get('version', '?')}, http={data.get('http_latency_ms', 0):.1f}ms, "
        f"db={data.get('db_latency_ms', 0):.1f}ms)"
    )
    auth_enabled = bool(data.get("auth_enabled", False))
    if not auth_enabled:
        return (
            DoctorCheck(
                name="incubator",
                status="ok",
                summary=base_summary,
            ),
            server_version,
        )

    key_var = f"SPECHATCH_{secret_prefix}_API_KEY" if secret_prefix else "SPECHATCH_API_KEY"
    if not settings.effective_api_key:
        return (
            DoctorCheck(
                name="incubator",
                status="error",
                summary=f"{base_summary} — authentication required but no API key is configured",
                hint=(
                    "Configure an Incubator API key with "
                    f"'spechatch secret put API_KEY <shk_...> --global --shared' (or '{key_var}')."
                ),
            ),
            server_version,
        )

    try:
        principal = client.auth_me()
    except IncubatorClientError as exc:
        if exc.status_code == 401:
            return (
                DoctorCheck(
                    name="incubator",
                    status="error",
                    summary=f"{base_summary} — API key rejected (HTTP 401: Invalid API key)",
                    hint=(
                        f"The active API key ({key_var} or SPECHATCH_API_KEY) is not valid for {settings.url}. "
                        "One Incubator serves all projects — reuse your working key via "
                        "'spechatch secret delete API_KEY --global && "
                        "spechatch secret put API_KEY <working_shk_key> --global --shared'."
                    ),
                ),
                server_version,
            )
        return (
            DoctorCheck(
                name="incubator",
                status="warn",
                summary=f"{base_summary} — auth check failed ({exc})",
                hint="Verify Incubator connectivity and credentials.",
            ),
            server_version,
        )

    username = str(principal.get("username") or "authenticated")
    return (
        DoctorCheck(
            name="incubator",
            status="ok",
            summary=f"{base_summary}, auth={username}",
        ),
        server_version,
    )


def _check_incubator(
    settings: SpechatchSettings,
    *,
    timeout: float,
    secret_prefix: str | None = None,
) -> DoctorCheck:
    check, _server_version = _check_incubator_with_version(
        settings,
        timeout=timeout,
        secret_prefix=secret_prefix,
    )
    return check


def _check_version(
    settings: SpechatchSettings,
    *,
    skip_remote: bool,
    timeout: float,
    incubator_version: str | None = None,
) -> DoctorCheck:
    res = check_for_update(
        allow_network=not skip_remote,
        timeout=min(timeout, 2.0),
        no_update_check=settings.no_update_check,
        incubator_version=incubator_version,
    )
    notes: list[str] = []
    hints: list[str] = []
    if res.update_available and res.latest:
        notes.append(f"v{res.latest} available on PyPI")
        if res.upgrade_hint:
            hints.append(res.upgrade_hint)
    if res.incubator_skew and res.incubator_version:
        notes.append(f"Incubator is v{res.incubator_version}")
        if res.incubator_hint:
            hints.append(res.incubator_hint)

    if notes:
        return DoctorCheck(
            name="version",
            status="warn",
            summary=f"spechatch v{res.current} ({res.install_method}) — {'; '.join(notes)}",
            hint=" ".join(hints) if hints else None,
        )

    detail: str = res.install_method
    if res.latest:
        detail = f"{res.install_method}, up to date"
    elif skip_remote or settings.no_update_check:
        detail = f"{res.install_method}, remote check skipped"
    return DoctorCheck(
        name="version",
        status="ok",
        summary=f"spechatch v{res.current} ({detail})",
    )


def _estimate_tokens(chars: int) -> int:
    """Estimate token count deterministically (~4 chars per token, zero external deps)."""
    if chars <= 0:
        return 0
    return max(1, round(chars / 4))


def _measure_mcp_profile_chars(
    cwd: Path,
    profile: Literal["full", "core"],
) -> tuple[int, int] | None:
    """Return `(tool_count, serialized_schema_chars)` for an MCP profile, or `None` if unavailable."""
    try:
        from spechatch.mcp_server import MCPServerError, create_mcp_server

        server = create_mcp_server(cwd, profile=profile)
        tools = server._tool_manager.list_tools()  # type: ignore[attr-defined]
        payload = [
            {
                "name": getattr(tool, "name", ""),
                "description": getattr(tool, "description", ""),
                "parameters": getattr(tool, "parameters", {}),
            }
            for tool in tools
        ]
        return len(tools), len(json.dumps(payload))
    except (ImportError, MCPServerError, Exception):
        return None


def compute_token_budget(
    cwd: Path,
    *,
    config: ProjectConfig | None,
    settings: SpechatchSettings,
    budget_limit: int = DEFAULT_TOKEN_BUDGET,
) -> TokenBudgetReport:
    """Compute the deterministic static per-session token footprint for `cwd`."""
    items: list[TokenBreakdownItem] = []

    # 1. Always-on rules (.agents/rules/*.md)
    rules_dir = cwd / ".agents" / "rules"
    rule_count = 0
    rule_chars = 0
    if rules_dir.is_dir():
        for rule_file in sorted(rules_dir.glob("*.md")):
            if not _safe_is_file(rule_file):
                continue
            text = rule_file.read_text(encoding="utf-8", errors="replace")
            fm, _ = parse_frontmatter(text)
            trigger = str(fm.get("trigger", "always_on")).strip().lower() if fm else "always_on"
            if trigger in ("manual", "glob", "model_decision"):
                continue
            rule_count += 1
            rule_chars += len(text)
    rule_tokens = _estimate_tokens(rule_chars)
    items.append(
        TokenBreakdownItem(
            layer="Always-on rules (.agents/rules/*.md)",
            count=rule_count,
            chars=rule_chars,
            est_tokens=rule_tokens,
        )
    )

    # 2. Skill frontmatter summaries (.agents/skills/*/SKILL.md) — bodies load on demand
    skills_dir = cwd / ".agents" / "skills"
    skill_count = 0
    skill_chars = 0
    if skills_dir.is_dir():
        for skill_file in sorted(skills_dir.glob("*/SKILL.md")):
            if not _safe_is_file(skill_file):
                continue
            text = skill_file.read_text(encoding="utf-8", errors="replace")
            end_idx = text.find("\n---\n", 4)
            header = (
                text[: end_idx + 5] if text.startswith("---\n") and end_idx != -1 else text[:200]
            )
            skill_count += 1
            skill_chars += len(header)
    skill_tokens = _estimate_tokens(skill_chars)
    items.append(
        TokenBreakdownItem(
            layer="Skill frontmatter (.agents/skills/*/SKILL.md)",
            count=skill_count,
            chars=skill_chars,
            est_tokens=skill_tokens,
            note="bodies load on demand",
        )
    )

    # 3. Global active architectural decisions (DEC-* without scope globs)
    global_dec_count = 0
    global_dec_chars = 0
    if config is not None:
        specs, _ = discover_specs(config, cwd)
        active_decisions = collect_decisions(specs, status="active", config=config, cwd=cwd)
        for dec in active_decisions:
            if not dec.scope:
                global_dec_count += 1
                global_dec_chars += len(dec.id) + len(dec.choice) + len(dec.reason or "")
                global_dec_chars += sum(len(r) for r in dec.rejected)
    global_dec_tokens = _estimate_tokens(global_dec_chars)
    items.append(
        TokenBreakdownItem(
            layer="Global active decisions (DEC-* without scope)",
            count=global_dec_count,
            chars=global_dec_chars,
            est_tokens=global_dec_tokens,
            note="scoped decisions load only on matching files",
        )
    )

    # 4. MCP server tool schemas (active profile + core/full comparison)
    active_profile: Literal["full", "core"] = settings.mcp_profile
    full_metrics = _measure_mcp_profile_chars(cwd, "full")
    core_metrics = _measure_mcp_profile_chars(cwd, "core")
    full_tokens = _estimate_tokens(full_metrics[1]) if full_metrics is not None else None
    core_tokens = _estimate_tokens(core_metrics[1]) if core_metrics is not None else None

    active_metrics = core_metrics if active_profile == "core" else full_metrics
    if active_metrics is not None:
        mcp_tool_count, mcp_chars = active_metrics
        mcp_tokens = _estimate_tokens(mcp_chars)
        mcp_note = f"profile={active_profile} (cached after turn 1)"
    else:
        mcp_tool_count, mcp_chars, mcp_tokens = 0, 0, 0
        mcp_note = "mcp extra not installed"

    items.append(
        TokenBreakdownItem(
            layer=f"MCP tool schemas ({active_profile} profile)",
            count=mcp_tool_count,
            chars=mcp_chars,
            est_tokens=mcp_tokens,
            note=mcp_note,
        )
    )

    always_on_tokens = rule_tokens + skill_tokens + global_dec_tokens
    total_session_tokens = always_on_tokens + mcp_tokens
    exceeded = always_on_tokens > budget_limit

    return TokenBudgetReport(
        items=items,
        always_on_tokens=always_on_tokens,
        mcp_profile=active_profile,
        mcp_tokens=mcp_tokens,
        total_session_tokens=total_session_tokens,
        core_mcp_tokens=core_tokens,
        full_mcp_tokens=full_tokens,
        budget_limit=budget_limit,
        exceeded=exceeded,
    )


def _check_tokens(budget: TokenBudgetReport) -> DoctorCheck:
    summary = (
        f"always_on=~{budget.always_on_tokens:,} tok (budget {budget.budget_limit:,}), "
        f"mcp({budget.mcp_profile})=~{budget.mcp_tokens:,} tok, "
        f"total=~{budget.total_session_tokens:,} tok/session"
    )
    if budget.exceeded:
        return DoctorCheck(
            name="tokens",
            status="warn",
            summary=f"Always-on context exceeds budget ({summary})",
            hint=(
                "Trim or glob-scope always-on rules in .agents/rules/, convert procedural rules to "
                "on-demand skills, or switch to SPECHATCH_MCP_PROFILE=core."
            ),
        )
    return DoctorCheck(
        name="tokens",
        status="ok",
        summary=summary,
    )


def render_token_budget_table(budget: TokenBudgetReport) -> str:
    """Render a concise, human-readable static token footprint table."""
    lines: list[str] = [
        "",
        "Static AI Context Token Footprint (fixed per session, not per spec; ~4 chars/token):",
        f"  {'Layer':<48} {'Items':>5}  {'Chars':>7}  {'Est. Tokens':>11}",
        f"  {'-' * 48} {'-' * 5}  {'-' * 7}  {'-' * 11}",
    ]
    for item in budget.items:
        note_part = f"  ({item.note})" if item.note else ""
        lines.append(
            f"  {item.layer:<48} {item.count:>5}  {item.chars:>7,}  "
            f"~{item.est_tokens:>9,}{note_part}"
        )
    lines.append(f"  {'-' * 48} {'-' * 5}  {'-' * 7}  {'-' * 11}")
    lines.append(
        f"  {'Always-on workspace subtotal':<48} {'':>5}  {'':>7}  "
        f"~{budget.always_on_tokens:>9,}  (budget: {budget.budget_limit:,})"
    )
    lines.append(
        f"  {'Total static session prefix':<48} {'':>5}  {'':>7}  "
        f"~{budget.total_session_tokens:>9,}"
    )
    if (
        budget.full_mcp_tokens is not None
        and budget.core_mcp_tokens is not None
        and budget.full_mcp_tokens > budget.core_mcp_tokens
    ):
        saved = budget.full_mcp_tokens - budget.core_mcp_tokens
        pct = round((saved / budget.full_mcp_tokens) * 100)
        lines.append(
            f"  Tip: --profile core uses ~{budget.core_mcp_tokens:,} MCP tokens vs "
            f"~{budget.full_mcp_tokens:,} for full (~{pct}% less MCP schema overhead)."
        )
    return "\n".join(lines)


def run_doctor(
    cwd: Path,
    *,
    config_path: Path | None = None,
    global_env: Path | None = None,
    skip_remote: bool = False,
    timeout: float = 5.0,
    strict: bool = False,
    include_tokens: bool = False,
    token_budget: int = DEFAULT_TOKEN_BUDGET,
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
        checks.append(_check_sandbox(config, resolved_cwd))
    else:
        checks.append(_check_git_hooks(resolved_cwd))

    checks.append(_check_secrets(resolved_cwd, global_env=global_env, settings=settings))
    checks.append(_check_shell_docs(is_windows=windows))
    if windows:
        checks.append(_check_windows_console(stdout_encoding=stdout_encoding))
    incubator_version: str | None = None
    if not skip_remote:
        inc_check, incubator_version = _check_incubator_with_version(
            settings,
            timeout=timeout,
            secret_prefix=config.secret_prefix if config is not None else None,
        )
        checks.append(inc_check)

    checks.append(
        _check_version(
            settings,
            skip_remote=skip_remote,
            timeout=timeout,
            incubator_version=incubator_version,
        )
    )

    budget_report: TokenBudgetReport | None = None
    if include_tokens:
        budget_report = compute_token_budget(
            resolved_cwd,
            config=config,
            settings=settings,
            budget_limit=token_budget,
        )
        checks.append(_check_tokens(budget_report))

    error_count = sum(1 for c in checks if c.status == "error")
    warn_count = sum(1 for c in checks if c.status == "warn")
    passed = error_count == 0 and (not strict or warn_count == 0)
    return DoctorReport(
        checks=checks,
        passed=passed,
        error_count=error_count,
        warn_count=warn_count,
        token_budget=budget_report,
    )
