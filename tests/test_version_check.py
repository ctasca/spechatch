"""Tests for Spec 000141 — Install-Aware Version Update Checks in Doctor, Status, and MCP Context."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from spechatch.cli import run_cli
from spechatch.doctor import run_doctor
from spechatch.settings import get_settings
from spechatch.version_check import (
    InstallInfo,
    check_for_update,
    detect_install_info,
    format_cli_update_nudge,
    parse_stable_semver,
)


def test_detect_install_info_editable_uv_tool_pipx_and_pip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-1: PEP 610 editable install, uv-tool, pipx, and pip each produce the right upgrade hint."""

    class _FakeDist:
        def __init__(self, payload: str | None) -> None:
            self._payload = payload

        def read_text(self, filename: str) -> str | None:
            return self._payload if filename == "direct_url.json" else None

    # Editable install via uv tool install --editable "/Users/dev/spechatch[...]"
    editable_json = json.dumps(
        {"dir_info": {"editable": True}, "url": "file:///Users/dev/spechatch"}
    )
    monkeypatch.setattr(
        "spechatch.version_check.importlib.metadata.distribution",
        lambda _name: _FakeDist(editable_json),
    )
    ed = detect_install_info(sys_prefix="/Users/dev/.local/share/uv/tools/spechatch")
    assert ed.method == "editable"
    assert ed.editable is True
    assert ed.source_path == "/Users/dev/spechatch"
    assert "git -C /Users/dev/spechatch pull" in ed.upgrade_command
    assert "uv tool upgrade" not in ed.upgrade_command

    # Non-editable uv tool install
    monkeypatch.setattr(
        "spechatch.version_check.importlib.metadata.distribution",
        lambda _name: _FakeDist(None),
    )
    uv_info = detect_install_info(sys_prefix="/Users/dev/.local/share/uv/tools/spechatch")
    assert uv_info.method == "uv-tool"
    assert uv_info.editable is False
    assert uv_info.upgrade_command == "uv tool upgrade spechatch"

    # pipx install
    pipx_info = detect_install_info(sys_prefix="/Users/dev/.local/pipx/venvs/spechatch")
    assert pipx_info.method == "pipx"
    assert pipx_info.upgrade_command == "pipx upgrade spechatch"

    # Generic pip/venv install
    pip_info = detect_install_info(sys_prefix="/Users/dev/project/.venv")
    assert pip_info.method == "pip"
    assert pip_info.upgrade_command == "pip install -U spechatch"


def test_check_for_update_cache_offline_prerelease_and_opt_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-1 & AC-2: 24h cache avoids network, offline fails silently, prereleases ignored, opt-out works."""
    assert parse_stable_semver("0.129.0") == (0, 129, 0)
    assert parse_stable_semver("0.130.0a1") is None
    assert parse_stable_semver("0.130.0rc1") is None

    cache_file = tmp_path / "version-check.json"
    calls = 0

    def _fake_fetch(*, timeout: float = 2.0, url: str = "") -> str | None:
        nonlocal calls
        calls += 1
        return "0.130.0"

    monkeypatch.setattr("spechatch.version_check.fetch_latest_pypi_version", _fake_fetch)

    uv_info = InstallInfo(
        method="uv-tool", editable=False, upgrade_command="uv tool upgrade spechatch"
    )
    ed_info = InstallInfo(
        method="editable",
        editable=True,
        source_path="/Users/dev/spechatch",
        upgrade_command="git -C /Users/dev/spechatch pull",
    )

    # First call hits network & writes cache
    res1 = check_for_update(
        current_version="0.128.0",
        cache_path=cache_file,
        install_info=uv_info,
        now=1_000_000.0,
    )
    assert calls == 1
    assert res1.update_available is True
    assert res1.latest == "0.130.0"
    assert res1.from_cache is False
    assert "uv tool upgrade spechatch" in (res1.upgrade_hint or "")
    nudge = format_cli_update_nudge(res1)
    assert nudge is not None and "0.128.0 -> 0.130.0" in nudge

    # Second call within 24h reads cache with 0 network calls
    res2 = check_for_update(
        current_version="0.128.0",
        cache_path=cache_file,
        install_info=uv_info,
        now=1_000_100.0,
    )
    assert calls == 1
    assert res2.from_cache is True
    assert res2.update_available is True

    # Editable install behind PyPI: gives git pull hint, suppresses passive CLI nudge
    res_ed = check_for_update(
        current_version="0.128.0",
        cache_path=cache_file,
        install_info=ed_info,
        now=1_000_100.0,
    )
    assert res_ed.update_available is True
    assert "git -C /Users/dev/spechatch pull" in (res_ed.upgrade_hint or "")
    assert "uv tool upgrade" not in (res_ed.upgrade_hint or "")
    assert format_cli_update_nudge(res_ed) is None

    # Editable install AHEAD of PyPI: no update_available, but Incubator skew detected with restart hint
    res_ahead = check_for_update(
        current_version="0.131.0",
        cache_path=cache_file,
        install_info=ed_info,
        incubator_version="0.125.0",
        now=1_000_100.0,
    )
    assert res_ahead.update_available is False
    assert res_ahead.incubator_skew is True
    assert "restart 'spechatch serve'" in (res_ahead.incubator_hint or "").lower()

    # Corrupted cache + offline failure fails silently
    cache_file.write_text("{corrupt", encoding="utf-8")
    monkeypatch.setattr("spechatch.version_check.fetch_latest_pypi_version", lambda **_kw: None)
    res_offline = check_for_update(
        current_version="0.128.0",
        cache_path=cache_file,
        install_info=uv_info,
        now=1_000_200.0,
    )
    assert res_offline.update_available is False
    assert res_offline.latest is None

    # SPECHATCH_NO_UPDATE_CHECK=true skips PyPI entirely
    monkeypatch.setattr("spechatch.version_check.fetch_latest_pypi_version", _fake_fetch)
    res_opt_out = check_for_update(
        current_version="0.128.0",
        cache_path=cache_file,
        install_info=uv_info,
        no_update_check=True,
        now=2_000_000.0,
    )
    assert calls == 1  # no new network call
    assert res_opt_out.latest is None
    assert res_opt_out.update_available is False


def test_doctor_version_check_outdated_skew_and_skip_remote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-3: spechatch doctor emits warn on PyPI update or Incubator skew, and ok under --skip-remote."""
    assert run_cli(["init", "--project", "docver"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0

    cache_file = tmp_path / "cache.json"
    cache_file.write_text(
        json.dumps({"latest": "9.9.9", "checked_at": time.time()}),
        encoding="utf-8",
    )
    monkeypatch.setattr("spechatch.version_check.default_update_cache_path", lambda: cache_file)
    monkeypatch.setattr(
        "spechatch.version_check.detect_install_info",
        lambda **_kw: InstallInfo(
            method="uv-tool", editable=False, upgrade_command="uv tool upgrade spechatch"
        ),
    )

    # With cached newer version -> version check warns with uv tool upgrade hint
    monkeypatch.setenv("SPECHATCH_NO_UPDATE_CHECK", "false")
    get_settings.cache_clear()
    report = run_doctor(tmp_path, skip_remote=True)
    ver_check = next(c for c in report.checks if c.name == "version")
    assert ver_check.status == "warn"
    assert "v9.9.9" in ver_check.summary
    assert "uv tool upgrade spechatch" in (ver_check.hint or "")

    # With SPECHATCH_NO_UPDATE_CHECK=true and --skip-remote -> version check ok
    monkeypatch.setenv("SPECHATCH_NO_UPDATE_CHECK", "true")
    get_settings.cache_clear()
    report_off = run_doctor(tmp_path, skip_remote=True)
    ver_off = next(c for c in report_off.checks if c.name == "version")
    assert ver_off.status == "ok"
    assert "remote check skipped" in ver_off.summary
    get_settings.cache_clear()


def test_status_stderr_nudge_and_suppression(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-4: spechatch status nudges on stderr for interactive non-editable TTY; suppresses for --json/--local/CI/editable."""
    assert run_cli(["init", "--project", "statver"], cwd=tmp_path) == 0
    capsys.readouterr()

    cache_file = tmp_path / "cache.json"
    cache_file.write_text(
        json.dumps({"latest": "9.9.9", "checked_at": time.time()}),
        encoding="utf-8",
    )
    monkeypatch.setattr("spechatch.version_check.default_update_cache_path", lambda: cache_file)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("SPECHATCH_NO_UPDATE_CHECK", "false")
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "false")
    get_settings.cache_clear()

    uv_info = InstallInfo(
        method="uv-tool", editable=False, upgrade_command="uv tool upgrade spechatch"
    )
    ed_info = InstallInfo(
        method="editable",
        editable=True,
        source_path="/Users/dev/spechatch",
        upgrade_command="git -C /Users/dev/spechatch pull",
    )

    import sys

    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("spechatch.version_check.detect_install_info", lambda **_kw: uv_info)

    # Interactive non-editable TTY -> nudge on stderr, clean stdout
    assert run_cli(["status", "--no-color"], cwd=tmp_path) == 0
    cap = capsys.readouterr()
    assert "Update available:" in cap.err
    assert "9.9.9" in cap.err
    assert "Update available:" not in cap.out

    # --json suppresses nudge completely
    assert run_cli(["status", "--json"], cwd=tmp_path) == 0
    cap_json = capsys.readouterr()
    assert cap_json.err == ""
    assert json.loads(cap_json.out)["project"] == "statver"

    # --local suppresses nudge completely
    assert run_cli(["status", "--local", "--no-color"], cwd=tmp_path) == 0
    assert "Update available:" not in capsys.readouterr().err

    # Editable install suppresses passive stderr nudge
    monkeypatch.setattr("spechatch.version_check.detect_install_info", lambda **_kw: ed_info)
    assert run_cli(["status", "--no-color"], cwd=tmp_path) == 0
    assert "Update available:" not in capsys.readouterr().err

    # CI=true suppresses nudge even for non-editable install
    monkeypatch.setattr("spechatch.version_check.detect_install_info", lambda **_kw: uv_info)
    monkeypatch.setenv("CI", "true")
    assert run_cli(["status", "--no-color"], cwd=tmp_path) == 0
    assert "Update available:" not in capsys.readouterr().err
    get_settings.cache_clear()


def test_mcp_context_includes_cached_update_available_without_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-5: spechatch_context surfaces cached update_available with zero outbound network calls."""
    from spechatch.mcp_server import SpechatchMCPToolset

    assert run_cli(["init", "--project", "mcpver"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0

    cache_file = tmp_path / "cache.json"
    cache_file.write_text(
        json.dumps({"latest": "9.9.9", "checked_at": time.time()}),
        encoding="utf-8",
    )
    monkeypatch.setattr("spechatch.version_check.default_update_cache_path", lambda: cache_file)
    monkeypatch.setattr(
        "spechatch.version_check.fetch_latest_pypi_version",
        lambda **_kw: (_ for _ in ()).throw(
            AssertionError("Network should never be called in MCP context")
        ),
    )
    monkeypatch.setattr(
        "spechatch.version_check.detect_install_info",
        lambda **_kw: InstallInfo(
            method="uv-tool", editable=False, upgrade_command="uv tool upgrade spechatch"
        ),
    )
    monkeypatch.setenv("SPECHATCH_NO_UPDATE_CHECK", "false")
    get_settings.cache_clear()

    backend = SpechatchMCPToolset(tmp_path)
    ctx: dict[str, Any] = backend.context(remote=False)
    assert "update_available" in ctx
    assert ctx["update_available"]["latest"] == "9.9.9"
    assert ctx["update_available"]["install_method"] == "uv-tool"
    get_settings.cache_clear()
