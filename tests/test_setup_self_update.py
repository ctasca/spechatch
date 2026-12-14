from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from spechatch import self_update as su
from spechatch.cli import run_cli


def test_detect_install_method_variants() -> None:
    method, cmd = su.detect_install_method(
        executable=Path("/Users/dev/.local/share/uv/tools/spechatch/bin/python"),
        _use_metadata=False,
    )
    assert method == "uv_tool"
    assert cmd == ["uv", "tool", "upgrade", "spechatch"]

    method, cmd = su.detect_install_method(
        executable=Path("/Users/dev/.local/pipx/venvs/spechatch/bin/python"),
        _use_metadata=False,
    )
    assert method == "pipx"
    assert cmd == ["pipx", "upgrade", "spechatch"]

    pip_exe = Path("/opt/venv/bin/python")
    method, cmd = su.detect_install_method(
        executable=pip_exe,
        _use_metadata=False,
    )
    assert method == "pip"
    assert cmd == [str(pip_exe), "-m", "pip", "install", "--upgrade", "spechatch"]

    method, cmd = su.detect_install_method(
        executable=Path("/Users/dev/spechatch/.venv/bin/python"),
        direct_url_data={"url": "file:///Users/dev/spechatch", "dir_info": {"editable": True}},
    )
    assert method == "editable"
    assert cmd is None

    assert su.is_newer_version("0.74.0", "0.75.0") is True
    assert su.is_newer_version("0.75.0", "0.75.0") is False
    assert su.is_newer_version("0.76.0", "0.75.0") is False
    assert su.is_newer_version("0.75.0-rc.1", "0.75.0") is True


def test_self_update_dry_run_no_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    called: list[Any] = []
    monkeypatch.setattr(su, "fetch_latest_pypi_version", lambda **_: "9.9.9")
    monkeypatch.setattr(
        su,
        "detect_install_method",
        lambda **_: ("uv_tool", ["uv", "tool", "upgrade", "spechatch"]),
    )
    monkeypatch.setattr(
        su,
        "execute_self_update",
        lambda *a, **kw: called.append((a, kw)) or 0,
    )

    rc = run_cli(["setup", "self-update", "--dry-run"], cwd=tmp_path)
    assert rc == 0
    assert called == []
    out = capsys.readouterr().out
    assert "9.9.9" in out
    assert "uv tool upgrade spechatch" in out
    assert "dry-run" in out
    assert "spechatch agents sync" in out
    assert "spechatch mcp" in out


def test_self_update_already_up_to_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(su, "fetch_latest_pypi_version", lambda **_: "0.0.1")
    monkeypatch.setattr(
        su,
        "detect_install_method",
        lambda **_: ("uv_tool", ["uv", "tool", "upgrade", "spechatch"]),
    )

    assert run_cli(["setup", "self-update", "--check"], cwd=tmp_path) == 0
    assert "already up to date" in capsys.readouterr().out

    assert run_cli(["setup", "self-update"], cwd=tmp_path) == 0
    assert "already up to date" in capsys.readouterr().out


def test_self_update_check_exits_2_and_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(su, "fetch_latest_pypi_version", lambda **_: "9.9.9")
    monkeypatch.setattr(
        su,
        "detect_install_method",
        lambda **_: ("pipx", ["pipx", "upgrade", "spechatch"]),
    )

    rc = run_cli(["setup", "self-update", "--check", "--json"], cwd=tmp_path)
    assert rc == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["update_available"] is True
    assert payload["latest_version"] == "9.9.9"
    assert payload["install_method"] == "pipx"
    assert payload["executed"] is False


def test_self_update_refuses_editable_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    called: list[Any] = []
    monkeypatch.setattr(su, "fetch_latest_pypi_version", lambda **_: "9.9.9")
    monkeypatch.setattr(su, "detect_install_method", lambda **_: ("editable", None))
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: called.append((a, kw)))

    rc = run_cli(["setup", "self-update", "--yes"], cwd=tmp_path)
    assert rc == 1
    assert called == []
    err = capsys.readouterr().err
    assert "Editable development checkout" in err
    assert "git pull" in err


def test_self_update_yes_executes_upgrade_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    invocations: list[tuple[list[str], bool]] = []

    def _fake_run(argv: list[str], *, shell: bool = False, check: bool = False) -> Any:
        invocations.append((list(argv), shell))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(su, "fetch_latest_pypi_version", lambda **_: "9.9.9")
    monkeypatch.setattr(
        su,
        "detect_install_method",
        lambda **_: ("uv_tool", ["uv", "tool", "upgrade", "spechatch"]),
    )
    monkeypatch.setattr(subprocess, "run", _fake_run)

    rc = run_cli(["setup", "self-update", "--yes"], cwd=tmp_path)
    assert rc == 0
    assert invocations == [(["uv", "tool", "upgrade", "spechatch"], False)]
    out = capsys.readouterr().out
    assert "Executed command:  uv tool upgrade spechatch" in out
    assert "spechatch agents sync" in out
    assert "spechatch mcp" in out


def test_self_update_network_error_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def _boom(**_: Any) -> str:
        raise su.SelfUpdateError("Failed to check PyPI: timed out")

    monkeypatch.setattr(su, "fetch_latest_pypi_version", _boom)

    rc = run_cli(["setup", "self-update", "--dry-run"], cwd=tmp_path)
    assert rc == 1
    assert "Failed to check PyPI" in capsys.readouterr().err
