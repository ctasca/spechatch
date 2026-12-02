from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.versioning import compute_next_calver, compute_next_semver


def test_semver_and_calver_calculations() -> None:
    assert compute_next_semver("0.43.0", "patch") == "0.43.1"
    assert compute_next_semver("0.43.0", "minor") == "0.44.0"
    assert compute_next_semver("0.43.0", "major") == "1.0.0"
    assert compute_next_semver("0.43.0", "v2.5.0") == "2.5.0"

    # Pre-release creation, increment, and graduation
    assert compute_next_semver("0.43.0", "patch", pre="rc") == "0.43.1-rc.1"
    assert compute_next_semver("0.43.1-rc.1", "patch", pre="rc") == "0.43.1-rc.2"
    assert compute_next_semver("0.43.1-rc.2", "patch") == "0.43.1"
    assert compute_next_semver("0.43.0", "minor", pre="beta") == "0.44.0-beta.1"

    # CalVer same-month increment vs new-month reset
    d = date(2026, 12, 2)
    assert compute_next_calver("0.43.0", today=d) == "2026.12.0"
    assert compute_next_calver("2026.11.4", today=d) == "2026.12.0"
    assert compute_next_calver("2026.12.0", today=d) == "2026.12.1"
    assert compute_next_calver("2026.12.9", today=d) == "2026.12.10"


def test_version_show_and_bump_across_polyglot_manifests(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "0.1.0"\n\n[tool.other]\nversion = "9.9.9"\n',
        encoding="utf-8",
    )
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "demo-web", "version": "0.1.0"}, indent=2) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "package-lock.json").write_text(
        json.dumps(
            {
                "name": "demo-web",
                "version": "0.1.0",
                "packages": {"": {"name": "demo-web", "version": "0.1.0"}},
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "Cargo.toml").write_text(
        '[package]\nname = "demo-rs"\nversion = "0.1.0"\n\n'
        '[dependencies]\nserde = { version = "1.0" }\n',
        encoding="utf-8",
    )
    (tmp_path / "VERSION").write_text("0.1.0\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "![Version](https://img.shields.io/badge/version-0.1.0-6366f1)\n",
        encoding="utf-8",
    )

    # 1. show --json
    assert run_cli(["version", "show", "--json"], cwd=tmp_path) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["version"] == "0.1.0"
    assert info["source"] == "pyproject.toml"
    assert set(info["manifests"]) == {
        "pyproject.toml",
        "package.json",
        "package-lock.json",
        "Cargo.toml",
        "VERSION",
        "README.md",
    }

    # 2. dry-run leaves files untouched
    assert run_cli(["version", "bump", "minor", "--dry-run", "--no-lock"], cwd=tmp_path) == 0
    out_dry = capsys.readouterr().out
    assert "[dry-run] Bumped version (semver): 0.1.0 -> 0.2.0" in out_dry
    assert 'version = "0.1.0"' in (tmp_path / "pyproject.toml").read_text(encoding="utf-8")

    # 3. real minor bump updates every manifest (and leaves [tool.other] untouched)
    assert run_cli(["version", "bump", "minor", "--no-lock", "--json"], cwd=tmp_path) == 0
    res = json.loads(capsys.readouterr().out)
    assert res["previous"] == "0.1.0"
    assert res["current"] == "0.2.0"
    assert len(res["updated_files"]) == 6

    py_text = (tmp_path / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "0.2.0"' in py_text
    assert '[tool.other]\nversion = "9.9.9"' in py_text
    assert json.loads((tmp_path / "package.json").read_text(encoding="utf-8"))["version"] == "0.2.0"
    lock_data = json.loads((tmp_path / "package-lock.json").read_text(encoding="utf-8"))
    assert lock_data["version"] == "0.2.0"
    assert lock_data["packages"][""]["version"] == "0.2.0"
    assert 'version = "0.2.0"' in (tmp_path / "Cargo.toml").read_text(encoding="utf-8")
    assert (tmp_path / "VERSION").read_text(encoding="utf-8") == "0.2.0\n"
    assert "badge/version-0.2.0-6366f1" in (tmp_path / "README.md").read_text(encoding="utf-8")


def test_version_bump_prerelease_badge_escaping_calver_and_monorepo_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sub = tmp_path / "web"
    sub.mkdir()
    (sub / "package.json").write_text('{"name": "web", "version": "1.0.0"}\n', encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "![Version](https://img.shields.io/badge/version-1.0.0-blue)\n", encoding="utf-8"
    )

    assert (
        run_cli(
            [
                "version",
                "bump",
                "patch",
                "--pre",
                "rc",
                "--file",
                "web/package.json",
                "--file",
                "README.md",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    assert json.loads((sub / "package.json").read_text(encoding="utf-8"))["version"] == "1.0.1-rc.1"
    # Shields.io hyphen escaping
    assert "badge/version-1.0.1--rc.1-blue" in (tmp_path / "README.md").read_text(encoding="utf-8")

    # CalVer bump
    assert (
        run_cli(
            ["version", "bump", "--calver", "--file", "web/package.json"],
            cwd=tmp_path,
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "Bumped version (calver):" in out
    calver = json.loads((sub / "package.json").read_text(encoding="utf-8"))["version"]
    assert calver.endswith(".0")


def test_version_errors_on_missing_manifests_and_bad_target(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["version", "show"], cwd=tmp_path) == 1
    assert "No supported version manifests found" in capsys.readouterr().err

    (tmp_path / "VERSION").write_text("0.1.0\n", encoding="utf-8")
    assert run_cli(["version", "bump", "not-a-version"], cwd=tmp_path) == 1
    assert "Invalid version target" in capsys.readouterr().err
