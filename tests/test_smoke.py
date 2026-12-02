from __future__ import annotations

import pytest

from spechatch.cli import run_cli


def test_cli_help_runs_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = run_cli([])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "spechatch" in captured.out
