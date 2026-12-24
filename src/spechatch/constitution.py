"""Starter constitution.md renderer for `spechatch constitute`."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from spechatch.config import ProjectConfig
from spechatch.i18n import normalize_locale, t
from spechatch.scanner import RepoScanResult


class ConstitutionError(Exception):
    """Raised when a custom constitution template cannot be loaded."""


def render_constitution_markdown(
    config: ProjectConfig,
    scan: RepoScanResult | None = None,
    *,
    cwd: Path | None = None,
    template_path: str | None = None,
    locale: str | None = None,
) -> str:
    """Render a starter Phase 0 constitution.md grounded in config, scan, and optional template."""
    active_locale = normalize_locale(locale if locale is not None else config.locale)
    tbd = t("constitution.tbd", active_locale)

    languages = ", ".join(scan.languages) if scan and scan.languages else tbd
    frameworks = ", ".join(scan.frameworks) if scan and scan.frameworks else tbd
    pkg_managers = ", ".join(scan.package_managers) if scan and scan.package_managers else tbd

    custom_raw: str | None = None
    if template_path is not None:
        tpl_file = Path(template_path)
        if not tpl_file.is_absolute() and cwd is not None:
            tpl_file = (cwd / tpl_file).resolve()
        if not tpl_file.is_file():
            raise ConstitutionError(f"Constitution template not found: {tpl_file}")
        custom_raw = tpl_file.read_text(encoding="utf-8")
    elif cwd is not None:
        local_override = (cwd / config.paths.templates_dir / "constitution.md").resolve()
        if local_override.is_file():
            custom_raw = local_override.read_text(encoding="utf-8")

    if custom_raw is not None:
        replacements = {
            "{{project}}": config.project,
            "{{languages}}": languages,
            "{{frameworks}}": frameworks,
            "{{package_managers}}": pkg_managers,
            "{{mode}}": config.mode,
            "{{specs_dir}}": config.paths.specs_dir,
            "{{decisions_dir}}": config.resolved_decisions_dir(),
            "{{lessons_dir}}": config.resolved_lessons_dir(),
            "{{roadmap_file}}": config.paths.roadmap_file,
            "{{constitution_file}}": config.paths.constitution_file,
            "{{test_required_kinds}}": ", ".join(f"`{k}`" for k in config.tests.required),
            "{{date}}": date.today().isoformat(),
        }
        rendered = custom_raw
        for token, value in replacements.items():
            rendered = rendered.replace(token, value)
        return rendered

    header = t(
        "constitution.header",
        active_locale,
        project=config.project,
        languages=languages,
        frameworks=frameworks,
        package_managers=pkg_managers,
    )
    lines: list[str] = header.splitlines()
    lines.append("")

    if config.commands.entrypoints:
        for ep in config.commands.entrypoints:
            strict_note = (
                t("constitution.strict_note", active_locale) if config.commands.strict else ""
            )
            lines.append(f"### `{ep.name}` (`{ep.file}`){strict_note}")
            lines.append("")
            if ep.targets:
                for target_name, target_cfg in ep.targets.items():
                    cmd = ep.invoke.replace("{target}", target_name)
                    desc = f" — {target_cfg.description}" if target_cfg.description else ""
                    confirm = (
                        t("constitution.requires_confirmation", active_locale)
                        if target_cfg.require_confirmation
                        else ""
                    )
                    lines.append(f"- `{cmd}`{desc}{confirm}")
            else:
                lines.append(t("constitution.invoke_via", active_locale, invoke=ep.invoke))
            lines.append("")
    else:
        lines.append(t("constitution.no_entrypoints", active_locale))
        lines.append("")

    if config.tests.runners:
        lines.append(t("constitution.test_runners_heading", active_locale))
        lines.append("")
        for runner_name, runner_cfg in config.tests.runners.items():
            lines.append(f"- **{runner_name}:** `{runner_cfg.command}`")
        lines.append("")

    if config.sandbox.enabled or config.security.scanners:
        lines.append("### Active Security & Sandbox Configuration")
        lines.append("")
        if config.sandbox.enabled:
            targets_str = (
                ", ".join(f"`{tgt}`" for tgt in config.sandbox.targets)
                if config.sandbox.targets
                else "`auto`"
            )
            lines.append(
                f"- **Sandbox Policy:** enabled (`network.mode: {config.sandbox.network.mode}`, "
                f"targets: {targets_str}) — compile via `spechatch sandbox compile`"
            )
        if config.security.scanners:
            scanners_str = ", ".join(f"`{s}`" for s in config.security.scanners)
            lines.append(
                f"- **Security Scanners (Layer 2):** {scanners_str} "
                f"(fail_on: `{config.security.fail_on}`) — run via `spechatch security scan`"
            )
        lines.append("")

    governance = t(
        "constitution.governance",
        active_locale,
        mode=config.mode,
        specs_dir=config.paths.specs_dir,
        decisions_dir=config.resolved_decisions_dir(),
        lessons_dir=config.resolved_lessons_dir(),
        roadmap_file=config.paths.roadmap_file,
        constitution_file=config.paths.constitution_file,
        test_required_kinds=", ".join(f"`{k}`" for k in config.tests.required),
    )
    lines.extend(governance.splitlines())
    lines.append("")

    return "\n".join(lines)
