from __future__ import annotations

from pathlib import Path

from spechatch.scanner import build_config_from_scan, scan_repository


def test_scan_empty_directory(tmp_path: Path) -> None:
    result = scan_repository(tmp_path)
    assert result.project_name == tmp_path.name
    assert result.languages == []
    assert result.detected_runners == {}
    assert result.detected_entrypoints == []

    config = build_config_from_scan(result)
    assert config.project == tmp_path.name
    assert config.commands.entrypoints == []


def test_scan_python_uv_makefile_repo(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        """
[project]
name = "sample-service"
dependencies = ["pydantic-settings>=2.0", "fastapi>=0.115"]

[dependency-groups]
dev = ["pytest>=9.0", "ruff>=0.15", "mypy>=2.0"]
""",
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    (tmp_path / "Makefile").write_text(
        """
.PHONY: help check test lint typecheck bump-version

CYAN := \\033[1;36m

help:
\t@echo help

check: lint typecheck test
\t@echo ok

test:
\tuv run pytest

lint:
\tuv run ruff check

typecheck:
\tuv run mypy src

bump-version:
\tuv run python scripts/bump_version.py
""",
        encoding="utf-8",
    )
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "ROADMAP.md").write_text("# Roadmap\n", encoding="utf-8")

    scan = scan_repository(tmp_path)
    assert scan.project_name == "sample-service"
    assert "Python" in scan.languages
    assert "uv" in scan.package_managers
    assert "FastAPI" in scan.frameworks
    assert "pytest" in scan.detected_runners
    assert scan.detected_runners["pytest"].command.startswith("uv run pytest")
    assert len(scan.detected_entrypoints) == 1
    make_ep = scan.detected_entrypoints[0]
    assert make_ep.name == "make"
    assert make_ep.targets["check"].require_confirmation is True
    assert "CYAN" not in make_ep.targets
    assert "test" in make_ep.targets
    assert "lint" in make_ep.targets
    assert "bump-version" in make_ep.targets
    assert scan.existing_specs_dir == "specs"
    assert scan.existing_roadmap_file == "specs/ROADMAP.md"

    config = build_config_from_scan(scan)
    assert config.project == "sample-service"
    assert config.commands.strict is True
    assert "pytest" in config.tests.runners


def test_scan_node_and_binary_resilience(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        '{"name": "ui-app", "devDependencies": {"typescript": "5.0", "vitest": "3.0", "react": "19.0"}}',
        encoding="utf-8",
    )
    # Write invalid UTF-8 bytes into Makefile to verify graceful handling
    (tmp_path / "Makefile").write_bytes(b"\xff\xfe\x00invalid")

    scan = scan_repository(tmp_path)
    assert scan.project_name == "ui-app"
    assert "TypeScript" in scan.languages
    assert "React" in scan.frameworks
    assert "vitest" in scan.detected_runners
    assert scan.detected_entrypoints == []


def test_scan_detects_justfile_entrypoints(tmp_path: Path) -> None:
    (tmp_path / "justfile").write_text(
        'set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]\n'
        "test:\n"
        "    uv run pytest\n"
        "lint:\n"
        "    uv run ruff check\n"
        "check:\n"
        "    just lint && just test\n",
        encoding="utf-8",
        newline="\n",
    )
    scan = scan_repository(tmp_path)
    just_eps = [ep for ep in scan.detected_entrypoints if ep.name == "just"]
    assert len(just_eps) == 1
    ep = just_eps[0]
    assert ep.file == "justfile"
    assert ep.invoke == "just {target}"
    assert "test" in ep.targets
    assert "lint" in ep.targets
    assert ep.targets["check"].require_confirmation is True
