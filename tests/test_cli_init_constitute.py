from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.settings import get_settings


def test_init_creates_only_project_yml(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = run_cli(["init", "--project", "acme"], cwd=tmp_path)
    out = capsys.readouterr().out
    assert exit_code == 0
    assert "Created" in out

    cfg_path = tmp_path / "spechatch.project.yml"
    assert cfg_path.is_file()
    assert not (tmp_path / "specs" / "constitution.md").exists()

    loaded = load_project_config(cfg_path)
    assert loaded.project == "acme"


def test_init_refuses_overwrite_without_force(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["init", "--project", "first"], cwd=tmp_path) == 0
    capsys.readouterr()

    exit_code = run_cli(["init", "--project", "second"], cwd=tmp_path)
    err = capsys.readouterr().err
    assert exit_code == 1
    assert "--force" in err

    assert run_cli(["init", "--project", "second", "--force"], cwd=tmp_path) == 0
    assert load_project_config(tmp_path / "spechatch.project.yml").project == "second"


def test_constitute_uses_configured_path(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "acme"], cwd=tmp_path) == 0

    cfg_path = tmp_path / "spechatch.project.yml"
    text = cfg_path.read_text(encoding="utf-8").replace(
        "constitution_file: specs/constitution.md",
        "constitution_file: docs/architecture/constitution.md",
    )
    cfg_path.write_text(text, encoding="utf-8")

    assert run_cli(["constitute"], cwd=tmp_path) == 0
    const_path = tmp_path / "docs" / "architecture" / "constitution.md"
    assert const_path.is_file()
    content = const_path.read_text(encoding="utf-8")
    assert "# acme — Project Constitution" in content
    assert "docs/architecture/constitution.md" in content


def test_constitute_errors_when_config_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = run_cli(["constitute"], cwd=tmp_path)
    err = capsys.readouterr().err
    assert exit_code == 1
    assert "spechatch init" in err


def test_init_and_constitute_scan_dogfood_shape(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "spechatch"\ndependencies = ["pydantic-settings>=2.0"]\n'
        '[dependency-groups]\ndev = ["pytest>=9.0"]\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    (tmp_path / "Makefile").write_text(
        "check:\n\t@echo ok\ntest:\n\tuv run pytest\nlint:\n\tuv run ruff check\n",
        encoding="utf-8",
    )

    assert run_cli(["init", "--scan"], cwd=tmp_path) == 0
    assert run_cli(["constitute", "--scan"], cwd=tmp_path) == 0

    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    assert cfg.project == "spechatch"
    assert "pytest" in cfg.tests.runners
    assert cfg.commands.entrypoints[0].name == "make"

    const_text = (tmp_path / "specs" / "constitution.md").read_text(encoding="utf-8")
    assert "Python" in const_text
    assert "`make check`" in const_text
    assert "requires user confirmation" in const_text


def test_custom_config_env_var(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPECHATCH_CONFIG", "custom/spechatch.yml")
    get_settings.cache_clear()

    assert run_cli(["init", "--project", "env-proj"], cwd=tmp_path) == 0
    assert (tmp_path / "custom" / "spechatch.yml").is_file()
    get_settings.cache_clear()


def test_constitute_supports_local_and_explicit_template_overrides(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["init", "--project", "acme"], cwd=tmp_path) == 0
    capsys.readouterr()

    # 1. Local override at .spechatch/templates/constitution.md
    tpl_dir = tmp_path / ".spechatch" / "templates"
    tpl_dir.mkdir(parents=True)
    (tpl_dir / "constitution.md").write_text(
        '# Local Constitution for {{project}} (mode={{mode}})\n```json\n{"keep": "braces"}\n```\n',
        encoding="utf-8",
    )
    assert run_cli(["constitute"], cwd=tmp_path) == 0
    text = (tmp_path / "specs" / "constitution.md").read_text(encoding="utf-8")
    assert "# Local Constitution for acme (mode=strict)" in text
    assert '{"keep": "braces"}' in text

    # 2. Explicit --template overrides local template
    custom = tmp_path / "custom_const.md"
    custom.write_text("# Explicit {{project}} on {{date}}\n", encoding="utf-8")
    assert run_cli(["constitute", "--template", str(custom), "--force"], cwd=tmp_path) == 0
    text2 = (tmp_path / "specs" / "constitution.md").read_text(encoding="utf-8")
    assert text2.startswith("# Explicit acme on ")

    # 3. Missing --template fails cleanly
    assert run_cli(["constitute", "--template", "missing.md", "--force"], cwd=tmp_path) == 1
    assert "Constitution template not found" in capsys.readouterr().err
