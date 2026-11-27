from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli


def test_cli_skills_and_rules_sync_and_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert run_cli(["skills", "list"], cwd=tmp_path) == 0
    out = capsys.readouterr().out
    assert "missing" in out
    assert "spechatch-driven-development" in out

    assert run_cli(["skills", "sync"], cwd=tmp_path) == 0
    capsys.readouterr()
    assert (tmp_path / ".agents" / "skills" / "spechatch-driven-development" / "SKILL.md").is_file()

    assert run_cli(["rules", "sync"], cwd=tmp_path) == 0
    capsys.readouterr()
    assert (tmp_path / ".agents" / "rules" / "spechatch-spec-first.md").is_file()
    assert (tmp_path / ".cursor" / "rules" / "spechatch-spec-first.mdc").is_file()

    assert run_cli(["agents", "list"], cwd=tmp_path) == 0
    out_all = capsys.readouterr().out
    assert "[skill]" in out_all
    assert "[rule ]" in out_all
    assert "synced" in out_all


def test_cli_agents_sync_dry_run_and_missing_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Missing config exits 1
    assert run_cli(["agents", "sync"], cwd=tmp_path) == 1
    err = capsys.readouterr().err
    assert "spechatch init" in err

    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert run_cli(["agents", "sync", "--dry-run"], cwd=tmp_path) == 0
    out = capsys.readouterr().out
    assert "[dry-run]" in out
    assert not (tmp_path / ".agents").exists()


def test_cli_unknown_skill_returns_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = tmp_path / "spechatch.project.yml"
    cfg.write_text(
        "schema_version: 1\nproject: demo\nagents:\n  skills:\n    - bad-skill\n",
        encoding="utf-8",
    )
    assert run_cli(["skills", "sync"], cwd=tmp_path) == 1
    err = capsys.readouterr().err
    assert "Unknown bundled skill" in err
