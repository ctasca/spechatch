"""Cross-platform `justfile` generator with collision-free `sh-*` spechatch recipes."""

from __future__ import annotations

from pathlib import Path

from spechatch.makefile_gen import MANAGED_BEGIN, MANAGED_END, detect_spechatch_runner


class JustfileGenError(Exception):
    """Raised on justfile generation conflicts, invalid paths, or malformed markers."""


def render_justfile_block(*, runner: str, include_incubator: bool = True) -> str:
    """Render a deterministic, cross-platform managed justfile block of `sh-*` recipes."""
    lines: list[str] = [
        MANAGED_BEGIN,
        "# Managed by `spechatch create justfile` — edit outside these markers freely.",
        'set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]',
        f'spechatch := "{runner}"',
        "",
        "# List all spechatch recipes",
        "sh-help:",
        "    @just --list",
        "",
        "# Generate spechatch.project.yml",
        "sh-init *args:",
        "    {{spechatch}} init {{args}}",
        "",
        "# Generate specs/constitution.md",
        "sh-constitute *args:",
        "    {{spechatch}} constitute {{args}}",
        "",
        "# Print secret-free onboarding summary",
        "sh-setup-summarize *args:",
        "    {{spechatch}} setup summarize {{args}}",
        "",
        '# Create a new spec (e.g. just sh-new spec "My Feature")',
        "sh-new kind title *args:",
        '    {{spechatch}} new {{kind}} "{{title}}" {{args}}',
        "",
        "# Discover brownfield surfaces and scaffold starter specs",
        "sh-hatch *args:",
        "    {{spechatch}} hatch {{args}}",
        "",
        "# Audit and resolve spec ambiguities",
        "sh-clarify id *args:",
        "    {{spechatch}} clarify {{id}} {{args}}",
        "",
        "# Inspect specs for template conformance",
        "sh-inspect *args:",
        "    {{spechatch}} inspect {{args}}",
        "",
        "# Promote a brainstorm or nice-to-have to spec/epic",
        "sh-promote id *args:",
        "    {{spechatch}} promote {{id}} {{args}}",
        "",
        "# Show morning cockpit, Kanban board (--board), or dependency graph (--graph)",
        "sh-status *args:",
        "    {{spechatch}} status {{args}}",
        "",
        "# Explain what shipped for a spec, epic, bugfix, or hotfix",
        "sh-understand id *args:",
        "    {{spechatch}} understand {{id}} {{args}}",
        "",
        '# Zero-LLM docs Q&A (e.g. just sh-ask "what does hatch do?")',
        "sh-ask question *args:",
        '    {{spechatch}} ask "{{question}}" {{args}}',
        "",
        "# Manage DEC-* architectural decisions",
        "sh-decisions *args:",
        "    {{spechatch}} decisions {{args}}",
        "",
        "# Validate spec frontmatter, links & clarify markers",
        "sh-test *args:",
        "    {{spechatch}} test {{args}}",
        "",
        "# Run configured test runners",
        "sh-test-run *args:",
        "    {{spechatch}} test run {{args}}",
        "",
        "# Verify specs, roadmap & drift",
        "sh-verify *args:",
        "    {{spechatch}} verify {{args}}",
        "",
        "# Audit config, specs, hooks, agents, tokens, secrets & DB",
        "sh-doctor *args:",
        "    {{spechatch}} doctor {{args}}",
        "",
        "# Run Layer 1 static SDD & IDE sandbox security audit",
        "sh-security *args:",
        "    {{spechatch}} security audit {{args}}",
        "",
        "# Run Layer 2 external security scanners (SARIF)",
        "sh-security-scan *args:",
        "    {{spechatch}} security scan {{args}}",
        "",
        "# Compile canonical sandbox: policies to IDE configs",
        "sh-sandbox *args:",
        "    {{spechatch}} sandbox compile {{args}}",
        "",
        "# Sync specs/ROADMAP.md",
        "sh-roadmap *args:",
        "    {{spechatch}} roadmap sync {{args}}",
        "",
        "# Check specs/ROADMAP.md for drift",
        "sh-roadmap-diff *args:",
        "    {{spechatch}} roadmap diff {{args}}",
        "",
        "# Summarize roadmap for engineering or stakeholders",
        "sh-roadmap-summarize *args:",
        "    {{spechatch}} roadmap summarize {{args}}",
        "",
        "# Generate Keep a Changelog output",
        "sh-changelog *args:",
        "    {{spechatch}} changelog {{args}}",
        "",
        "# Show current project version",
        "sh-version *args:",
        "    {{spechatch}} version show {{args}}",
        "",
        "# Bump project version (patch, minor, major)",
        "sh-version-bump part='patch' *args:",
        "    {{spechatch}} version bump {{part}} {{args}}",
        "",
        "# Generate CI PR spec summary",
        "sh-ci-summary *args:",
        "    {{spechatch}} ci summary {{args}}",
        "",
        "# Resolve duplicate spec IDs & ROADMAP conflicts",
        "sh-resolve *args:",
        "    {{spechatch}} resolve {{args}}",
        "",
        "# Report tasks.md progress",
        "sh-step id *args:",
        "    {{spechatch}} step {{id}} {{args}}",
        "",
        "# Sync bundled AI agent skills & rules",
        "sh-agents *args:",
        "    {{spechatch}} agents sync {{args}}",
        "",
        "# Inspect spechatch.project.yml",
        "sh-config *args:",
        "    {{spechatch}} config show {{args}}",
        "",
        "# Install .git/hooks/pre-commit verification shim",
        "sh-hooks *args:",
        "    {{spechatch}} install-hooks {{args}}",
        "",
        "# List stored spechatch secrets (masked)",
        "sh-secret-list *args:",
        "    {{spechatch}} secret list {{args}}",
        "",
        "# Scaffold a blueprint",
        "sh-blueprint name *args:",
        '    {{spechatch}} create blueprint "{{name}}" {{args}}',
        "",
        "# Start native MCP server (stdio)",
        "sh-mcp *args:",
        "    {{spechatch}} mcp {{args}}",
    ]

    if include_incubator:
        lines.extend(
            [
                "",
                "# Start FastAPI Incubator server",
                "sh-serve *args:",
                "    {{spechatch}} serve {{args}}",
                "",
                "# Healthcheck Incubator server & DB",
                "sh-ping *args:",
                "    {{spechatch}} ping {{args}}",
                "",
                "# Seed Incubator counters & ledger from specs/",
                "sh-bootstrap *args:",
                "    {{spechatch}} bootstrap {{args}}",
                "",
                "# Reconcile offline DRAFT-* specs with Incubator",
                "sh-sync *args:",
                "    {{spechatch}} sync {{args}}",
                "",
                "# Fetch project orientation context",
                "sh-context *args:",
                "    {{spechatch}} context {{args}}",
                "",
                "# Claim or release TTL lease",
                "sh-claim id *args:",
                "    {{spechatch}} claim {{id}} {{args}}",
                "",
                "# Record human approval",
                "sh-approve id phase *args:",
                "    {{spechatch}} approve {{id}} --phase {{phase}} {{args}}",
                "",
                "# Open living revision",
                "sh-revise id summary *args:",
                '    {{spechatch}} revise {{id}} --summary "{{summary}}" {{args}}',
                "",
                "# Show epic roll-up status",
                "sh-epic id *args:",
                "    {{spechatch}} epic status {{id}} {{args}}",
            ]
        )

    lines.extend(["", MANAGED_END, ""])
    return "\n".join(lines)


def create_justfile(
    cwd: Path,
    *,
    directory: str | None = None,
    output_path: str | None = None,
    runner: str | None = None,
    include_incubator: bool = True,
    append: bool = False,
    force: bool = False,
    dry_run: bool = False,
) -> tuple[Path, str, str]:
    """Create or update a cross-platform `justfile` with managed `sh-*` spechatch recipes.

    Returns `(target_path, action, content)` where `action` is `'created'`, `'overwritten'`,
    `'appended'`, `'updated'`, or `'unchanged'`.
    """
    base_dir = cwd.resolve()
    if directory is not None:
        dir_path = Path(directory)
        base_dir = dir_path.resolve() if dir_path.is_absolute() else (base_dir / dir_path).resolve()

    if output_path is not None:
        out = Path(output_path)
        target = out.resolve() if out.is_absolute() else (base_dir / out).resolve()
    else:
        existing_capital = base_dir / "Justfile"
        existing_lower = base_dir / "justfile"
        target = (
            existing_capital
            if (existing_capital.is_file() and not existing_lower.is_file())
            else existing_lower
        )

    effective_runner = (
        runner.strip() if runner and runner.strip() else detect_spechatch_runner(cwd.resolve())
    )
    block = render_justfile_block(runner=effective_runner, include_incubator=include_incubator)

    if target.exists():
        existing = target.read_text(encoding="utf-8")
        has_begin = MANAGED_BEGIN in existing
        has_end = MANAGED_END in existing
        if append or (has_begin and has_end and not force):
            if has_begin != has_end:
                raise JustfileGenError(
                    f"Malformed spechatch managed markers in {target}: "
                    f"expected both '{MANAGED_BEGIN}' and '{MANAGED_END}'."
                )
            if has_begin and has_end:
                begin_idx = existing.index(MANAGED_BEGIN)
                end_idx = existing.index(MANAGED_END)
                if end_idx < begin_idx:
                    raise JustfileGenError(
                        f"Malformed spechatch managed markers in {target}: end marker precedes begin marker."
                    )
                end_after = end_idx + len(MANAGED_END)
                if end_after < len(existing) and existing[end_after] == "\n":
                    end_after += 1
                updated = existing[:begin_idx] + block + existing[end_after:]
                if updated == existing:
                    return target, "unchanged", updated
                if not dry_run:
                    target.write_text(updated, encoding="utf-8", newline="\n")
                return target, "updated", updated

            separator = "" if not existing else ("\n" if existing.endswith("\n") else "\n\n")
            appended = existing + separator + block
            if not dry_run:
                target.write_text(appended, encoding="utf-8", newline="\n")
            return target, "appended", appended

        if not force:
            raise JustfileGenError(
                f"justfile already exists at {target}. Pass --append to add/update the managed "
                "spechatch block, or --force to overwrite."
            )

        if not dry_run:
            target.write_text(block, encoding="utf-8", newline="\n")
        return target, "overwritten", block

    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(block, encoding="utf-8", newline="\n")
    return target, "created", block
