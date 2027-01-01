"""Shared CLI helpers for spechatch subcommand modules (000149)."""

from __future__ import annotations

import argparse
import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from spechatch.agents import (
    AgentAssetStatus,
    SyncReport,
)
from spechatch.config_ops import (
    ConfigMutationResult,
)
from spechatch.i18n import resolve_locale
from spechatch.manpage import (
    COMMAND_DOCS,
)
from spechatch.settings import SpechatchSettings, get_settings, load_settings

LOCAL_COMMANDS: frozenset[str] = frozenset(
    {
        "agents",
        "ask",
        "attest",
        "board",
        "changelog",
        "ci",
        "clarify",
        "completion",
        "config",
        "constitute",
        "create",
        "decisions",
        "lessons",
        "retro",
        "revalidate",
        "doctor",
        "estimate",
        "git",
        "hatch",
        "init",
        "inspect",
        "install-hooks",
        "link",
        "man",
        "mcp",
        "new",
        "promote",
        "resolve",
        "roadmap",
        "rules",
        "sandbox",
        "search",
        "secret",
        "security",
        "setup",
        "skills",
        "status",
        "step",
        "test",
        "transition",
        "understand",
        "verify",
        "version",
    }
)

INCUBATOR_COMMANDS: frozenset[str] = frozenset(
    {
        "admin",
        "approve",
        "bootstrap",
        "claim",
        "context",
        "epic",
        "healthcheck",
        "incubator",
        "ping",
        "revise",
        "serve",
        "sync",
        "webhook",
    }
)


def _get_version() -> str:
    try:
        return version("spechatch")
    except PackageNotFoundError:
        return "0.1.0"


def _cli_spinner(*args: Any, **kwargs: Any) -> Any:
    """Resolve `cli_spinner` through the `spechatch.cli` facade so test monkeypatches apply."""
    import spechatch.cli as _cli_facade

    return _cli_facade.cli_spinner(*args, **kwargs)


def _resolve_config_path(cli_config: str | None, cwd: Path) -> Path:
    raw = Path(cli_config) if cli_config else get_settings().config
    return raw if raw.is_absolute() else cwd / raw


def _resolve_active_locale(
    args: argparse.Namespace,
    cwd: Path,
    *,
    project_locale: str | None = None,
    global_env: Path | None = None,
) -> str:
    cli_lang = getattr(args, "init_lang", None) or getattr(args, "lang", None)
    env_locale = load_settings(cwd=cwd, global_env=global_env).locale
    return resolve_locale(
        cli_lang=cli_lang,
        env_locale=env_locale,
        project_locale=project_locale,
    )


def _resolve_cli_remote(
    args: argparse.Namespace,
    settings: SpechatchSettings,
) -> tuple[bool, bool]:
    """Resolve `(use_remote, is_auto)` from `--remote`, `--local`, and `SPECHATCH_INCUBATOR_AUTO_SYNC`."""
    if getattr(args, "local_only", False):
        return False, False
    if getattr(args, "remote", False):
        return True, False
    if settings.incubator_auto_sync:
        return True, True
    return False, False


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


def _print_config_mutation(result: ConfigMutationResult, *, as_json: bool) -> None:
    if as_json:
        print(
            json.dumps(
                {
                    "path": str(result.path),
                    "key": result.key,
                    "previous": result.previous,
                    "current": result.current,
                    "changed": result.changed,
                    "dry_run": result.dry_run,
                },
                indent=2,
            )
        )
        return
    prefix = "[dry-run] " if result.dry_run else ""
    if not result.changed:
        print(f"{prefix}{result.key}: unchanged ({result.current!r})")
    else:
        print(f"{prefix}{result.key}: {result.previous!r} -> {result.current!r}")


def _add_list_sync_subparsers(
    parent: argparse.ArgumentParser, label: str
) -> argparse._SubParsersAction[argparse.ArgumentParser]:
    sub = parent.add_subparsers(dest="subcommand")
    cat_p = sub.add_parser("catalog", help=f"Browse available bundled {label} by tier.")
    cat_p.add_argument(
        "--tier",
        choices=("core", "methodology", "tooling", "custom"),
        default=None,
        help="Optional tier filter (core, methodology, tooling, or custom).",
    )
    add_p = sub.add_parser(
        "add", help=f"Enable one or more bundled {label} in spechatch.project.yml."
    )
    add_p.add_argument(
        "names", nargs="+", metavar="NAME", help="Skill or rule pack name(s) to enable."
    )
    add_p.add_argument(
        "--sync",
        action="store_true",
        help="Immediately render and sync the newly enabled files.",
    )
    add_p.add_argument(
        "--global",
        dest="install_global",
        action="store_true",
        help="Install bundled skill(s) into user-level global IDE skill directories (no spechatch.project.yml required).",
    )
    add_p.add_argument(
        "--ide",
        default="auto",
        metavar="CSV",
        help="Global IDE target(s) for --global: auto, all, or comma-separated antigravity,claude,cursor,codex (default: auto).",
    )
    add_p.add_argument(
        "--target-dir",
        dest="target_dir",
        default=None,
        metavar="PATH",
        help="Explicit destination directory override for --global skill installation.",
    )
    add_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing unmanaged files when using --global.",
    )
    add_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview planned global skill installations without writing files.",
    )
    rem_p = sub.add_parser(
        "remove", help=f"Disable one or more bundled {label} in spechatch.project.yml."
    )
    rem_p.add_argument(
        "names", nargs="+", metavar="NAME", help="Skill or rule pack name(s) to disable."
    )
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
    sync_p.add_argument(
        "--targets",
        default=None,
        help="Optional comma-separated IDE target override when agents.compiler.enabled is true (e.g. cursor,claude).",
    )
    return sub


class _GroupedCommandHelpFormatter(argparse.HelpFormatter):
    """Render top-level subcommands grouped into Local SDD vs. Incubator & Team sections."""

    def _format_action(self, action: argparse.Action) -> str:
        if not isinstance(action, argparse._SubParsersAction):
            return super()._format_action(action)

        subactions = list(action._get_subactions())
        local_items = sorted(
            (sa for sa in subactions if sa.dest in LOCAL_COMMANDS),
            key=lambda sa: sa.dest,
        )
        incubator_items = sorted(
            (sa for sa in subactions if sa.dest in INCUBATOR_COMMANDS),
            key=lambda sa: sa.dest,
        )
        other_items = sorted(
            (
                sa
                for sa in subactions
                if sa.dest not in LOCAL_COMMANDS and sa.dest not in INCUBATOR_COMMANDS
            ),
            key=lambda sa: sa.dest,
        )

        groups: list[tuple[str, list[argparse.Action]]] = []
        if local_items:
            groups.append(("Local SDD Commands:", local_items))
        if incubator_items:
            groups.append(("Incubator & Team Commands (optional):", incubator_items))
        if other_items:
            groups.append(("Other Commands:", other_items))

        parts: list[str] = []
        for idx, (heading, items) in enumerate(groups):
            if idx > 0:
                parts.append("\n")
            parts.append(f"{heading}\n")
            self._indent()
            for item in items:
                parts.append(super()._format_action(item))
            self._dedent()
        return "".join(parts)


def _attach_command_descriptions(parser: argparse.ArgumentParser) -> None:
    """Attach rich descriptions from COMMAND_DOCS to every top-level subparser for `--help`."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction) and isinstance(action.choices, dict):
            for cmd_name, sub_parser in action.choices.items():
                if isinstance(sub_parser, argparse.ArgumentParser) and cmd_name in COMMAND_DOCS:
                    if not sub_parser.description:
                        sub_parser.description = COMMAND_DOCS[cmd_name].description


def _sort_subparsers_alphabetically(parser: argparse.ArgumentParser) -> None:
    """Sort argparse subcommands alphabetically in both usage choices and help listings."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            if isinstance(action.choices, dict):
                sorted_choices = dict(sorted(action.choices.items(), key=lambda kv: kv[0]))
                action.choices = sorted_choices
                action._name_parser_map = sorted_choices
            action._choices_actions.sort(key=lambda item: item.dest)
            for sub in action.choices.values():
                if isinstance(sub, argparse.ArgumentParser):
                    _sort_subparsers_alphabetically(sub)
