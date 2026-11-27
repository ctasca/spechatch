"""Command-line interface for spechatch."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from spechatch.agents import (
    AgentAssetStatus,
    AgentSyncError,
    SyncReport,
    list_rules,
    list_skills,
    sync_rules,
    sync_skills,
)
from spechatch.config import (
    ConfigError,
    default_project_config,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.constitution import render_constitution_markdown
from spechatch.scanner import build_config_from_scan, scan_repository
from spechatch.settings import get_settings


def _get_version() -> str:
    try:
        return version("spechatch")
    except PackageNotFoundError:
        return "0.1.0"


def _resolve_config_path(cli_config: str | None, cwd: Path) -> Path:
    raw = Path(cli_config) if cli_config else get_settings().config
    return raw if raw.is_absolute() else cwd / raw


def _print_sync_report(report: SyncReport, cwd: Path, *, dry_run: bool) -> None:
    prefix = "[dry-run] " if dry_run else ""
    if not report.items:
        print(f"{prefix}No files targeted.")
        return
    for item in report.items:
        try:
            rel = item.path.relative_to(cwd)
        except ValueError:
            rel = item.path
        print(f"{prefix}{item.action:18s} {rel}")
        if item.diff:
            print(item.diff, end="" if item.diff.endswith("\n") else "\n")


def _print_asset_statuses(statuses: list[AgentAssetStatus], cwd: Path) -> None:
    if not statuses:
        print("No configured items.")
        return
    for item in statuses:
        try:
            rel = item.path.relative_to(cwd)
        except ValueError:
            rel = item.path
        print(f"[{item.kind:5s}] {item.status:10s} {item.name} ({rel})")


def _cmd_init(args: argparse.Namespace, cwd: Path) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    if config_path.exists() and not args.force:
        print(
            f"Error: {config_path} already exists. Pass --force to overwrite.",
            file=sys.stderr,
        )
        return 1

    if args.scan:
        scan = scan_repository(cwd)
        config = build_config_from_scan(scan, project_override=args.project)
    else:
        project_name = args.project.strip() if args.project else (cwd.resolve().name or "project")
        config = default_project_config(project=project_name)

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(render_project_config_yaml(config), encoding="utf-8")

    print(f"Created {config_path}")
    print("Next steps:")
    print(f"  1. Review and customize {config_path}")
    print(
        "  2. Run 'spechatch constitute' (or 'spechatch constitute --scan') to create your constitution"
    )
    return 0


def _cmd_constitute(args: argparse.Namespace, cwd: Path) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    raw_const_path = Path(config.paths.constitution_file)
    const_path = raw_const_path if raw_const_path.is_absolute() else cwd / raw_const_path

    if const_path.exists() and not args.force:
        print(
            f"Error: {const_path} already exists. Pass --force to overwrite.",
            file=sys.stderr,
        )
        return 1

    scan = scan_repository(cwd) if args.scan else None
    content = render_constitution_markdown(config, scan=scan)

    const_path.parent.mkdir(parents=True, exist_ok=True)
    const_path.write_text(content, encoding="utf-8")
    print(f"Created {const_path}")
    return 0


def _cmd_agent_group(
    group: str,
    args: argparse.Namespace,
    cwd: Path,
) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    action = args.subcommand
    try:
        if action == "list":
            statuses: list[AgentAssetStatus] = []
            if group in ("skills", "agents"):
                statuses.extend(list_skills(config, cwd))
            if group in ("rules", "agents"):
                statuses.extend(list_rules(config, cwd))
            _print_asset_statuses(statuses, cwd)
            return 0

        if action == "sync":
            combined = SyncReport()
            if group in ("skills", "agents"):
                combined.items.extend(
                    sync_skills(
                        config,
                        cwd,
                        dry_run=args.dry_run,
                        show_diff=args.diff,
                        force=args.force,
                    ).items
                )
            if group in ("rules", "agents"):
                combined.items.extend(
                    sync_rules(
                        config,
                        cwd,
                        dry_run=args.dry_run,
                        show_diff=args.diff,
                        force=args.force,
                    ).items
                )
            _print_sync_report(combined, cwd, dry_run=args.dry_run or args.diff)
            return 0
    except AgentSyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Error: specify 'list' or 'sync' after 'spechatch {group}'.", file=sys.stderr)
    return 1


def _add_list_sync_subparsers(parent: argparse.ArgumentParser, label: str) -> None:
    sub = parent.add_subparsers(dest="subcommand")
    sub.add_parser("list", help=f"Show sync status for configured {label}.")
    sync_p = sub.add_parser("sync", help=f"Render and sync configured {label}.")
    sync_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned actions without modifying any files.",
    )
    sync_p.add_argument(
        "--diff",
        action="store_true",
        help="Show unified diffs without modifying any files.",
    )
    sync_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing unmanaged files.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spechatch",
        description="Spec-Driven Development incubator CLI.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_get_version()}",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to spechatch.project.yml (overrides SPECHATCH_CONFIG).",
    )

    subparsers = parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser(
        "init",
        help="Generate spechatch.project.yml for this repository.",
    )
    init_parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan the repository to pre-populate project metadata, runners, and entrypoints.",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing spechatch.project.yml.",
    )
    init_parser.add_argument(
        "--project",
        default=None,
        help="Explicit project slug (defaults to scanned name or directory name).",
    )

    const_parser = subparsers.add_parser(
        "constitute",
        help="Generate starter constitution.md at paths.constitution_file from spechatch.project.yml.",
    )
    const_parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan the repository to pre-populate tech stack details in constitution.md.",
    )
    const_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing constitution file.",
    )

    skills_parser = subparsers.add_parser(
        "skills",
        help="List or sync bundled SDD agent skills.",
    )
    _add_list_sync_subparsers(skills_parser, "skills")

    rules_parser = subparsers.add_parser(
        "rules",
        help="List or sync bundled rule packs, command entrypoints, and Cursor mirrors.",
    )
    _add_list_sync_subparsers(rules_parser, "rules")

    agents_parser = subparsers.add_parser(
        "agents",
        help="List or sync both skills and rules together.",
    )
    _add_list_sync_subparsers(agents_parser, "skills and rules")

    return parser


def run_cli(argv: Sequence[str] | None = None, *, cwd: Path | None = None) -> int:
    """Execute the spechatch CLI and return an exit status code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    work_dir = (cwd or Path.cwd()).resolve()

    if args.command == "init":
        return _cmd_init(args, work_dir)
    if args.command == "constitute":
        return _cmd_constitute(args, work_dir)
    if args.command in ("skills", "rules", "agents"):
        return _cmd_agent_group(args.command, args, work_dir)

    parser.print_help()
    return 0


def main() -> None:
    """Console script entrypoint."""
    raise SystemExit(run_cli())
