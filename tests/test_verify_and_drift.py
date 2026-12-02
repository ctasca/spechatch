from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.verify import verify_repository


def _init_git_repo(repo: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _seed_done_spec_with_owned_files(repo: Path) -> None:
    assert run_cli(["init", "--project", "acme"], cwd=repo) == 0
    assert run_cli(["new", "spec", "Auth Core"], cwd=repo) == 0
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "auth.py").write_text(
        "def login() -> bool:\n    return True\n", encoding="utf-8"
    )
    (repo / "tests").mkdir(exist_ok=True)
    (repo / "tests" / "test_auth.py").write_text(
        "def test_ok() -> None:\n    assert True\n", encoding="utf-8"
    )

    spec_file = repo / "specs" / "000001-auth-core" / "specification.md"
    spec_file.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Auth Core\n"
        "status: done\n"
        "version: 0.1.0\n"
        "created: 2026-11-28 10:00\n"
        "updated: 2026-11-28 10:00\n"
        "files:\n"
        "  - src/auth.py\n"
        "contracts:\n"
        "  - src/contracts/*.py\n"
        "tests:\n"
        "  required: true\n"
        "  pytest:\n"
        "    - tests/test_auth.py\n"
        "---\n\n"
        "# 000001 — Auth Core\n",
        encoding="utf-8",
    )
    assert run_cli(["roadmap", "sync"], cwd=repo) == 0


def test_verify_clean_repo_and_json_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_done_spec_with_owned_files(tmp_path)
    capsys.readouterr()

    assert run_cli(["verify", "--json"], cwd=tmp_path) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True
    assert payload["mode"] == "strict"
    assert payload["specs_checked"] == 1
    assert payload["findings"] == []

    # Roadmap drift fails in strict mode unless --no-roadmap is passed
    (tmp_path / "specs" / "ROADMAP.md").write_text("# stale\n", encoding="utf-8")
    assert run_cli(["verify"], cwd=tmp_path) == 1
    assert "roadmap_drift" in capsys.readouterr().out
    assert run_cli(["verify", "--no-roadmap"], cwd=tmp_path) == 0


def test_verify_staged_spec_drift_strict_vs_advisory_and_spec_update(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_git_repo(tmp_path)
    _seed_done_spec_with_owned_files(tmp_path)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)
    capsys.readouterr()

    # Stage an edit to owned src/auth.py without touching any spec -> strict fails with spec_drift
    (tmp_path / "src" / "auth.py").write_text(
        "def login() -> bool:\n    return False\n", encoding="utf-8"
    )
    subprocess.run(["git", "add", "src/auth.py"], cwd=tmp_path, check=True, capture_output=True)

    assert run_cli(["verify", "--staged"], cwd=tmp_path) == 1
    out_strict = capsys.readouterr().out
    assert "spec_drift" in out_strict
    assert "000001" in out_strict

    # Switch to advisory mode -> emits warning and exits 0
    cfg_path = tmp_path / "spechatch.project.yml"
    cfg_data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    cfg_data["mode"] = "advisory"
    cfg_path.write_text(yaml.safe_dump(cfg_data, sort_keys=False), encoding="utf-8")

    assert run_cli(["verify", "--staged"], cwd=tmp_path) == 0
    out_adv = capsys.readouterr().out
    assert "[WARN] [spec_drift]" in out_adv

    # Switch back to strict mode and also stage a spec update -> drift clears!
    cfg_data["mode"] = "strict"
    cfg_path.write_text(yaml.safe_dump(cfg_data, sort_keys=False), encoding="utf-8")
    spec_file = tmp_path / "specs" / "000001-auth-core" / "specification.md"
    spec_file.write_text(
        spec_file.read_text(encoding="utf-8") + "\n<!-- revised -->\n", encoding="utf-8"
    )
    subprocess.run(
        ["git", "add", "specs/000001-auth-core/specification.md"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    assert run_cli(["verify", "--staged"], cwd=tmp_path) == 0


def test_verify_contract_glob_and_zero_tests_executed_gate(tmp_path: Path) -> None:
    _seed_done_spec_with_owned_files(tmp_path)
    config = load_project_config(tmp_path / "spechatch.project.yml")

    # Contract glob pattern `src/contracts/*.py` triggers spec_drift
    report = verify_repository(
        config,
        tmp_path,
        changed_files=["src/contracts/auth_v1.py"],
    )
    assert report.passed is False
    assert any(f.code == "spec_drift" and f.spec_id == "000001" for f in report.findings)

    # Zero-test JUnit XML report triggers `zero_tests_executed` when run_linked=True
    fake_runner = tmp_path / "empty_junit_runner.py"
    fake_runner.write_text(
        "import sys, pathlib\n"
        "report = pathlib.Path(sys.argv[1])\n"
        'report.write_text(\'<testsuite tests="0" failures="0" errors="0"/>\', encoding=\'utf-8\')\n',
        encoding="utf-8",
    )
    cfg_path = tmp_path / "spechatch.project.yml"
    cfg_data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    cfg_data["tests"]["runners"]["pytest"] = {
        "command": f'"{sys.executable}" "{fake_runner}" {{report}} {{targets}}'
    }
    cfg_path.write_text(yaml.safe_dump(cfg_data, sort_keys=False), encoding="utf-8")

    config2 = load_project_config(cfg_path)
    report2 = verify_repository(config2, tmp_path, run_linked=True)
    assert report2.passed is False
    assert any(f.code == "zero_tests_executed" for f in report2.findings)
