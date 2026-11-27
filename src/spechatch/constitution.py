"""Starter constitution.md renderer for `spechatch constitute`."""

from __future__ import annotations

from spechatch.config import ProjectConfig
from spechatch.scanner import RepoScanResult


def render_constitution_markdown(
    config: ProjectConfig,
    scan: RepoScanResult | None = None,
) -> str:
    """Render a starter Phase 0 constitution.md grounded in config and optional scan."""
    languages = ", ".join(scan.languages) if scan and scan.languages else "TBD"
    frameworks = ", ".join(scan.frameworks) if scan and scan.frameworks else "TBD"
    pkg_managers = ", ".join(scan.package_managers) if scan and scan.package_managers else "TBD"

    lines: list[str] = [
        f"# {config.project} — Project Constitution",
        "",
        "<!-- managed-by: spechatch (starter template; edit freely for your project) -->",
        "",
        "> **Phase 0 Guardrails:** This document defines the persistent engineering principles,",
        "> technology constraints, security rules, and quality gates that govern all human and AI",
        "> agent work in this repository.",
        "",
        "## 1. Purpose & SDD Principles",
        "",
        "- **Specification as Source of Truth:** Define intent (`specification.md`), architecture",
        "  (`plan.md`), and atomic tasks (`tasks.md`) before writing implementation code.",
        "- **Eliminate the Ambiguity Tax:** Resolve edge cases, empty states, and error handling",
        "  during clarification before moving to implementation.",
        "- **Human Orchestration:** AI agents draft and execute bounded tasks; humans review and",
        "  approve phase checkpoints.",
        "- **Living Specifications:** Post-merge behavioral changes start by revising the spec first.",
        "",
        "## 2. Technology Stack & Tooling",
        "",
        f"- **Languages:** {languages}",
        f"- **Frameworks / Libraries:** {frameworks}",
        f"- **Package Managers:** {pkg_managers}",
        "",
        "## 3. Architecture & Coding Standards",
        "",
        "- Keep modules focused, strongly typed, and covered by automated tests.",
        "- Prefer explicit contracts and schemas over ad-hoc dictionaries or untyped payloads.",
        "- Keep changes scoped to the active spec; avoid unrelated refactors in feature PRs.",
        "",
        "## 4. Security & Configuration Guardrails",
        "",
        "- Never hardcode secrets, tokens, or credentials in source code or spec files.",
        "- Read runtime environment variables through typed configuration settings rather than",
        "  scattered raw environment lookups.",
        "- Validate all external inputs at system boundaries.",
        "",
        "## 5. Canonical Commands & Quality Gates",
        "",
    ]

    if config.commands.entrypoints:
        for ep in config.commands.entrypoints:
            strict_note = " (strict: always use this entrypoint)" if config.commands.strict else ""
            lines.append(f"### `{ep.name}` (`{ep.file}`){strict_note}")
            lines.append("")
            if ep.targets:
                for target_name, target_cfg in ep.targets.items():
                    cmd = ep.invoke.replace("{target}", target_name)
                    desc = f" — {target_cfg.description}" if target_cfg.description else ""
                    confirm = (
                        " *(requires user confirmation)*" if target_cfg.require_confirmation else ""
                    )
                    lines.append(f"- `{cmd}`{desc}{confirm}")
            else:
                lines.append(f"- Invoke via `{ep.invoke}`")
            lines.append("")
    else:
        lines.append(
            "- Configure canonical commands under `commands.entrypoints` in `spechatch.project.yml`."
        )
        lines.append("")

    if config.tests.runners:
        lines.append("### Configured Test Runners")
        lines.append("")
        for runner_name, runner_cfg in config.tests.runners.items():
            lines.append(f"- **{runner_name}:** `{runner_cfg.command}`")
        lines.append("")

    lines.extend(
        [
            "## 6. Spec & Branching Governance",
            "",
            f"- **Enforcement Mode:** `{config.mode}`",
            f"- **Specs Directory:** `{config.paths.specs_dir}`",
            f"- **Roadmap File:** `{config.paths.roadmap_file}`",
            f"- **Constitution File:** `{config.paths.constitution_file}`",
            f"- **Test-Required Kinds:** {', '.join(f'`{k}`' for k in config.tests.required)}",
            "",
        ]
    )

    return "\n".join(lines)
