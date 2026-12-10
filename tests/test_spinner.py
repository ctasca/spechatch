"""Tests for Spec 000071 — CLI progress spinner with elapsed timer on stderr."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.settings import load_settings
from spechatch.spinner import Spinner, cli_spinner, should_enable_spinner


class _FakeTTY(io.StringIO):
    """In-memory stream simulating an interactive terminal with configurable encoding."""

    def __init__(self, *, tty: bool = True, encoding: str = "utf-8") -> None:
        super().__init__()
        self._tty = tty
        self._encoding = encoding

    @property
    def encoding(self) -> str:
        return self._encoding

    def isatty(self) -> bool:
        return self._tty


def test_spinner_renders_braille_updates_and_clears_on_exit(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-1: Renders animated frames + elapsed seconds to stderr, updates message, clears on exit."""
    tty = _FakeTTY(tty=True, encoding="utf-8")
    with Spinner("Searching skills...", stream=tty, enabled=True, interval=0.015) as sp:
        time.sleep(0.05)
        sp.update("Scanning 42 skills...")
        time.sleep(0.05)
        assert sp.active is True

    assert sp.active is False
    output = tty.getvalue()
    assert "Searching skills..." in output
    assert "Scanning 42 skills..." in output
    assert "(0s)" in output
    assert any(ch in output for ch in ("⠋", "⠙", "⠹", "⠸"))
    # Line cleared cleanly on exit
    assert output.endswith("\r")
    # Nothing leaked to real stdout
    captured = capsys.readouterr()
    assert captured.out == ""


def test_spinner_clears_cleanly_on_exception() -> None:
    """AC-1: Teardown stops thread and clears spinner line even when body raises."""
    tty = _FakeTTY(tty=True, encoding="utf-8")
    sp: Spinner | None = None
    with (
        pytest.raises(RuntimeError, match="boom"),
        Spinner("Working...", stream=tty, enabled=True, interval=0.015) as active_sp,
    ):
        sp = active_sp
        time.sleep(0.04)
        raise RuntimeError("boom")

    assert sp is not None
    assert sp.active is False
    assert tty.getvalue().endswith("\r")


def test_spinner_disabled_in_non_tty_ci_dumb_term_and_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """AC-2 & AC-4: Silent no-op for non-TTY, CI=true, TERM=dumb, and SPECHATCH_NO_SPINNER=true."""
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("TERM", raising=False)
    monkeypatch.delenv("SPECHATCH_NO_SPINNER", raising=False)

    non_tty = _FakeTTY(tty=False, encoding="utf-8")
    assert should_enable_spinner(stream=non_tty) is False
    with cli_spinner("No-op", cwd=tmp_path, stream=non_tty, interval=0.01):
        time.sleep(0.03)
    assert non_tty.getvalue() == ""

    tty = _FakeTTY(tty=True, encoding="utf-8")
    monkeypatch.setenv("CI", "true")
    assert should_enable_spinner(stream=tty) is False
    monkeypatch.delenv("CI", raising=False)

    monkeypatch.setenv("TERM", "dumb")
    assert should_enable_spinner(stream=tty) is False
    monkeypatch.delenv("TERM", raising=False)

    monkeypatch.setenv("SPECHATCH_NO_SPINNER", "true")
    settings = load_settings(cwd=tmp_path)
    assert settings.no_spinner is True
    with cli_spinner("Disabled by setting", cwd=tmp_path, stream=tty, interval=0.01):
        time.sleep(0.03)
    assert tty.getvalue() == ""


def test_spinner_ascii_fallback_on_non_utf8_stream() -> None:
    """AC-3: Falls back to ASCII frames on legacy Windows cp1252 encoding."""
    tty = _FakeTTY(tty=True, encoding="cp1252")
    with Spinner("Downloading...", stream=tty, enabled=True, interval=0.015):
        time.sleep(0.05)

    output = tty.getvalue()
    assert "Downloading..." in output
    assert any(ch in output for ch in ("|", "/", "-", "\\"))
    assert "⠋" not in output
    # Ensure entire output is encodable as cp1252 without UnicodeEncodeError
    output.encode("cp1252")


def test_cli_agents_market_search_uses_spinner(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-5: Long-running CLI commands invoke cli_spinner without breaking stdout/--json."""
    assert run_cli(["init", "--project", "spinner-demo"], cwd=tmp_path) == 0
    capsys.readouterr()

    spinner_messages: list[str] = []
    real_cli_spinner = cli_spinner

    def _spy_spinner(message: str, **kwargs: object) -> Spinner:
        spinner_messages.append(message)
        return real_cli_spinner(message, enabled=False)

    monkeypatch.setattr("spechatch.cli.cli_spinner", _spy_spinner)
    monkeypatch.setattr(
        "spechatch.agents_market.search_market_skills",
        lambda config, query, sources=None: [],
    )

    rc = run_cli(
        [
            "agents",
            "market",
            "search",
            "--source",
            "sickn33/agentic-awesome-skills",
            "react",
            "--json",
        ],
        cwd=tmp_path,
    )
    assert rc == 0
    assert capsys.readouterr().out.strip() == "[]"
    assert any("sickn33/agentic-awesome-skills" in m and "react" in m for m in spinner_messages)
