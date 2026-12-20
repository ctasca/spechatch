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


def _enable_live_spec_drift(repo: Path, *, strict_scope: bool = False) -> None:
    cfg_path = repo / "spechatch.project.yml"
    cfg_data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    cfg_data["verify"] = {"live_spec_drift": True, "strict_scope": strict_scope}
    cfg_path.write_text(yaml.safe_dump(cfg_data, sort_keys=False), encoding="utf-8")


def test_living_spec_drift_opt_in_diff_and_suppression(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """000113 (AC-1, AC-2, AC-5): opt-in living_spec_drift via --diff <base> and --staged."""
    _init_git_repo(tmp_path)
    assert run_cli(["init", "--project", "payapp"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Payments Core"], cwd=tmp_path) == 0
    (tmp_path / "src" / "payments").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "payments" / "refund.py").write_text(
        "def refund(): return 1\n", encoding="utf-8"
    )
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests" / "test_refund.py").write_text(
        "def test_ok(): assert True\n", encoding="utf-8"
    )

    spec_file = tmp_path / "specs" / "000001-payments-core" / "specification.md"
    spec_file.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Payments Core\n"
        "status: done\n"
        "version: 0.1.0\n"
        "created: 2026-12-20 10:00\n"
        "updated: 2026-12-20 10:00\n"
        "scope:\n"
        "  - src/payments/**\n"
        "tests:\n"
        "  required: true\n"
        "  pytest:\n"
        "    - tests/test_refund.py\n"
        "---\n\n"
        "# 000001 — Payments Core\n",
        encoding="utf-8",
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "checkout", "-b", "feat/refund-tweak"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    # Modify src/payments/refund.py in a new branch commit without updating any spec
    (tmp_path / "src" / "payments" / "refund.py").write_text(
        "def refund(): return 2\n", encoding="utf-8"
    )
    subprocess.run(
        ["git", "add", "src/payments/refund.py"], cwd=tmp_path, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "commit", "-m", "tweak refund"], cwd=tmp_path, check=True, capture_output=True
    )
    capsys.readouterr()

    # AC-5: Default verify.live_spec_drift=false -> no living_spec_drift emitted
    assert run_cli(["verify", "--diff", "HEAD~1", "--json"], cwd=tmp_path) == 0
    off_payload = json.loads(capsys.readouterr().out)
    assert off_payload["passed"] is True
    assert not any(f["code"] == "living_spec_drift" for f in off_payload["findings"])

    # AC-1: Enable verify.live_spec_drift=true -> fails with living_spec_drift
    _enable_live_spec_drift(tmp_path)
    assert run_cli(["verify", "--diff", "HEAD~1", "--json"], cwd=tmp_path) == 1
    on_payload = json.loads(capsys.readouterr().out)
    assert on_payload["passed"] is False
    assert any(
        f["code"] == "living_spec_drift"
        and f["spec_id"] == "000001"
        and f["path"] == "src/payments/refund.py"
        for f in on_payload["findings"]
    )

    # AC-2: Including a spec update in the diff clears living_spec_drift
    spec_file.write_text(
        spec_file.read_text(encoding="utf-8") + "\n<!-- revised -->\n", encoding="utf-8"
    )
    subprocess.run(["git", "add", str(spec_file)], cwd=tmp_path, check=True, capture_output=True)
    assert run_cli(["verify", "--staged", "--diff", "HEAD~1", "--json"], cwd=tmp_path) == 0
    cleared = json.loads(capsys.readouterr().out)
    assert not any(f["code"] == "living_spec_drift" for f in cleared["findings"])

    # Invalid --diff ref fails cleanly with exit code 1
    assert run_cli(["verify", "--diff", "nonexistent-ref-xyz"], cwd=tmp_path) == 1


def test_spec_scope_creep_team_safety_and_non_implementation_kinds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """000113 (AC-3, AC-4, AC-6, AC-7): scope creep, housekeeping exclusions, team safety, and kind boundaries."""
    assert run_cli(["init", "--project", "teamapp"], cwd=tmp_path) == 0
    _enable_live_spec_drift(tmp_path)

    # Active spec 000001 with narrow scope
    assert run_cli(["new", "spec", "Refund Flow"], cwd=tmp_path) == 0
    spec1 = tmp_path / "specs" / "000001-refund-flow" / "specification.md"
    spec1.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Refund Flow\n"
        "status: in_progress\n"
        "created: 2026-12-20 10:00\n"
        "updated: 2026-12-20 10:00\n"
        "scope:\n"
        "  - src/payments/**\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n"
        "# 000001 — Refund Flow\n",
        encoding="utf-8",
    )

    # Active epic (no scope), done nice-to-have, and wont_fix spec must NOT interfere (AC-7)
    assert run_cli(["new", "epic", "Payments Initiative"], cwd=tmp_path) == 0
    epic1 = tmp_path / "specs" / "epics" / "E-0001-payments-initiative" / "EPIC.md"
    epic1.write_text(
        epic1.read_text(encoding="utf-8").replace("status: draft", "status: in_progress"),
        encoding="utf-8",
    )

    assert run_cli(["new", "nice-to-have", "Nice Idea"], cwd=tmp_path) == 0
    nth1 = tmp_path / "specs" / "nice-to-have" / "NTH-0001-nice-idea.md"
    nth1.write_text(
        "---\n"
        "id: NTH-0001\n"
        "kind: nice-to-have\n"
        "title: Nice Idea\n"
        "status: done\n"
        "created: 2026-12-20 10:00\n"
        "updated: 2026-12-20 10:00\n"
        "scope:\n"
        "  - src/auth/**\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n"
        "# NTH-0001 — Nice Idea\n",
        encoding="utf-8",
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    config = load_project_config(tmp_path / "spechatch.project.yml")

    # AC-3 & AC-7: Unrelated edit to src/auth/tokens.py triggers spec_scope_creep warning (not living_spec_drift from NTH-0001)
    rep_warn = verify_repository(
        config,
        tmp_path,
        changed_files=["src/payments/refund.py", "src/auth/tokens.py"],
    )
    assert rep_warn.passed is True
    assert not any(f.code == "living_spec_drift" for f in rep_warn.findings)
    creep = [f for f in rep_warn.findings if f.code == "spec_scope_creep"]
    assert len(creep) == 1
    assert creep[0].severity == "warning"
    assert creep[0].path == "src/auth/tokens.py"

    # AC-3: --strict-scope elevates spec_scope_creep to error
    rep_strict = verify_repository(
        config,
        tmp_path,
        changed_files=["src/payments/refund.py", "src/auth/tokens.py"],
        strict_scope=True,
    )
    assert rep_strict.passed is False
    assert any(f.code == "spec_scope_creep" and f.severity == "error" for f in rep_strict.findings)

    # AC-4: Housekeeping files (tests, docs, .github, Makefile, pyproject.toml, uv.lock, README, CHANGELOG) never trigger scope creep
    rep_clean = verify_repository(
        config,
        tmp_path,
        changed_files=[
            "src/payments/refund.py",
            "tests/test_refund.py",
            "specs/000001-refund-flow/specification.md",
            "docs/getting-started.md",
            ".github/workflows/ci.yml",
            "Makefile",
            "pyproject.toml",
            "uv.lock",
            "README.md",
            "CHANGELOG.md",
        ],
        strict_scope=True,
    )
    assert rep_clean.passed is True
    assert not any(f.code == "spec_scope_creep" for f in rep_clean.findings)

    # AC-6: Team safety — adding an unscoped active spec for Bob skips automatic scope-creep unless --spec is passed
    assert run_cli(["new", "spec", "Auth Refresh"], cwd=tmp_path) == 0
    spec2 = tmp_path / "specs" / "000002-auth-refresh" / "specification.md"
    spec2.write_text(
        spec2.read_text(encoding="utf-8").replace("status: draft", "status: in_progress"),
        encoding="utf-8",
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0

    rep_team = verify_repository(
        config,
        tmp_path,
        changed_files=["src/auth/tokens.py"],
        strict_scope=True,
    )
    assert rep_team.passed is True
    assert not any(f.code == "spec_scope_creep" for f in rep_team.findings)

    # Explicit --spec 000001 still checks strictly against 000001's scope
    rep_explicit = verify_repository(
        config,
        tmp_path,
        changed_files=["src/auth/tokens.py"],
        spec_id="000001",
        strict_scope=True,
    )
    assert rep_explicit.passed is False
    assert any(
        f.code == "spec_scope_creep" and f.spec_id == "000001" for f in rep_explicit.findings
    )
    capsys.readouterr()


def test_living_spec_drift_suppressed_by_active_spec_and_deduplicated(tmp_path: Path) -> None:
    """000113 (AC-6): Multi-commit branch safety + files/scope deduplication."""
    assert run_cli(["init", "--project", "dedup"], cwd=tmp_path) == 0
    _enable_live_spec_drift(tmp_path)
    assert run_cli(["new", "spec", "Core Mod"], cwd=tmp_path) == 0
    s1 = tmp_path / "specs" / "000001-core-mod" / "specification.md"
    s1.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Core Mod\n"
        "status: done\n"
        "version: 0.1.0\n"
        "created: 2026-12-20 10:00\n"
        "updated: 2026-12-20 10:00\n"
        "files:\n"
        "  - src/core/engine.py\n"
        "scope:\n"
        "  - src/core/**\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n"
        "# 000001 — Core Mod\n",
        encoding="utf-8",
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    config = load_project_config(tmp_path / "spechatch.project.yml")

    # Deduplication: src/core/engine.py matches both files: and scope: -> only spec_drift emitted (no duplicate)
    rep_dedup = verify_repository(config, tmp_path, changed_files=["src/core/engine.py"])
    assert sum(1 for f in rep_dedup.findings if f.path == "src/core/engine.py") == 1
    assert any(f.code == "spec_drift" for f in rep_dedup.findings)

    # Active spec covering src/core/** suppresses living_spec_drift on src/core/helper.py
    assert run_cli(["new", "spec", "Core Extension"], cwd=tmp_path) == 0
    s2 = tmp_path / "specs" / "000002-core-extension" / "specification.md"
    s2.write_text(
        "---\n"
        "id: '000002'\n"
        "kind: spec\n"
        "title: Core Extension\n"
        "status: in_progress\n"
        "created: 2026-12-20 10:00\n"
        "updated: 2026-12-20 10:00\n"
        "scope:\n"
        "  - src/core/**\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n"
        "# 000002 — Core Extension\n",
        encoding="utf-8",
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    rep_suppressed = verify_repository(config, tmp_path, changed_files=["src/core/helper.py"])
    assert not any(f.code == "living_spec_drift" for f in rep_suppressed.findings)
