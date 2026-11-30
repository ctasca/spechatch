"""Dynamic Unix roff/troff man page generator and viewer for spechatch."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from spechatch.settings import SpechatchSettings


class ManPageError(Exception):
    """Raised when a requested man page cannot be rendered or installed."""


_ENV_DESCRIPTIONS: dict[str, str] = {
    "url": "Base URL of the optional spechatch Incubator server.",
    "config": "Path to spechatch.project.yml (overridden by --config).",
    "locale": "Default BCP 47 locale for generated templates and roadmap (en-US, es-ES, it-IT, fr-FR, de-DE).",
    "author": "Default author handle auto-populated into frontmatter authors: by spechatch new.",
    "incubator_auto_sync": "Set true so MCP tools automatically sync with the Incubator when remote is omitted.",
    "api_key": "Bearer API key (shk_...) for authenticating against the Incubator.",
    "api_token": "Legacy alias for SPECHATCH_API_KEY.",
    "database_url": "SQLAlchemy/Neon PostgreSQL connection URL (server/operator only).",
    "table_prefix": "Table prefix applied to Incubator SQLModel and Alembic tables (server/operator only).",
    "auth_enabled": "Set true to enforce Bearer API keys, RBAC, and human-only approvals (server/operator only).",
    "admin_username": "Headless bootstrap superuser username (server/operator only).",
    "admin_password": "Headless bootstrap superuser password (server/operator only).",
    "bootstrap_api_key": "Optional deterministic initial shk_... API key for headless bootstrap.",
}


def _roff_escape(text: str) -> str:
    """Escape backslashes, hyphens, and leading roff macro characters."""
    escaped = text.replace("\\", "\\\\").replace("-", "\\-")
    safe_lines: list[str] = []
    for line in escaped.splitlines():
        if line.startswith((".", "'")):
            safe_lines.append(f"\\&{line}")
        else:
            safe_lines.append(line)
    return "\n".join(safe_lines)


def _get_subparsers_action(parser: argparse.ArgumentParser) -> argparse._SubParsersAction | None:  # type: ignore[type-arg]
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action
    return None


def _get_subcommand_help_map(parser: argparse.ArgumentParser) -> dict[str, str]:
    sub = _get_subparsers_action(parser)
    if sub is None:
        return {}
    return {item.dest: (item.help or "") for item in sub._choices_actions}


def _format_action_spec(action: argparse.Action) -> str:
    if action.option_strings:
        flags = ", ".join(action.option_strings)
        if action.nargs != 0 and not isinstance(
            action,
            (
                argparse._StoreTrueAction,
                argparse._StoreFalseAction,
                argparse._HelpAction,
                argparse._VersionAction,
            ),
        ):
            meta = action.metavar or action.dest.upper()
            if isinstance(meta, tuple):
                meta = " ".join(meta)
            return f"{flags} {meta}"
        return flags
    meta = action.metavar or action.dest
    if isinstance(meta, tuple):
        meta = " ".join(meta)
    return str(meta)


def _render_actions_section(actions: list[argparse.Action]) -> list[str]:
    lines: list[str] = []
    for action in actions:
        if isinstance(action, argparse._SubParsersAction):
            continue
        if action.help == argparse.SUPPRESS:
            continue
        spec = _roff_escape(_format_action_spec(action))
        help_text = _roff_escape(action.help or "")
        lines.append(".TP")
        lines.append(f".B {spec}")
        if help_text:
            lines.append(help_text)
    return lines


def _render_environment_section() -> list[str]:
    lines: list[str] = [".SH ENVIRONMENT"]
    for field_name, field_info in SpechatchSettings.model_fields.items():
        env_var = f"SPECHATCH_{field_name.upper()}"
        desc = _ENV_DESCRIPTIONS.get(field_name, f"Runtime setting for '{field_name}'.")
        default = field_info.default
        if default is not None and default != "":
            desc = f"{desc} (default: {default})"
        lines.append(".TP")
        lines.append(f".B {_roff_escape(env_var)}")
        lines.append(_roff_escape(desc))
    return lines


def render_root_manpage(
    parser: argparse.ArgumentParser,
    *,
    version: str,
    local_commands: frozenset[str],
    incubator_commands: frozenset[str],
    today: date | None = None,
) -> str:
    """Render the top-level `spechatch(1)` Unix man page in roff format."""
    date_str = (today or date.today()).isoformat()
    help_map = _get_subcommand_help_map(parser)

    lines: list[str] = [
        f'.TH SPECHATCH 1 "{date_str}" "spechatch {version}" "User Commands"',
        ".SH NAME",
        "spechatch \\- Spec\\-Driven Development CLI and Multi\\-Project Incubator",
        ".SH SYNOPSIS",
        ".B spechatch",
        "[\\fB\\-\\-version\\fR] [\\fB\\-\\-config\\fR \\fIPATH\\fR] [\\fB\\-\\-lang\\fR \\fILOCALE\\fR] \\fICOMMAND\\fR [\\fIOPTIONS\\fR]",
        ".SH DESCRIPTION",
        _roff_escape(
            "spechatch keeps specifications as the living source of truth across one or many "
            "repositories. All local SDD commands work standalone without a running server; "
            "optional Incubator commands enable multi-developer and multi-agent coordination "
            "(atomic IDs, soft TTL leases, human-only approval checkpoints, epic DAGs, and CI "
            "regression attribution)."
        ),
        ".SH OPTIONS",
    ]
    lines.extend(_render_actions_section(list(parser._actions)))

    lines.append(".SH COMMANDS")
    lines.append(".SS Local SDD Commands")
    for cmd in sorted(local_commands):
        if cmd not in help_map:
            continue
        lines.append(".TP")
        lines.append(f".B {_roff_escape(cmd)}")
        lines.append(_roff_escape(help_map[cmd]))

    lines.append(".SS Incubator & Team Commands (optional)")
    for cmd in sorted(incubator_commands):
        if cmd not in help_map:
            continue
        lines.append(".TP")
        lines.append(f".B {_roff_escape(cmd)}")
        lines.append(_roff_escape(help_map[cmd]))

    lines.extend(_render_environment_section())

    lines.extend(
        [
            ".SH FILES",
            ".TP",
            ".I spechatch.project.yml",
            _roff_escape(
                "Repository configuration (paths, counters, locale, statuses, runners, entrypoints)."
            ),
            ".TP",
            ".I specs/constitution.md",
            _roff_escape("Phase 0 engineering guardrails and quality gates."),
            ".TP",
            ".I specs/ROADMAP.md",
            _roff_escape(
                "Deterministically generated roadmap of all epics, specs, bugfixes, and hotfixes."
            ),
            ".TP",
            ".I .spechatch/.env",
            _roff_escape("Repo-local secrets file (auto-gitignored, chmod 0600)."),
            ".TP",
            ".I ~/.config/spechatch/.env",
            _roff_escape("User-global secrets file (chmod 0600)."),
            ".SH EXAMPLES",
            ".TP",
            ".B spechatch init --scan --lang en-US",
            _roff_escape("Initialize spechatch.project.yml by scanning the repository."),
            ".TP",
            '.B spechatch new spec "OAuth Login Flow"',
            _roff_escape("Scaffold a new multi-file specification with the next sequential ID."),
            ".TP",
            ".B spechatch verify --staged",
            _roff_escape("Validate specs, roadmap drift, and staged spec-to-implementation drift."),
            ".TP",
            ".B spechatch man new",
            _roff_escape("Open the dedicated manual page for the 'new' subcommand."),
            ".SH SEE ALSO",
            _roff_escape(
                "Run 'spechatch man <command>' for detailed documentation on any subcommand, "
                "or 'spechatch man --install' to install native man pages into ~/.local/share/man/man1."
            ),
        ]
    )

    return "\n".join(lines) + "\n"


def render_command_manpage(
    parser: argparse.ArgumentParser,
    command: str,
    *,
    version: str,
    today: date | None = None,
) -> str:
    """Render a per-command `spechatch-<command>(1)` Unix man page in roff format."""
    sub = _get_subparsers_action(parser)
    if sub is None or not isinstance(sub.choices, dict) or command not in sub.choices:
        valid = (
            ", ".join(sorted(sub.choices.keys())) if sub and isinstance(sub.choices, dict) else ""
        )
        raise ManPageError(f"Unknown command '{command}'. Available commands: {valid}")

    cmd_parser = sub.choices[command]
    if not isinstance(cmd_parser, argparse.ArgumentParser):
        raise ManPageError(f"Command '{command}' does not expose a subparser.")

    help_map = _get_subcommand_help_map(parser)
    summary = help_map.get(command, f"spechatch {command} subcommand")
    date_str = (today or date.today()).isoformat()
    title_upper = f"SPECHATCH-{command.upper()}"

    usage_line = cmd_parser.format_usage().strip()
    if usage_line.lower().startswith("usage:"):
        usage_line = usage_line[6:].strip()

    lines: list[str] = [
        f'.TH "{_roff_escape(title_upper)}" 1 "{date_str}" "spechatch {version}" "User Commands"',
        ".SH NAME",
        f"{_roff_escape(f'spechatch-{command}')} \\- {_roff_escape(summary)}",
        ".SH SYNOPSIS",
        f".B {_roff_escape(usage_line)}",
        ".SH DESCRIPTION",
        _roff_escape(cmd_parser.description or summary),
    ]

    positionals = [
        a
        for a in cmd_parser._actions
        if not a.option_strings and not isinstance(a, argparse._SubParsersAction)
    ]
    optionals = [a for a in cmd_parser._actions if a.option_strings]

    if positionals:
        lines.append(".SH ARGUMENTS")
        lines.extend(_render_actions_section(positionals))

    if optionals:
        lines.append(".SH OPTIONS")
        lines.extend(_render_actions_section(optionals))

    nested_sub = _get_subparsers_action(cmd_parser)
    if nested_sub is not None and isinstance(nested_sub.choices, dict):
        nested_help = _get_subcommand_help_map(cmd_parser)
        lines.append(".SH SUBCOMMANDS")
        for sub_name in sorted(nested_sub.choices.keys()):
            sub_parser = nested_sub.choices[sub_name]
            lines.append(f".SS {_roff_escape(sub_name)}")
            if nested_help.get(sub_name):
                lines.append(_roff_escape(nested_help[sub_name]))
            if isinstance(sub_parser, argparse.ArgumentParser):
                sub_actions = [
                    a
                    for a in sub_parser._actions
                    if not isinstance(a, (argparse._SubParsersAction, argparse._HelpAction))
                ]
                lines.extend(_render_actions_section(sub_actions))

    lines.extend(
        [
            ".SH SEE ALSO",
            ".BR spechatch (1)",
        ]
    )
    return "\n".join(lines) + "\n"


def install_manpages(
    parser: argparse.ArgumentParser,
    target_dir: Path,
    *,
    version: str,
    local_commands: frozenset[str],
    incubator_commands: frozenset[str],
    today: date | None = None,
) -> list[Path]:
    """Write `spechatch.1` and every `spechatch-<cmd>.1` page into `target_dir`."""
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ManPageError(f"Failed to create man directory {target_dir}: {exc}") from exc

    written: list[Path] = []
    root_path = target_dir / "spechatch.1"
    try:
        root_content = render_root_manpage(
            parser,
            version=version,
            local_commands=local_commands,
            incubator_commands=incubator_commands,
            today=today,
        )
        root_path.write_text(root_content, encoding="utf-8")
        written.append(root_path)

        sub = _get_subparsers_action(parser)
        if sub is not None and isinstance(sub.choices, dict):
            for cmd in sorted(sub.choices.keys()):
                cmd_path = target_dir / f"spechatch-{cmd}.1"
                cmd_content = render_command_manpage(parser, cmd, version=version, today=today)
                cmd_path.write_text(cmd_content, encoding="utf-8")
                written.append(cmd_path)
    except OSError as exc:
        raise ManPageError(f"Failed to write man pages to {target_dir}: {exc}") from exc

    return written


def view_manpage(roff_content: str, *, page_name: str = "spechatch.1") -> int:
    """Open `roff_content` in the system `man` pager, falling back cleanly to stdout."""
    man_bin = shutil.which("man")
    if man_bin is None:
        print(
            "Warning: 'man' executable not found on PATH; printing raw roff source.",
            file=sys.stderr,
        )
        print(roff_content, end="")
        return 0

    with tempfile.TemporaryDirectory(prefix="spechatch-man-") as tmp_dir:
        page_path = Path(tmp_dir) / page_name
        page_path.write_text(roff_content, encoding="utf-8")
        proc = subprocess.run([man_bin, str(page_path)], check=False)
        return proc.returncode
