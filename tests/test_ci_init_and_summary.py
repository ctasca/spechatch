from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from spechatch.ci_init import (
    PR_COMMENT_MARKER,
    build_ci_summary,
    count_acceptance_criteria,
    render_ci_summary_markdown,
)
from spechatch.cli import run_cli
from spechatch.config import load_project_config


def test_ci_init_scaffolds_valid_github_workflow_and_respects_force(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    capsys.readouterr()

    rc = run_cli(["ci", "init"], cwd=tmp_path)
    assert rc == 0
    out = capsys.readouterr().out
    assert ".github/workflows/spechatch-verify.yml" in out

    wf_path = tmp_path / ".github" / "workflows" / "spechatch-verify.yml"
    assert wf_path.is_file()
    raw = wf_path.read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)
    assert parsed["name"] == "Spechatch Verify"
    assert parsed["permissions"]["contents"] == "read"
    assert parsed["permissions"]["pull-requests"] == "write"
    assert "<!-- spechatch:pr-comment -->" in raw
    assert "uvx spechatch ci pr-comment" in raw
    assert "--lint-tests" in raw
    assert "--include-security" in raw
    assert "GITHUB_STEP_SUMMARY" in raw
    assert "catch (err)" in raw

    # Second run without --force refuses to overwrite
    rc_dup = run_cli(["ci", "init"], cwd=tmp_path)
    assert rc_dup == 1
    assert "--force" in capsys.readouterr().err

    # With --force succeeds
    assert run_cli(["ci", "init", "--force"], cwd=tmp_path) == 0


def test_ci_init_dry_run_and_flags(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    capsys.readouterr()

    rc = run_cli(
        [
            "ci",
            "init",
            "--branches",
            "main",
            "--python-version",
            "3.12",
            "--no-remote",
            "--no-pr-comment",
            "--dry-run",
        ],
        cwd=tmp_path,
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert not (tmp_path / ".github" / "workflows" / "spechatch-verify.yml").exists()

    parsed = yaml.safe_load(out)
    assert parsed["permissions"] == {"contents": "read"}
    assert "pull-requests" not in parsed["permissions"]
    assert "SPECHATCH_API_KEY" not in out
    assert "actions/github-script" not in out
    assert 'python-version: "3.12"' in out
    assert "branches: [main]" in out


def test_ci_summary_markdown_json_and_ac_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "User Login", "--version", "0.1.0"], cwd=tmp_path) == 0
    spec_file = tmp_path / "specs" / "000001-user-login" / "specification.md"
    spec_file.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: User Login\n"
        "status: in_progress\n"
        "version: 0.1.0\n"
        "created: '2026-12-03 12:00'\n"
        "updated: '2026-12-03 12:00'\n"
        "tests:\n"
        "  required: false\n"
        "---\n\n"
        "# 000001 — User Login\n\n"
        "## Acceptance Criteria\n\n"
        "- [x] **AC-1:** **GIVEN** valid creds, **WHEN** logging in, **THEN** succeeds.\n"
        "- [ ] **AC-2:** **GIVEN** bad creds, **WHEN** logging in, **THEN** returns 401.\n",
        encoding="utf-8",
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert count_acceptance_criteria(spec_file) == (1, 2)

    # Markdown output to file
    out_md = tmp_path / "summary.md"
    rc_md = run_cli(["ci", "summary", "--markdown", "-o", str(out_md)], cwd=tmp_path)
    assert rc_md == 0
    md_text = out_md.read_text(encoding="utf-8")
    assert PR_COMMENT_MARKER in md_text
    assert "✅ Passed" in md_text
    assert "`000001`" in md_text
    assert "`1/2`" in md_text

    # JSON output to stdout
    rc_json = run_cli(["ci", "summary", "--json"], cwd=tmp_path)
    assert rc_json == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True
    assert payload["project"] == "demo"
    assert payload["specs_checked"] == 1
    assert payload["touched_specs"][0]["ac_done"] == 1
    assert payload["touched_specs"][0]["ac_total"] == 2

    # Failing strict verification (clarified spec with unresolved ambiguity) returns exit code 1
    spec_file.write_text(
        spec_file.read_text(encoding="utf-8").replace("status: in_progress", "status: clarified")
        + "\n[NEEDS CLARIFICATION: token TTL]\n",
        encoding="utf-8",
    )
    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    summary = build_ci_summary(cfg, tmp_path)
    assert summary.passed is False
    assert summary.findings
    rendered_fail = render_ci_summary_markdown(summary)
    assert "❌ Failed" in rendered_fail
    assert run_cli(["ci", "summary", "--markdown"], cwd=tmp_path) == 1


def test_ci_init_pins_actions_by_sha_and_avoids_inline_base_ref(tmp_path: Path) -> None:
    """000129 (AC-4): Generated CI workflow pins all actions by 40-char SHA, uses env:, and adds concurrency."""
    import re

    import yaml

    assert run_cli(["init", "--project", "cidemo"], cwd=tmp_path) == 0
    assert run_cli(["ci", "init"], cwd=tmp_path) == 0
    wf_path = tmp_path / ".github" / "workflows" / "spechatch-verify.yml"
    raw = wf_path.read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)

    assert "concurrency" in parsed
    assert parsed["concurrency"]["cancel-in-progress"] is True
    assert "${{ github.base_ref }}" not in raw.split("run: |", 1)[1].split("      - name:", 1)[0]
    assert "BASE_REF: ${{ github.base_ref }}" in raw

    sha_re = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
    steps = parsed["jobs"]["spechatch-verify"]["steps"]
    uses_refs = [s["uses"] for s in steps if "uses" in s]
    assert len(uses_refs) == 3
    for ref in uses_refs:
        assert sha_re.match(ref), f"Unpinned action in generated workflow: {ref}"
