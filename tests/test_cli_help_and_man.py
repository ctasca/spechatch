"""Tests for grouped CLI --help output and dynamic Unix man page generation (`spechatch man`)."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import pytest

from spechatch.cli import INCUBATOR_COMMANDS, LOCAL_COMMANDS, build_parser, run_cli
from spechatch.manpage import COMMAND_DOCS, _roff_escape
from spechatch.settings import SpechatchSettings


def _all_registered_commands(parser: argparse.ArgumentParser) -> set[str]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return set(action.choices.keys())
    return set()


def test_command_groups_partition_all_cli_commands() -> None:
    parser = build_parser()
    registered = _all_registered_commands(parser)
    assert LOCAL_COMMANDS.isdisjoint(INCUBATOR_COMMANDS), "Command groups must not overlap"
    assert registered == (LOCAL_COMMANDS | INCUBATOR_COMMANDS), (
        f"Every CLI command must be classified: diff={registered ^ (LOCAL_COMMANDS | INCUBATOR_COMMANDS)}"
    )


def test_root_help_groups_local_and_incubator_commands_alphabetically() -> None:
    help_text = build_parser().format_help()
    assert "Local SDD Commands:" in help_text
    assert "Incubator & Team Commands (optional):" in help_text

    local_idx = help_text.index("Local SDD Commands:")
    inc_idx = help_text.index("Incubator & Team Commands (optional):")
    assert local_idx < inc_idx

    local_section = help_text[local_idx:inc_idx]
    inc_section = help_text[inc_idx:]

    local_positions = [local_section.index(f"\n    {cmd} ") for cmd in sorted(LOCAL_COMMANDS)]
    assert local_positions == sorted(local_positions)

    inc_positions = [inc_section.index(f"\n    {cmd} ") for cmd in sorted(INCUBATOR_COMMANDS)]
    assert inc_positions == sorted(inc_positions)


def test_man_raw_root_page_contains_all_sections_and_settings(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = run_cli(["man", "--raw"])
    assert rc == 0
    out = capsys.readouterr().out

    assert ".TH SPECHATCH 1" in out
    for section in (
        ".SH NAME",
        ".SH SYNOPSIS",
        ".SH DESCRIPTION",
        ".SH OPTIONS",
        ".SH COMMANDS",
        ".SS Local SDD Commands",
        ".SS Incubator & Team Commands (optional)",
        ".SH ENVIRONMENT",
        ".SH FILES",
        ".SH EXAMPLES",
        ".SH SEE ALSO",
    ):
        assert section in out

    for field_name in SpechatchSettings.model_fields:
        env_var = f"SPECHATCH_{field_name.upper()}"
        assert env_var in out


def test_man_raw_renders_every_registered_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    parser = build_parser()
    for cmd in sorted(_all_registered_commands(parser)):
        rc = run_cli(["man", "--raw", cmd])
        assert rc == 0, f"Failed to render man page for '{cmd}'"
        out = capsys.readouterr().out
        assert ".SH NAME" in out
        assert ".SH SYNOPSIS" in out
        assert ".SH SEE ALSO" in out

    # Nested subcommand group (e.g. secret) includes SUBCOMMANDS section
    rc_secret = run_cli(["man", "--raw", "secret"])
    assert rc_secret == 0
    secret_out = capsys.readouterr().out
    assert ".SH SUBCOMMANDS" in secret_out
    assert ".SS put" in secret_out
    assert ".SS delete" in secret_out


def test_man_unknown_command_fails_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    rc = run_cli(["man", "--raw", "nonexistent"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Unknown command 'nonexistent'" in err
    assert "Available commands:" in err


def test_man_install_writes_root_and_all_command_pages(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    man_dir = tmp_path / "man1"
    rc = run_cli(["man", "--install", "--dir", str(man_dir)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Installed" in out
    assert "MANPATH" in out

    registered = _all_registered_commands(build_parser())
    assert (man_dir / "spechatch.1").is_file()
    for cmd in registered:
        page = man_dir / f"spechatch-{cmd}.1"
        assert page.is_file(), f"Missing installed man page {page}"
        assert ".SH NAME" in page.read_text(encoding="utf-8")


def test_man_view_invokes_system_man_and_handles_missing_man(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    called: list[list[str]] = []

    def _fake_run(cmd: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
        called.append(cmd)
        assert Path(cmd[1]).is_file()
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr("spechatch.manpage.shutil.which", lambda name: "/usr/bin/man")
    monkeypatch.setattr("spechatch.manpage.subprocess.run", _fake_run)
    assert run_cli(["man", "new"]) == 0
    assert len(called) == 1
    assert called[0][0] == "/usr/bin/man"
    assert called[0][1].endswith("spechatch-new.1")

    # Fallback when `man` is not on PATH
    monkeypatch.setattr("spechatch.manpage.shutil.which", lambda name: None)
    assert run_cli(["man"]) == 0
    captured = capsys.readouterr()
    assert "not found on PATH" in captured.err
    assert ".TH SPECHATCH 1" in captured.out


def test_roff_escape_protects_leading_dots_quotes_and_backslashes() -> None:
    escaped = _roff_escape(".dot-line\n'quote-line\npath\\to\\file")
    assert escaped.startswith("\\&.dot\\-line\n\\&'quote\\-line\npath\\\\to\\\\file")


def test_command_docs_cover_every_cli_command_with_examples_and_exit_status(
    capsys: pytest.CaptureFixture[str],
) -> None:
    parser = build_parser()
    registered = _all_registered_commands(parser)
    assert set(COMMAND_DOCS.keys()) == registered, (
        f"COMMAND_DOCS out of sync with CLI commands: {registered ^ set(COMMAND_DOCS.keys())}"
    )

    # Verify root man page includes EXIT STATUS
    assert run_cli(["man", "--raw"]) == 0
    root_out = capsys.readouterr().out
    assert ".SH EXIT STATUS" in root_out

    for cmd in sorted(registered):
        doc = COMMAND_DOCS[cmd]
        assert len(doc.description.strip()) >= 40, f"Description too short for '{cmd}'"
        assert len(doc.examples) >= 2, f"Expected >= 2 examples for '{cmd}'"
        assert len(doc.exit_codes) >= 1, f"Expected exit_codes for '{cmd}'"

        assert run_cli(["man", "--raw", cmd]) == 0
        out = capsys.readouterr().out
        assert ".SH DESCRIPTION" in out
        assert ".SH EXAMPLES" in out
        assert ".SH EXIT STATUS" in out
        assert ".SH SEE ALSO" in out

    # Subcommand `--help` displays rich description
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction) and isinstance(action.choices, dict):
            for cmd, sub_parser in action.choices.items():
                assert isinstance(sub_parser, argparse.ArgumentParser)
                assert sub_parser.description == COMMAND_DOCS[cmd].description


def test_man_markdown_full_single_output_and_unknown_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Full reference to stdout (works even in empty dir without spechatch.project.yml)
    assert run_cli(["man", "--markdown"], cwd=tmp_path) == 0
    full_out = capsys.readouterr().out
    assert "# Complete CLI Reference" in full_out
    assert "## Global Options" in full_out
    assert "## `spechatch ci`" in full_out
    assert "### `spechatch ci init`" in full_out

    # Single command to stdout
    assert run_cli(["man", "ci", "--markdown"], cwd=tmp_path) == 0
    single_out = capsys.readouterr().out
    assert single_out.startswith("# `spechatch ci`")
    assert "## `spechatch ci init`" in single_out
    assert "## `spechatch ci summary`" in single_out
    assert "# Complete CLI Reference" not in single_out

    # Full reference written to -o PATH
    out_file = tmp_path / "nested" / "cli-ref.md"
    assert run_cli(["man", "--markdown", "-o", str(out_file)], cwd=tmp_path) == 0
    msg = capsys.readouterr().out
    assert "Wrote Markdown CLI reference" in msg
    assert out_file.read_text(encoding="utf-8") == full_out

    # Unknown command fails cleanly
    assert run_cli(["man", "nonexistent-cmd", "--markdown"], cwd=tmp_path) == 1
    assert "Unknown command" in capsys.readouterr().err


def test_command_manpage_strips_python314_ansi_usage_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Python 3.14 argparse emits ANSI color escapes in format_usage() on TTYs; roff must strip them."""
    from spechatch.manpage import render_command_manpage

    parser = build_parser()
    colored_usage = (
        "\x1b[1;34musage: \x1b[0m\x1b[1;35mspechatch\x1b[0m serve "
        "[\x1b[32m-h\x1b[0m] [\x1b[36m--auth\x1b[0m]\n"
    )
    monkeypatch.setattr(argparse.ArgumentParser, "format_usage", lambda _self: colored_usage)

    roff = render_command_manpage(parser, "serve", version="0.62.0")
    assert "\x1b[" not in roff
    assert "usage:" not in roff.lower()
    assert r".B spechatch serve [\-h] [\-\-auth]" in roff


def test_000149_cli_package_structure_and_facade_compatibility() -> None:
    """000149 (AC-1, AC-2): spechatch.cli is a backward-compatible package with focused <1500L submodules."""
    import spechatch.cli as cli_pkg
    from spechatch.cli import (
        INCUBATOR_COMMANDS,
        LOCAL_COMMANDS,
        build_parser,
        configure_windows_stdio,
        main,
        run_cli,
    )

    assert callable(main)
    assert callable(run_cli)
    assert callable(build_parser)
    assert callable(configure_windows_stdio)
    assert isinstance(LOCAL_COMMANDS, frozenset)
    assert isinstance(INCUBATOR_COMMANDS, frozenset)
    assert hasattr(cli_pkg, "run_mcp_server")
    assert hasattr(cli_pkg, "_build_incubator_server")
    assert hasattr(cli_pkg, "cli_spinner")
    assert hasattr(cli_pkg, "getpass")

    cli_dir = Path(cli_pkg.__file__).resolve().parent
    assert cli_dir.name == "cli"
    expected_mods = {
        "__init__.py",
        "_common.py",
        "_parsers_core.py",
        "_parsers_workflow.py",
        "_parsers_ops.py",
        "agents.py",
        "incubator.py",
        "memory.py",
        "quality.py",
        "roadmap.py",
        "specs.py",
    }
    actual_mods = {p.name for p in cli_dir.glob("*.py")}
    assert expected_mods.issubset(actual_mods), (
        f"Missing CLI modules: {expected_mods - actual_mods}"
    )
    for mod_path in sorted(cli_dir.glob("*.py")):
        line_count = len(mod_path.read_text(encoding="utf-8").splitlines())
        assert line_count < 1500, f"{mod_path.name} exceeded 1500 lines ({line_count})"
    init_lines = len((cli_dir / "__init__.py").read_text(encoding="utf-8").splitlines())
    assert init_lines < 400, f"cli/__init__.py exceeded 400 lines ({init_lines})"
