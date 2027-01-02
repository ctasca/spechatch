"""Tests for orphan and unspecced code coverage detector (`spechatch verify --coverage`) (000159)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import DEFAULT_COVERAGE_IGNORE, load_project_config
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.verify import verify_repository


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_repo_with_historical_spec(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "covdemo"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Historical Auth", "--version", "0.1.0"], cwd=tmp_path) == 0
    hist_spec = tmp_path / "specs" / "000001-historical-auth" / "specification.md"
    hist_spec.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Historical Auth\n"
        "status: done\n"
        "version: 0.1.0\n"
        "created: '2027-01-01 10:00'\n"
        "updated: '2027-01-01 10:00'\n"
        "scope:\n"
        "  - src/auth.py\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n# 000001 — Historical Auth\n",
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "auth.py").write_text(
        "def auth() -> bool:\n    return True\n", encoding="utf-8"
    )
    (tmp_path / "src" / "billing.py").write_text(
        "def bill() -> int:\n    return 0\n", encoding="utf-8"
    )
    (tmp_path / "src" / "orphan.py").write_text(
        "def orphan() -> int:\n    return 0\n", encoding="utf-8"
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0

    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "config", "user.email", "dev@example.com")
    _git(tmp_path, "config", "user.name", "Test Dev")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: baseline")


def test_verify_config_defaults_and_off_mode(tmp_path: Path) -> None:
    """AC-1: VerifyConfig defaults to coverage='off' with polyglot coverage_ignore globs."""
    _init_repo_with_historical_spec(tmp_path)
    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    assert cfg.verify.coverage == "off"
    assert set(DEFAULT_COVERAGE_IGNORE).issubset(set(cfg.verify.coverage_ignore))

    report = verify_repository(cfg, tmp_path, diff_base="main")
    assert report.passed is True
    assert report.coverage is None


def test_verify_coverage_three_buckets_warn_strict_and_allow_orphan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-2 & AC-3: 3-bucket classification, warn vs strict exit codes, and --allow-orphan opt-out."""
    _init_repo_with_historical_spec(tmp_path)
    _git(tmp_path, "checkout", "-b", "feature/billing")

    # Add PR spec 000002 covering src/billing.py
    assert run_cli(["new", "spec", "Billing Updates", "--version", "0.2.0"], cwd=tmp_path) == 0
    pr_spec = tmp_path / "specs" / "000002-billing-updates" / "specification.md"
    pr_spec.write_text(
        "---\n"
        "id: '000002'\n"
        "kind: spec\n"
        "title: Billing Updates\n"
        "status: in_progress\n"
        "version: 0.2.0\n"
        "created: '2027-01-02 09:00'\n"
        "updated: '2027-01-02 09:00'\n"
        "scope:\n"
        "  - src/billing.py\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n# 000002 — Billing Updates\n",
        encoding="utf-8",
    )
    # Modify PR-covered, historical-covered, orphan, and ignored files
    (tmp_path / "src" / "billing.py").write_text(
        "def bill() -> int:\n    return 42\n", encoding="utf-8"
    )
    (tmp_path / "src" / "auth.py").write_text(
        "def auth() -> bool:\n    return True  # tweak\n", encoding="utf-8"
    )
    (tmp_path / "src" / "orphan.py").write_text(
        "def orphan() -> int:\n    return 99\n", encoding="utf-8"
    )
    (tmp_path / "README.md").write_text("# Updated docs\n", encoding="utf-8")
    (tmp_path / "uv.lock").write_text("# lock\n", encoding="utf-8")
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: mixed diff")
    capsys.readouterr()

    # AC-2 & AC-3 (warn mode): --coverage with verify.coverage='off' emits warning and exits 0
    rc_warn = run_cli(["verify", "--diff", "main", "--coverage", "--json"], cwd=tmp_path)
    assert rc_warn == 0
    payload = json.loads(capsys.readouterr().out)
    cov = payload["coverage"]
    assert cov is not None
    assert cov["mode"] == "warn"
    assert cov["covered_by_pr_spec"] == ["src/billing.py"]
    assert cov["covered_by_historical_spec"] == ["src/auth.py"]
    assert cov["orphan_files"] == ["src/orphan.py"]
    assert "README.md" in cov["ignored_files"]
    assert "uv.lock" in cov["ignored_files"]
    assert cov["total_source_files"] == 3
    assert cov["covered_count"] == 2
    assert cov["orphan_count"] == 1
    assert cov["coverage_pct"] == 66.7

    orphan_findings = [f for f in payload["findings"] if f["code"] == "unspecced_code_change"]
    assert len(orphan_findings) == 1
    assert orphan_findings[0]["severity"] == "warning"
    assert orphan_findings[0]["path"] == "src/orphan.py"
    assert orphan_findings[0]["expected"] == "matched by spec scope:"
    assert orphan_findings[0]["current"] == "orphan (no matching spec)"
    assert orphan_findings[0]["commit"] is not None

    # AC-3 (strict mode): verify.coverage='strict' elevates unspecced_code_change to error (exit 1)
    cfg_path = tmp_path / "spechatch.project.yml"
    cfg_path.write_text(
        cfg_path.read_text(encoding="utf-8") + "\nverify:\n  coverage: strict\n",
        encoding="utf-8",
    )
    capsys.readouterr()
    rc_strict = run_cli(["verify", "--diff", "main"], cwd=tmp_path)
    assert rc_strict == 1
    out_strict = capsys.readouterr().out
    assert "Coverage: 2/3 modified source files governed (66.7%), 1 orphan file(s)." in out_strict
    assert "unspecced_code_change" in out_strict

    # AC-3 (--allow-orphan): suppresses unspecced_code_change and exits 0 while preserving metrics
    rc_allow = run_cli(["verify", "--diff", "main", "--allow-orphan", "--json"], cwd=tmp_path)
    assert rc_allow == 0
    allow_payload = json.loads(capsys.readouterr().out)
    assert allow_payload["coverage"]["orphan_count"] == 1
    assert not [f for f in allow_payload["findings"] if f["code"] == "unspecced_code_change"]


def test_ci_pr_comment_and_mcp_verify_coverage(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-4 & AC-5: ci pr-comment, ci summary, and MCP spechatch_verify surface coverage cleanly."""
    _init_repo_with_historical_spec(tmp_path)
    _git(tmp_path, "checkout", "-b", "feature/orphan-only")
    (tmp_path / "src" / "orphan.py").write_text(
        "def orphan() -> int:\n    return 7\n", encoding="utf-8"
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: orphan edit")
    capsys.readouterr()

    # AC-4: ci pr-comment --coverage renders Spec Coverage line and orphan finding
    rc_pr = run_cli(["ci", "pr-comment", "--diff", "main", "--coverage"], cwd=tmp_path)
    assert rc_pr == 0
    pr_md = capsys.readouterr().out
    assert (
        "**Spec Coverage:** `0/1` modified source files governed (`0.0%`) · `1` orphan file(s)"
        in pr_md
    )
    assert "unspecced_code_change" in pr_md

    # AC-5: MCP toolset.verify(coverage=True) returns structured coverage payload
    toolset = SpechatchMCPToolset(tmp_path)
    mcp_res = toolset.verify(diff_base="main", coverage=True)
    assert mcp_res["passed"] is True
    assert mcp_res["coverage"]["orphan_files"] == ["src/orphan.py"]
    assert mcp_res["coverage"]["coverage_pct"] == 0.0


def test_verify_coverage_docs_only_diff_is_100_percent(tmp_path: Path) -> None:
    """Edge case: docs-only / lockfile-only diff reports 100.0% coverage and 0 orphans."""
    _init_repo_with_historical_spec(tmp_path)
    _git(tmp_path, "checkout", "-b", "docs/readme")
    (tmp_path / "README.md").write_text("# Docs only\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "docs: update readme")

    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    report = verify_repository(cfg, tmp_path, diff_base="main", coverage=True)
    assert report.passed is True
    assert report.coverage is not None
    assert report.coverage.total_source_files == 0
    assert report.coverage.orphan_count == 0
    assert report.coverage.coverage_pct == 100.0
