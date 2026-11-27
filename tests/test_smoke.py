from __future__ import annotations

import pytest

from spechatch import main


def test_main_prints_greeting(capsys: pytest.CaptureFixture[str]) -> None:
    main()
    captured = capsys.readouterr()
    assert "spechatch" in captured.out
