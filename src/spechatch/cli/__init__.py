"""Command-line interface for spechatch."""

from __future__ import annotations

import argparse
import getpass as getpass  # noqa: PLC0414
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from spechatch.cli._common import INCUBATOR_COMMANDS as INCUBATOR_COMMANDS  # noqa: E402, F401
from spechatch.cli._common import LOCAL_COMMANDS as LOCAL_COMMANDS
from spechatch.cli._common import (
    _attach_command_descriptions,
    _get_version,
    _GroupedCommandHelpFormatter,
    _sort_subparsers_alphabetically,
)
from spechatch.cli._parsers_core import register_core_parsers
from spechatch.cli._parsers_ops import register_ops_parsers
from spechatch.cli._parsers_workflow import register_workflow_parsers
from spechatch.cli.agents import (  # noqa: E402, F401
    _cmd_agent_group,
    _cmd_agents_market,
    _cmd_ask,
    _cmd_bootstrap,
    _cmd_completion,
    _cmd_config,
    _cmd_init,
    _cmd_install_hooks,
    _cmd_man,
    _cmd_setup,
    _print_market_entries,
)
from spechatch.cli.incubator import (  # noqa: E402, F401
    _build_incubator_server,
    _cmd_admin,
    _cmd_board,
    _cmd_healthcheck,
    _cmd_incubator,
    _cmd_mcp,
    _cmd_secret,
    _cmd_serve,
    _cmd_webhook,
    _resolve_secret_prefix,
)
from spechatch.cli.memory import (  # noqa: E402, F401
    _cmd_constitute,
    _cmd_decisions,
    _cmd_hatch,
    _cmd_lessons,
    _cmd_link,
    _lesson_to_sync_payload,
    _maybe_sync_lesson_remote,
    _sync_decisions_to_incubator,
)
from spechatch.cli.quality import (  # noqa: E402, F401
    _cmd_ci,
    _cmd_doctor,
    _cmd_git,
    _cmd_sandbox,
    _cmd_security,
    _cmd_test,
    _cmd_test_ingest,
    _cmd_test_run,
    _cmd_verify,
    _emit_security_output,
)
from spechatch.cli.roadmap import (  # noqa: E402, F401
    _cmd_attest,
    _cmd_changelog,
    _cmd_estimate,
    _cmd_retro,
    _cmd_roadmap,
    _cmd_search,
    _cmd_status,
    _cmd_understand,
    _cmd_version,
)
from spechatch.cli.specs import (  # noqa: E402, F401
    _cmd_approve,
    _cmd_claim,
    _cmd_clarify,
    _cmd_context,
    _cmd_create,
    _cmd_epic,
    _cmd_inspect,
    _cmd_new,
    _cmd_promote,
    _cmd_resolve,
    _cmd_revalidate,
    _cmd_revise,
    _cmd_step,
    _cmd_sync,
    _cmd_transition,
    _expand_spec_ids,
    _parse_clarify_answers,
)
from spechatch.client import override_client_timeout
from spechatch.i18n import SUPPORTED_LOCALES
from spechatch.mcp_server import MCPServerError as MCPServerError  # noqa: PLC0414
from spechatch.mcp_server import run_mcp_server as run_mcp_server  # noqa: PLC0414
from spechatch.spinner import cli_spinner as cli_spinner  # noqa: PLC0414


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spechatch",
        description="Spec-Driven Development incubator CLI.",
        formatter_class=_GroupedCommandHelpFormatter,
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
    parser.add_argument(
        "--lang",
        default=None,
        help=(
            f"Locale for generated templates and roadmap ({', '.join(SUPPORTED_LOCALES)}; "
            "overrides SPECHATCH_LOCALE and spechatch.project.yml)."
        ),
    )
    parser.add_argument(
        "--timeout",
        dest="global_timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="HTTP timeout in seconds for Incubator requests (overrides SPECHATCH_TIMEOUT; default: 30).",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        title=argparse.SUPPRESS,
        metavar="<command>",
    )

    register_core_parsers(subparsers)
    register_workflow_parsers(subparsers)
    register_ops_parsers(subparsers)
    _attach_command_descriptions(parser)
    _sort_subparsers_alphabetically(parser)
    return parser


_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def run_cli(
    argv: Sequence[str] | None = None,
    *,
    cwd: Path | None = None,
    global_env: Path | None = None,
) -> int:
    """Execute the spechatch CLI and return an exit status code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    work_dir = (cwd or Path.cwd()).resolve()

    effective_timeout: float | None = getattr(args, "test_timeout", None)
    if effective_timeout is None:
        effective_timeout = getattr(args, "global_timeout", None)
    if effective_timeout is not None and effective_timeout <= 0:
        print("Error: --timeout must be a positive number of seconds.", file=sys.stderr)
        return 1

    with override_client_timeout(effective_timeout):
        return _dispatch_cli(args, parser, work_dir, global_env=global_env)


def _dispatch_cli(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    work_dir: Path,
    *,
    global_env: Path | None = None,
) -> int:
    """Dispatch parsed CLI arguments to the matching subcommand handler."""

    if args.command == "init":
        return _cmd_init(args, work_dir, global_env=global_env)
    if args.command == "man":
        return _cmd_man(args, parser, work_dir)
    if args.command == "completion":
        return _cmd_completion(args, parser)
    if args.command == "doctor":
        return _cmd_doctor(args, work_dir, global_env=global_env)
    if args.command == "mcp":
        return _cmd_mcp(args, work_dir, global_env=global_env)
    if args.command in ("healthcheck", "ping"):
        return _cmd_healthcheck(args, work_dir, global_env=global_env)
    if args.command == "constitute":
        return _cmd_constitute(args, work_dir, global_env=global_env)
    if args.command == "create":
        return _cmd_create(args, work_dir, global_env=global_env)
    if args.command in ("skills", "rules", "agents"):
        return _cmd_agent_group(args.command, args, work_dir)
    if args.command == "new":
        return _cmd_new(args, work_dir, global_env=global_env)
    if args.command == "link":
        return _cmd_link(args, work_dir, global_env=global_env)
    if args.command == "promote":
        return _cmd_promote(args, work_dir, global_env=global_env)
    if args.command == "step":
        return _cmd_step(args, work_dir, global_env=global_env)
    if args.command == "transition":
        return _cmd_transition(args, work_dir, global_env=global_env)
    if args.command == "install-hooks":
        return _cmd_install_hooks(args, work_dir)
    if args.command == "verify":
        return _cmd_verify(args, work_dir, global_env=global_env)
    if args.command == "attest":
        return _cmd_attest(args, work_dir)
    if args.command == "board":
        return _cmd_board(args, work_dir, global_env=global_env)
    if args.command == "version":
        return _cmd_version(args, work_dir, global_env=global_env)
    if args.command == "incubator":
        return _cmd_incubator(args, work_dir, global_env=global_env)
    if args.command == "changelog":
        return _cmd_changelog(args, work_dir)
    if args.command == "retro":
        return _cmd_retro(args, work_dir)
    if args.command == "git":
        return _cmd_git(args, work_dir)
    if args.command == "estimate":
        return _cmd_estimate(args, work_dir)
    if args.command == "ci":
        return _cmd_ci(args, work_dir, global_env=global_env)
    if args.command == "clarify":
        return _cmd_clarify(args, work_dir, global_env=global_env)
    if args.command == "inspect":
        return _cmd_inspect(args, work_dir, global_env=global_env)
    if args.command == "resolve":
        return _cmd_resolve(args, work_dir, global_env=global_env)
    if args.command == "bootstrap":
        return _cmd_bootstrap(args, work_dir, global_env=global_env)
    if args.command == "config":
        return _cmd_config(args, work_dir)
    if args.command == "serve":
        return _cmd_serve(args)
    if args.command == "admin":
        return _cmd_admin(args)
    if args.command == "approve":
        return _cmd_approve(args, work_dir, global_env=global_env)
    if args.command == "revise":
        return _cmd_revise(args, work_dir, global_env=global_env)
    if args.command == "claim":
        return _cmd_claim(args, work_dir, global_env=global_env)
    if args.command == "epic":
        return _cmd_epic(args, work_dir, global_env=global_env)
    if args.command == "context":
        return _cmd_context(args, work_dir, global_env=global_env)
    if args.command == "sync":
        return _cmd_sync(args, work_dir, global_env=global_env)
    if args.command == "test":
        return _cmd_test(args, work_dir, global_env=global_env)
    if args.command == "status":
        return _cmd_status(args, work_dir, global_env=global_env)
    if args.command == "decisions":
        return _cmd_decisions(args, work_dir, global_env=global_env)
    if args.command == "lessons":
        return _cmd_lessons(args, work_dir, global_env=global_env)
    if args.command == "revalidate":
        return _cmd_revalidate(args, work_dir)
    if args.command == "roadmap":
        return _cmd_roadmap(args, work_dir, global_env=global_env)
    if args.command == "secret":
        return _cmd_secret(args, work_dir, global_env=global_env)
    if args.command == "sandbox":
        return _cmd_sandbox(args, work_dir, global_env=global_env)
    if args.command == "security":
        return _cmd_security(args, work_dir, global_env=global_env)
    if args.command == "hatch":
        return _cmd_hatch(args, work_dir, global_env=global_env)
    if args.command == "search":
        return _cmd_search(args, work_dir)
    if args.command == "ask":
        return _cmd_ask(args)
    if args.command == "understand":
        return _cmd_understand(args, work_dir, global_env=global_env)
    if args.command == "setup":
        return _cmd_setup(args, work_dir, global_env=global_env)
    if args.command == "webhook":
        return _cmd_webhook(args, work_dir, global_env=global_env)

    parser.print_help()
    return 0


_ORIGINAL_STDOUT_ENCODING: str | None = None


def configure_windows_stdio(*, is_windows: bool | None = None) -> str | None:
    """Safely reconfigure stdout/stderr to UTF-8 on Windows while preserving original encoding."""
    global _ORIGINAL_STDOUT_ENCODING
    if _ORIGINAL_STDOUT_ENCODING is None:
        _ORIGINAL_STDOUT_ENCODING = getattr(sys.stdout, "encoding", None)
    windows = (os.name == "nt") if is_windows is None else is_windows
    if not windows:
        return _ORIGINAL_STDOUT_ENCODING
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError, OSError):
                pass
    return _ORIGINAL_STDOUT_ENCODING


def main() -> None:
    """Console script entrypoint."""
    configure_windows_stdio()
    raise SystemExit(run_cli())
