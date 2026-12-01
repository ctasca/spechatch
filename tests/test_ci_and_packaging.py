from __future__ import annotations

import tomllib
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_license_file_is_mit() -> None:
    lic = REPO_ROOT / "LICENSE"
    assert lic.is_file()
    text = lic.read_text(encoding="utf-8")
    assert "MIT License" in text
    assert "Carlo Tasca" in text


def test_pyproject_oss_metadata_has_no_placeholders() -> None:
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    assert project["name"] == "spechatch"
    assert "Add your description" not in project["description"]
    assert project["license"] == "MIT"
    assert project["license-files"] == ["LICENSE"]
    assert project["authors"] == [{"name": "Carlo Tasca"}]
    assert project["urls"]["Homepage"] == "https://spechatch.dev"
    assert project["urls"]["Repository"] == "https://github.com/ctasca/spechatch"
    assert project["urls"]["Issues"] == "https://github.com/ctasca/spechatch/issues"
    assert len(project["classifiers"]) >= 5
    assert len(project["keywords"]) >= 5


def test_github_workflows_ci_and_release_are_valid() -> None:
    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    rel_path = REPO_ROOT / ".github" / "workflows" / "release.yml"
    assert ci_path.is_file()
    assert rel_path.is_file()

    ci = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    rel = yaml.safe_load(rel_path.read_text(encoding="utf-8"))

    # PyYAML parses top-level 'on:' as boolean True in YAML 1.1
    ci_on = ci.get("on") or ci.get(True)
    assert "push" in ci_on and "pull_request" in ci_on

    matrix_entries = ci["jobs"]["check"]["strategy"]["matrix"]["include"]
    oses = {entry["os"] for entry in matrix_entries}
    assert {"ubuntu-latest", "macos-latest", "windows-latest"}.issubset(oses)

    ci_steps_run = "\n".join(str(s.get("run", "")) for s in ci["jobs"]["check"]["steps"])
    for expected in (
        "ruff check",
        "ruff format --check",
        "mypy src/spechatch",
        "pytest",
        "spechatch verify",
        "completion powershell",
        "uv build",
    ):
        assert expected in ci_steps_run

    ci_uses = [str(s.get("uses", "")) for s in ci["jobs"]["check"]["steps"] if s.get("uses")]
    assert "actions/checkout@v7" in ci_uses
    assert "astral-sh/setup-uv@v10.4.0" in ci_uses

    rel_on = rel.get("on") or rel.get(True)
    assert "v*.*.*" in rel_on["push"]["tags"]
    rel_uses = [str(s.get("uses", "")) for s in rel["jobs"]["release"]["steps"] if s.get("uses")]
    assert "actions/checkout@v7" in rel_uses
    assert "astral-sh/setup-uv@v10.4.0" in rel_uses
    assert "softprops/action-gh-release@v3" in rel_uses
    rel_steps_run = "\n".join(str(s.get("run", "")) for s in rel["jobs"]["release"]["steps"])
    assert "uv build" in rel_steps_run
    assert "spechatch verify" in rel_steps_run
