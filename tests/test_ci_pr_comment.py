"""Tests for deterministic PR summary comment (`spechatch ci pr-comment`) (000156)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from spechatch.ci_pr_comment import (
    STICKY_PR_COMMENT_MARKER,
    PRCommentReport,
    build_pr_comment_report,
    render_pr_comment_markdown,
)
from spechatch.cli import run_cli
from spechatch.config import load_project_config


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_git_repo(cwd: Path) -> None:
    _git(cwd, "init", "-b", "main")
    _git(cwd, "config", "user.email", "dev@example.com")
    _git(cwd, "config", "user.name", "Test Dev")


def _setup_project_with_base_commit(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    _init_git_repo(tmp_path)
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "auth.py").write_text(
        "def login() -> bool:\n    return True\n", encoding="utf-8"
    )
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests" / "test_auth.py").write_text(
        "def test_login() -> None:\n    assert True\n", encoding="utf-8"
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: initial commit")


def test_pr_comment_full_diff_with_specs_decisions_lessons_and_footer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-1: Touched specs (Points + ACs), DEC-*, LL-*, HEAD SHA, sticky marker, and default footer."""
    _setup_project_with_base_commit(tmp_path)
    _git(tmp_path, "checkout", "-b", "feature/auth")

    assert run_cli(["new", "spec", "Auth | Flow", "--version", "0.2.0"], cwd=tmp_path) == 0
    spec_file = tmp_path / "specs" / "000001-auth-flow" / "specification.md"
    spec_file.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: 'Auth | Flow'\n"
        "status: in_progress\n"
        "version: 0.2.0\n"
        "estimate: 5\n"
        "created: '2027-01-01 10:00'\n"
        "updated: '2027-01-01 10:00'\n"
        "scope:\n"
        "  - src/auth.py\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n"
        "# 000001 — Auth | Flow\n\n"
        "## Acceptance Criteria\n\n"
        "- [x] **AC-1:** **GIVEN** valid user, **WHEN** login runs, **THEN** returns True.\n"
        "- [ ] **AC-2:** **GIVEN** invalid user, **WHEN** login runs, **THEN** raises error.\n",
        encoding="utf-8",
    )

    dec_dir = tmp_path / "specs" / "decisions"
    dec_dir.mkdir(parents=True, exist_ok=True)
    (dec_dir / "DEC-0001-auth-tokens.md").write_text(
        "---\n"
        "id: DEC-0001\n"
        "status: active\n"
        "choice: Use Argon2id for password hashing\n"
        "rejected:\n"
        "  - Plain SHA-256\n"
        "reason: Resistant to GPU brute-force.\n"
        "scope:\n"
        "  - src/auth.py\n"
        "---\n\n# DEC-0001\n",
        encoding="utf-8",
    )

    lessons_dir = tmp_path / "specs" / "lessons"
    lessons_dir.mkdir(parents=True, exist_ok=True)
    (lessons_dir / "LL-0001-auth-edge.md").write_text(
        "---\n"
        "id: LL-0001\n"
        "title: Always validate token expiry in UTC\n"
        "status: active\n"
        "severity: high\n"
        "scope:\n"
        "  - src/auth.py\n"
        "---\n\n# LL-0001\n",
        encoding="utf-8",
    )

    (tmp_path / "src" / "auth.py").write_text(
        "def login() -> bool:\n    return True  # updated\n", encoding="utf-8"
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat(auth): update login")
    head_sha = _git(tmp_path, "rev-parse", "--short", "HEAD")
    capsys.readouterr()

    rc = run_cli(["ci", "pr-comment", "--diff", "main"], cwd=tmp_path)
    assert rc == 0
    out = capsys.readouterr().out

    assert out.startswith(STICKY_PR_COMMENT_MARKER + "\n")
    assert "## SpecHatch PR Verification —" in out
    assert f"`{head_sha}`" in out
    assert "`000001`" in out
    assert "Auth \\| Flow" in out
    assert "`5`" in out
    assert "`1/2`" in out
    assert "### Governed Architectural Decisions (`DEC-*`)" in out
    assert "`DEC-0001`" in out
    assert "Use Argon2id for password hashing" in out
    assert "### Governed Lessons Learned (`LL-*`)" in out
    assert "`LL-0001`" in out
    assert "Always validate token expiry in UTC" in out
    assert "Verified by [SpecHatch](https://spechatch.dev)" in out
    assert "### Security Audit" not in out


def test_pr_comment_findings_collapsible_and_lint_tests(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-2: Verification errors/warnings render inside collapsible <details> with expected/current."""
    _setup_project_with_base_commit(tmp_path)
    _git(tmp_path, "checkout", "-b", "feature/bad-spec")

    assert run_cli(["new", "spec", "Broken Spec", "--version", "0.2.0"], cwd=tmp_path) == 0
    spec_file = tmp_path / "specs" / "000001-broken-spec" / "specification.md"
    spec_file.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Broken Spec\n"
        "status: clarified\n"
        "version: 0.2.0\n"
        "created: '2027-01-01 10:00'\n"
        "updated: '2027-01-01 10:00'\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n"
        "# 000001 — Broken Spec\n\n"
        "[NEEDS CLARIFICATION: missing timeout]\n",
        encoding="utf-8",
    )
    # Intentionally skip roadmap sync to trigger roadmap_drift (with expected/current)
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: broken spec")
    capsys.readouterr()

    rc = run_cli(["ci", "pr-comment", "--diff", "main", "--lint-tests"], cwd=tmp_path)
    assert rc == 1
    out = capsys.readouterr().out
    assert "❌ FAIL" in out
    assert "<details>" in out
    assert "<summary>Verification Findings" in out
    assert "</details>" in out
    assert "expected=" in out
    assert "current=" in out


def test_pr_comment_include_security_opt_in_and_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-3: --include-security runs offline security audit, renders redacted findings, and affects exit code."""
    _setup_project_with_base_commit(tmp_path)
    _git(tmp_path, "checkout", "-b", "feature/sec")

    # Without --include-security, no security section is rendered
    capsys.readouterr()
    rc_default = run_cli(["ci", "pr-comment", "--diff", "main"], cwd=tmp_path)
    assert rc_default == 0
    assert "### Security Audit" not in capsys.readouterr().out

    # With --include-security on clean repo -> Security Audit Passed
    rc_clean = run_cli(["ci", "pr-comment", "--diff", "main", "--include-security"], cwd=tmp_path)
    assert rc_clean == 0
    clean_out = capsys.readouterr().out
    assert "### Security Audit — ✅ Passed" in clean_out

    # Introduce a hardcoded secret to trigger a high-severity security finding
    fake_tok = "ghp_" + "A" * 36
    (tmp_path / "src" / "leak.py").write_text(f'TOKEN = "{fake_tok}"\n', encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: add sample leak")
    capsys.readouterr()

    rc_fail = run_cli(["ci", "pr-comment", "--diff", "main", "--include-security"], cwd=tmp_path)
    assert rc_fail == 1
    fail_out = capsys.readouterr().out
    assert "❌ FAIL" in fail_out
    assert "### Security Audit — ❌ Failed" in fail_out
    assert "<summary>Security Findings" in fail_out
    # Raw secret must never be echoed unredacted
    assert fake_tok not in fail_out


def test_pr_comment_no_footer_json_and_output_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-4: --no-footer omits footer, --json matches PRCommentReport, -o writes file silently."""
    _setup_project_with_base_commit(tmp_path)
    capsys.readouterr()

    # --no-footer + -o
    out_file = tmp_path / "nested" / "comment.md"
    rc_file = run_cli(
        ["ci", "pr-comment", "--diff", "main", "--no-footer", "-o", str(out_file)],
        cwd=tmp_path,
    )
    assert rc_file == 0
    assert capsys.readouterr().out == ""
    assert out_file.is_file()
    md = out_file.read_text(encoding="utf-8")
    assert md.startswith(STICKY_PR_COMMENT_MARKER + "\n")
    assert "Verified by [SpecHatch]" not in md
    assert "_No specs touched in this diff._" in md

    # --json round-trip
    rc_json = run_cli(["ci", "pr-comment", "--diff", "main", "--json"], cwd=tmp_path)
    assert rc_json == 0
    raw_json = capsys.readouterr().out
    parsed = PRCommentReport.model_validate(json.loads(raw_json))
    assert parsed.project == "demo"
    assert parsed.verdict == "PASS"
    assert parsed.passed is True
    assert parsed.security is None


def test_pr_comment_invalid_diff_ref_returns_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Invalid --diff ref exits 1 with clear stderr error."""
    _setup_project_with_base_commit(tmp_path)
    capsys.readouterr()

    rc = run_cli(["ci", "pr-comment", "--diff", "nonexistent-ref-xyz"], cwd=tmp_path)
    assert rc == 1
    assert "Error:" in capsys.readouterr().err


def test_pr_comment_warn_verdict_exits_zero(tmp_path: Path) -> None:
    """Warnings-only report yields verdict='WARN' while passed=True."""
    _setup_project_with_base_commit(tmp_path)
    (tmp_path / "specs" / "ROADMAP.md").write_text("# stale roadmap\n", encoding="utf-8")
    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    cfg = cfg.model_copy(update={"mode": "advisory"})
    report = build_pr_comment_report(cfg, tmp_path, diff_base="main")
    assert report.passed is True
    assert report.warning_count >= 1
    assert report.verdict == "WARN"
    md = render_pr_comment_markdown(report)
    assert "⚠️ WARN" in md
