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
    assert {"push", "pull_request", "workflow_dispatch", "schedule"}.issubset(ci_on.keys())

    matrix_entries = ci["jobs"]["check"]["strategy"]["matrix"]["include"]
    oses = {entry["os"] for entry in matrix_entries}
    assert {"ubuntu-latest", "windows-latest"}.issubset(oses)
    assert "macos-latest" not in oses
    ubuntu_versions = {
        str(entry["python-version"]) for entry in matrix_entries if entry["os"] == "ubuntu-latest"
    }
    windows_versions = {
        str(entry["python-version"]) for entry in matrix_entries if entry["os"] == "windows-latest"
    }
    assert {"3.11", "3.12", "3.13"}.issubset(ubuntu_versions)
    assert {"3.11", "3.12", "3.13"}.issubset(windows_versions)

    macos_job = ci["jobs"]["macos-check"]
    assert macos_job["runs-on"] == "macos-latest"
    assert "workflow_dispatch" in macos_job["if"]
    assert "schedule" in macos_job["if"]
    macos_versions = {str(v) for v in macos_job["strategy"]["matrix"]["python-version"]}
    assert {"3.11", "3.12", "3.13"}.issubset(macos_versions)
    macos_steps_run = "\n".join(str(s.get("run", "")) for s in macos_job["steps"])
    for expected in (
        "ruff check",
        "ruff format --check",
        "mypy src/spechatch",
        "pytest",
        "spechatch verify",
    ):
        assert expected in macos_steps_run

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
    assert any(u.startswith("actions/checkout@") for u in ci_uses)
    assert any(u.startswith("astral-sh/setup-uv@") for u in ci_uses)

    rel_on = rel.get("on") or rel.get(True)
    assert "v*.*.*" in rel_on["push"]["tags"]

    jobs = rel["jobs"]
    assert {"build", "publish-pypi", "github-release"}.issubset(jobs.keys())

    build_job = jobs["build"]
    build_uses = [str(s.get("uses", "")) for s in build_job["steps"] if s.get("uses")]
    assert any(u.startswith("actions/checkout@") for u in build_uses)
    assert any(u.startswith("astral-sh/setup-uv@") for u in build_uses)
    assert any(u.startswith("actions/attest-build-provenance@") for u in build_uses)
    assert any(u.startswith("actions/upload-artifact@") for u in build_uses)
    build_runs = "\n".join(str(s.get("run", "")) for s in build_job["steps"])
    assert "uv build" in build_runs
    assert "spechatch verify" in build_runs
    assert "spechatch changelog --version" in build_runs

    pypi_job = jobs["publish-pypi"]
    assert pypi_job["needs"] == "build"
    assert pypi_job["environment"]["name"] == "pypi"
    assert pypi_job["permissions"]["id-token"] == "write"
    pypi_uses = [str(s.get("uses", "")) for s in pypi_job["steps"] if s.get("uses")]
    assert any(u.startswith("actions/download-artifact@") for u in pypi_uses)
    assert any(u.startswith("pypa/gh-action-pypi-publish@") for u in pypi_uses)

    gh_job = jobs["github-release"]
    assert set(gh_job["needs"]) == {"build", "publish-pypi"}
    assert gh_job["permissions"]["contents"] == "write"
    gh_uses = [str(s.get("uses", "")) for s in gh_job["steps"] if s.get("uses")]
    assert any(u.startswith("actions/download-artifact@") for u in gh_uses)
    assert any(u.startswith("softprops/action-gh-release@") for u in gh_uses)


def test_dockerfile_and_dockerignore_are_up_to_date() -> None:
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "LICENSE" in dockerfile
    assert "pip install --no-cache-dir --require-hashes" in dockerfile
    assert "uv==" in dockerfile
    assert "--hash=sha256:" in dockerfile
    assert "ghcr.io" not in dockerfile
    assert "--no-install-project" in dockerfile
    assert "--extra incubator" in dockerfile
    assert "--extra mysql" in dockerfile
    assert "USER spechatch" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "/api/spechatch/v1/health" in dockerfile
    assert 'CMD ["spechatch", "serve"' in dockerfile

    dockerignore_path = REPO_ROOT / ".dockerignore"
    assert dockerignore_path.is_file()
    dockerignore = dockerignore_path.read_text(encoding="utf-8")
    for pattern in (".git", ".venv", ".env", ".spechatch", "dist", "tests"):
        assert pattern in dockerignore
