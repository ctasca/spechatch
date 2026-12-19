"""Tests for Spec 000107: Constitution starter template locales and repo constitution sync."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from spechatch.config import ProjectConfig, load_project_config
from spechatch.constitution import render_constitution_markdown
from spechatch.i18n import SUPPORTED_LOCALES

REPO_ROOT = Path(__file__).resolve().parents[1]
_UNRESOLVED_PLACEHOLDER_RE = re.compile(r"\{\{[a-zA-Z0-9_]+\}\}")


@pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
def test_default_constitution_template_includes_decisions_dir_and_sdd_principles(
    locale: str,
) -> None:
    """AC-1: Every locale renders decisions_dir, DEC-*, and GIVEN / WHEN / THEN with zero leftover tokens."""
    config = ProjectConfig(project="demoapp", locale=locale)
    rendered = render_constitution_markdown(config, locale=locale)

    assert config.resolved_decisions_dir() in rendered
    assert "DEC-*" in rendered
    assert "GIVEN / WHEN / THEN" in rendered
    assert not _UNRESOLVED_PLACEHOLDER_RE.search(rendered), (
        f"Unresolved placeholder found in {locale} constitution"
    )


def test_custom_constitution_template_substitutes_decisions_dir(tmp_path: Path) -> None:
    """AC-2: Custom .spechatch/templates/constitution.md expands {{decisions_dir}}."""
    tpl_dir = tmp_path / ".spechatch" / "templates"
    tpl_dir.mkdir(parents=True)
    (tpl_dir / "constitution.md").write_text(
        "# {{project}}\nDecisions: {{decisions_dir}}\nSpecs: {{specs_dir}}\n",
        encoding="utf-8",
    )

    config = ProjectConfig(project="customapp")
    config.paths.decisions_dir = "docs/adrs"
    rendered = render_constitution_markdown(config, cwd=tmp_path)

    assert "# customapp" in rendered
    assert "Decisions: docs/adrs" in rendered
    assert "Specs: specs" in rendered


def test_repo_constitution_stays_synced_with_project_config() -> None:
    """AC-3: SpecHatch's own specs/constitution.md stays synchronized with spechatch.project.yml."""
    config = load_project_config(REPO_ROOT / "spechatch.project.yml")
    constitution = (REPO_ROOT / config.paths.constitution_file).read_text(encoding="utf-8")

    # No longer the untouched starter template
    assert "starter template; edit freely" not in constitution

    # Governance paths and mode match spechatch.project.yml
    assert f"`{config.mode}`" in constitution
    assert f"`{config.paths.specs_dir}`" in constitution
    assert f"`{config.resolved_decisions_dir()}`" in constitution
    assert f"`{config.paths.roadmap_file}`" in constitution
    assert f"`{config.paths.constitution_file}`" in constitution

    # All test-required kinds are listed
    for kind in config.tests.required:
        assert f"`{kind}`" in constitution, f"Missing test-required kind '{kind}' in constitution"

    # All canonical make targets are listed
    for ep in config.commands.entrypoints:
        for target_name in ep.targets:
            expected_cmd = ep.invoke.replace("{target}", target_name)
            assert f"`{expected_cmd}`" in constitution, (
                f"Missing canonical command '{expected_cmd}' in constitution"
            )

    # All configured test runner commands match exactly
    for runner_name, runner_cfg in config.tests.runners.items():
        assert f"`{runner_cfg.command}`" in constitution, (
            f"Test runner '{runner_name}' command out of sync in constitution"
        )

    # Core v0.97.x guardrails are present
    for expected in (
        "Python `>=3.11`",
        "`pydantic-settings`",
        "`[incubator]`",
        "`[mcp]`",
        "`[mysql]`",
        "SpechatchSettings",
        "GIVEN / WHEN / THEN",
        "11 tools (`full`) / 5 tools (`core`)",
        "make bump-version",
    ):
        assert expected in constitution, f"Missing guardrail '{expected}' in constitution"
