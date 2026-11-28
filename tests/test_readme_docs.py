from __future__ import annotations

import argparse
import re
from pathlib import Path

from spechatch.cli import build_parser
from spechatch.settings import SpechatchSettings

REPO_ROOT = Path(__file__).resolve().parents[1]


def _extract_top_level_commands(parser: argparse.ArgumentParser) -> set[str]:
    commands: set[str] = set()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            commands.update(action.choices.keys())
    return commands


def test_readme_documents_all_cli_commands() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    commands = _extract_top_level_commands(build_parser())
    assert commands, "Expected registered CLI subcommands"

    missing = [
        cmd
        for cmd in sorted(commands)
        if f"`{cmd}`" not in readme and f"spechatch {cmd}" not in readme
    ]
    assert missing == [], f"CLI commands missing from README.md: {missing}"


def test_readme_and_env_example_document_all_settings_vars() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    env_example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")

    expected_vars = [f"SPECHATCH_{name.upper()}" for name in SpechatchSettings.model_fields]
    missing_readme = [v for v in expected_vars if v not in readme]
    missing_env = [v for v in expected_vars if v not in env_example]

    assert missing_readme == [], f"Settings env vars missing from README.md: {missing_readme}"
    assert missing_env == [], f"Settings env vars missing from .env.example: {missing_env}"


def test_readme_version_badge_matches_pyproject() -> None:
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    ver_match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.MULTILINE)
    assert ver_match is not None
    expected_version = ver_match.group(1)

    badge = f"![Version](https://img.shields.io/badge/version-{expected_version}-6366f1)"
    assert badge in readme, f"Expected version badge '{badge}' in README.md"


def test_cli_help_commands_are_sorted_alphabetically() -> None:
    parser = build_parser()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            choice_keys = list(action.choices.keys())
            assert choice_keys == sorted(choice_keys)
            help_keys = [item.dest for item in action._choices_actions]
            assert help_keys == sorted(help_keys)
            for sub in action.choices.values():
                if isinstance(sub, argparse.ArgumentParser):
                    for sub_action in sub._actions:
                        if isinstance(sub_action, argparse._SubParsersAction):
                            sub_keys = list(sub_action.choices.keys())
                            assert sub_keys == sorted(sub_keys)
