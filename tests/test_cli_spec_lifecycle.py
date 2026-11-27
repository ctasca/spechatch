from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli


def test_cli_full_local_spec_lifecycle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert run_cli(["new", "spec", "User Profiles", "--milestone", "v0.1.0"], cwd=tmp_path) == 0
    out_new = capsys.readouterr().out
    assert "Created spec 000001" in out_new

    assert run_cli(["new", "bugfix", "Fix Cache Key", "--offline"], cwd=tmp_path) == 0
    out_bug = capsys.readouterr().out
    assert "DRAFT-" in out_bug

    assert run_cli(["test"], cwd=tmp_path) == 0
    out_test = capsys.readouterr().out
    assert "[PASS] 000001" in out_test
    assert "2 passed, 0 failed" in out_test

    # Before roadmap sync, diff returns exit code 1
    assert run_cli(["roadmap", "diff"], cwd=tmp_path) == 1
    capsys.readouterr()

    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    assert "Updated specs/ROADMAP.md" in capsys.readouterr().out

    # After sync, diff returns exit code 0
    assert run_cli(["roadmap", "diff"], cwd=tmp_path) == 0
    assert "up to date" in capsys.readouterr().out


def test_cli_new_unknown_kind_returns_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert run_cli(["new", "invalid-kind", "Oops"], cwd=tmp_path) == 1
    assert "Unknown spec kind" in capsys.readouterr().err
