"""Read-only, secret-free onboarding and setup summary for `spechatch setup summarize`."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from spechatch.agents import list_rules, list_skills
from spechatch.config import ProjectConfig, load_project_config
from spechatch.decisions import collect_decisions
from spechatch.hooks import MANAGED_GIT_HOOK_MARKER
from spechatch.scanner import scan_repository
from spechatch.settings import load_settings
from spechatch.specs import discover_specs
from spechatch.versioning import VersionError, detect_project_version
from spechatch.wizard import render_mcp_snippet


class AgentItemStatus(BaseModel):
    """Sync status for a single managed skill or rule."""

    name: str
    status: str


class SetupSummary(BaseModel):
    """Structured, strictly secret-free snapshot of a repository's SpecHatch setup."""

    project: str
    version: str | None = None
    initialized: bool = False
    config_path: str = "spechatch.project.yml"
    locale: str = "en-US"
    mode: str = "strict"
    constitution_file: str = "specs/constitution.md"
    constitution_present: bool = False
    detected_languages: list[str] = Field(default_factory=list)
    detected_frameworks: list[str] = Field(default_factory=list)
    detected_package_managers: list[str] = Field(default_factory=list)
    test_runners: dict[str, str] = Field(default_factory=dict)
    command_entrypoints: list[str] = Field(default_factory=list)
    agent_targets: list[str] = Field(default_factory=list)
    compiler_enabled: bool = False
    compiler_source_dir: str = ".spechatch/agents"
    compiler_gitignore_targets: bool = False
    skills: list[AgentItemStatus] = Field(default_factory=list)
    rules: list[AgentItemStatus] = Field(default_factory=list)
    git_hook_installed: bool = False
    specs_total: int = 0
    specs_active: int = 0
    specs_done: int = 0
    brownfield_candidates_count: int = 0
    active_decisions_count: int = 0
    incubator_configured: bool = False
    incubator_url_host: str | None = None
    incubator_auto_sync: bool = False
    api_key_configured: bool = False
    database_url_configured: bool = False
    mcp_profile: str = "full"
    mcp_snippet: str = ""


def sanitize_url_host(raw_url: str | None) -> str | None:
    """Strip credentials, paths, query, and fragments from a URL, leaving scheme://host[:port]."""
    if not raw_url or not raw_url.strip():
        return None
    parsed = urlsplit(raw_url.strip())
    if not parsed.scheme or not parsed.hostname:
        return None
    host = parsed.hostname
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port_part = f":{parsed.port}" if parsed.port is not None else ""
    return f"{parsed.scheme}://{host}{port_part}"


def _is_managed_git_hook_installed(cwd: Path) -> bool:
    hook_path = cwd / ".git" / "hooks" / "pre-commit"
    if not hook_path.is_file():
        return False
    try:
        content = hook_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return MANAGED_GIT_HOOK_MARKER in content


def _format_entrypoint_summaries(config: ProjectConfig) -> list[str]:
    items: list[str] = []
    for ep in config.commands.entrypoints:
        if ep.targets:
            targets_list = ", ".join(sorted(ep.targets.keys()))
            items.append(f"{ep.name} ({ep.file}): {targets_list}")
        else:
            items.append(f"{ep.name} ({ep.file})")
    return items


def collect_setup_summary(
    cwd: Path,
    *,
    config_path: Path | None = None,
    global_env: Path | None = None,
    mcp_profile: str = "full",
) -> SetupSummary:
    """Collect a strictly local, read-only, secret-free onboarding summary of `cwd`."""
    resolved_cwd = cwd.resolve()
    settings = load_settings(cwd=resolved_cwd, global_env=global_env)
    effective_cfg_path = config_path or (
        settings.config if settings.config.is_absolute() else resolved_cwd / settings.config
    )

    scan = scan_repository(resolved_cwd)
    try:
        project_version: str | None = detect_project_version(resolved_cwd).version
    except VersionError:
        project_version = None

    try:
        rel_cfg = effective_cfg_path.resolve().relative_to(resolved_cwd).as_posix()
    except ValueError:
        rel_cfg = effective_cfg_path.as_posix()

    raw_url = str(settings.url) if settings.url else None
    sanitized_host = sanitize_url_host(raw_url)
    api_key_set = bool(settings.api_key and settings.api_key.strip())
    db_url_set = bool(settings.database_url and settings.database_url.strip())
    incubator_configured = bool(sanitized_host or api_key_set or db_url_set)

    git_hook_installed = _is_managed_git_hook_installed(resolved_cwd)
    mcp_snippet = render_mcp_snippet(profile=mcp_profile)

    if not effective_cfg_path.is_file():
        return SetupSummary(
            project=scan.project_name,
            version=project_version,
            initialized=False,
            config_path=rel_cfg,
            detected_languages=list(scan.languages),
            detected_frameworks=list(scan.frameworks),
            detected_package_managers=list(scan.package_managers),
            test_runners={k: v.command for k, v in scan.detected_runners.items()},
            git_hook_installed=git_hook_installed,
            incubator_configured=incubator_configured,
            incubator_url_host=sanitized_host,
            incubator_auto_sync=bool(settings.incubator_auto_sync),
            api_key_configured=api_key_set,
            database_url_configured=db_url_set,
            mcp_profile=mcp_profile,
            mcp_snippet=mcp_snippet,
        )

    config = load_project_config(effective_cfg_path)
    constitution_present = (resolved_cwd / config.paths.constitution_file).is_file()

    skills = [
        AgentItemStatus(name=s.name, status=s.status) for s in list_skills(config, resolved_cwd)
    ]
    rules = [
        AgentItemStatus(name=r.name, status=r.status) for r in list_rules(config, resolved_cwd)
    ]

    specs, _ = discover_specs(config, resolved_cwd)
    done_statuses = {
        name for name, defn in config.statuses.definitions.items() if defn.category == "complete"
    }
    specs_done = sum(1 for sp in specs if sp.status in done_statuses)
    specs_active = len(specs) - specs_done

    brownfield_candidates_count = 0
    if len(specs) == 0:
        from spechatch.hatch import discover_brownfield_surfaces

        brownfield_candidates_count = len(
            discover_brownfield_surfaces(resolved_cwd, project_name=config.project).candidates
        )

    active_decisions = collect_decisions(specs, status="active", config=config, cwd=resolved_cwd)

    return SetupSummary(
        project=config.project,
        version=project_version,
        initialized=True,
        config_path=rel_cfg,
        locale=config.locale,
        mode=config.mode,
        constitution_file=config.paths.constitution_file,
        constitution_present=constitution_present,
        detected_languages=list(scan.languages),
        detected_frameworks=list(scan.frameworks),
        detected_package_managers=list(scan.package_managers),
        test_runners={k: v.command for k, v in config.tests.runners.items()},
        command_entrypoints=_format_entrypoint_summaries(config),
        agent_targets=list(config.agents.targets),
        compiler_enabled=config.agents.compiler.enabled,
        compiler_source_dir=config.agents.compiler.source_dir,
        compiler_gitignore_targets=config.agents.compiler.gitignore_targets,
        skills=skills,
        rules=rules,
        git_hook_installed=git_hook_installed,
        specs_total=len(specs),
        specs_active=specs_active,
        specs_done=specs_done,
        brownfield_candidates_count=brownfield_candidates_count,
        active_decisions_count=len(active_decisions),
        incubator_configured=incubator_configured,
        incubator_url_host=sanitized_host,
        incubator_auto_sync=bool(settings.incubator_auto_sync),
        api_key_configured=api_key_set,
        database_url_configured=db_url_set,
        mcp_profile=mcp_profile,
        mcp_snippet=mcp_snippet,
    )


def render_setup_summary_text(summary: SetupSummary) -> str:
    """Render a clean terminal text onboarding summary."""
    ver_part = f" v{summary.version}" if summary.version else ""
    lines: list[str] = [
        f"SpecHatch Setup Summary — {summary.project}{ver_part}",
        "=" * (26 + len(summary.project) + len(ver_part)),
    ]

    if not summary.initialized:
        lines.append(f"Status:        NOT INITIALIZED (missing {summary.config_path})")
        lines.append(f"Languages:     {', '.join(summary.detected_languages) or 'none detected'}")
        lines.append(f"Frameworks:    {', '.join(summary.detected_frameworks) or 'none detected'}")
        lines.append(
            f"Pkg Managers:  {', '.join(summary.detected_package_managers) or 'none detected'}"
        )
        lines.append("")
        lines.append("Run 'spechatch setup wizard' to initialize this repository.")
        return "\n".join(lines) + "\n"

    lines.append(
        f"Config:        {summary.config_path} (mode={summary.mode}, locale={summary.locale})"
    )
    lines.append(
        f"Constitution:  {summary.constitution_file} "
        f"({'present' if summary.constitution_present else 'missing'})"
    )
    lines.append(
        f"Stack:         languages={', '.join(summary.detected_languages) or 'none'} | "
        f"frameworks={', '.join(summary.detected_frameworks) or 'none'} | "
        f"pkg={', '.join(summary.detected_package_managers) or 'none'}"
    )
    runners_str = (
        ", ".join(f"{k} (`{v}`)" for k, v in summary.test_runners.items())
        if summary.test_runners
        else "none configured"
    )
    lines.append(f"Test Runners:  {runners_str}")
    lines.append(f"Entrypoints:   {'; '.join(summary.command_entrypoints) or 'none configured'}")
    compiler_str = (
        f"enabled (source={summary.compiler_source_dir}, gitignore_targets={summary.compiler_gitignore_targets})"
        if summary.compiler_enabled
        else "disabled"
    )
    lines.append(
        f"AI Targets:    {', '.join(summary.agent_targets) or 'none'} | Compiler: {compiler_str}"
    )
    synced_skills = sum(1 for s in summary.skills if s.status == "synced")
    synced_rules = sum(1 for r in summary.rules if r.status == "synced")
    lines.append(
        f"Agent Packs:   skills={synced_skills}/{len(summary.skills)} synced | "
        f"rules={synced_rules}/{len(summary.rules)} synced"
    )
    lines.append(
        f"Git Hooks:     {'installed (managed pre-commit)' if summary.git_hook_installed else 'not installed'}"
    )
    lines.append(
        f"Specs & ADRs:  {summary.specs_total} specs ({summary.specs_done} done, "
        f"{summary.specs_active} active) | {summary.active_decisions_count} active decision(s)"
    )
    if summary.specs_total == 0 and summary.brownfield_candidates_count > 0:
        lines.append(
            f"Brownfield:    {summary.brownfield_candidates_count} candidate module(s) detected — "
            "run 'spechatch hatch --dry-run' or 'spechatch hatch -i' to bootstrap starter specs"
        )
    inc_str = (
        f"configured (host={summary.incubator_url_host or 'unset'}, "
        f"auto_sync={summary.incubator_auto_sync}, "
        f"api_key={'set' if summary.api_key_configured else 'unset'}, "
        f"database_url={'set' if summary.database_url_configured else 'unset'})"
        if summary.incubator_configured
        else "local-only (not configured)"
    )
    lines.append(f"Incubator:     {inc_str}")
    lines.append("")
    lines.append(f"MCP Config (profile={summary.mcp_profile}):")
    for snippet_line in summary.mcp_snippet.splitlines():
        lines.append(f"  {snippet_line}")
    return "\n".join(lines) + "\n"


def render_setup_summary_markdown(summary: SetupSummary) -> str:
    """Render a shareable Markdown onboarding summary."""
    ver_part = f" (`v{summary.version}`)" if summary.version else ""
    lines: list[str] = [f"# SpecHatch Setup Summary — `{summary.project}`{ver_part}", ""]

    if not summary.initialized:
        lines.append(
            f"> **Not initialized:** `{summary.config_path}` was not found. "
            "Run `spechatch setup wizard` to initialize this repository."
        )
        lines.append("")
        lines.append("## Detected Stack")
        lines.append(f"- **Languages:** {', '.join(summary.detected_languages) or 'none detected'}")
        lines.append(
            f"- **Frameworks:** {', '.join(summary.detected_frameworks) or 'none detected'}"
        )
        lines.append(
            f"- **Package Managers:** {', '.join(summary.detected_package_managers) or 'none detected'}"
        )
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            "| Setting | Value |",
            "| :--- | :--- |",
            f"| **Config** | `{summary.config_path}` (`mode={summary.mode}`, `locale={summary.locale}`) |",
            f"| **Constitution** | `{summary.constitution_file}` ({'present' if summary.constitution_present else 'missing'}) |",
            f"| **Detected Stack** | {', '.join(summary.detected_languages) or 'none'} / {', '.join(summary.detected_frameworks) or 'none'} |",
            f"| **Test Runners** | {', '.join(f'`{k}`' for k in summary.test_runners) or 'none'} |",
            f"| **Canonical Commands** | {'; '.join(summary.command_entrypoints) or 'none'} |",
            f"| **AI IDE Targets** | {', '.join(f'`{t}`' for t in summary.agent_targets) or 'none'} |",
            f"| **Universal Compiler** | {'enabled (`' + summary.compiler_source_dir + '`)' if summary.compiler_enabled else 'disabled'} |",
            f"| **Git Pre-Commit Hook** | {'installed' if summary.git_hook_installed else 'not installed'} |",
            f"| **Specs / Active Decisions** | {summary.specs_total} specs ({summary.specs_done} done, {summary.specs_active} active) · {summary.active_decisions_count} active decision(s) |",
            *(
                [
                    f"| **Brownfield Candidates** | {summary.brownfield_candidates_count} module(s) — run `spechatch hatch --dry-run` or `spechatch hatch -i` |"
                ]
                if summary.specs_total == 0 and summary.brownfield_candidates_count > 0
                else []
            ),
            f"| **Incubator** | {'configured (`' + (summary.incubator_url_host or 'unset') + '`, auto_sync=`' + str(summary.incubator_auto_sync).lower() + '`, api_key=`' + ('set' if summary.api_key_configured else 'unset') + '`, db=`' + ('set' if summary.database_url_configured else 'unset') + '`)' if summary.incubator_configured else 'local-only'} |",
            "",
            f"## MCP Configuration (`--profile {summary.mcp_profile}`)",
            "",
            "```json",
            summary.mcp_snippet,
            "```",
        ]
    )
    return "\n".join(lines) + "\n"


def render_setup_summary_json(summary: SetupSummary) -> str:
    """Render machine-readable JSON setup summary."""
    return json.dumps(summary.model_dump(mode="json"), indent=2) + "\n"
