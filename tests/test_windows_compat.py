from __future__ import annotations

import io
from pathlib import Path

import pytest

from spechatch.cli import configure_windows_stdio, run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.roadmap import sync_roadmap
from spechatch.runner import quote_command_arg, split_command_args


def test_windows_command_quoting_and_splitting_preserves_backslashes_and_spaces() -> None:
    report = r"C:\Users\John Doe\AppData\Local\Temp\pytest.xml"
    target = r"tests\unit\test_my feature.py"

    quoted_report = quote_command_arg(report, is_windows=True)
    quoted_target = quote_command_arg(target, is_windows=True)
    assert quoted_report == f'"{report}"'
    assert quoted_target == f'"{target}"'
    assert not quoted_report.startswith("'")

    cmd = f"uv run pytest {quoted_target} --junitxml={quoted_report}"
    tokens = split_command_args(cmd, is_windows=True)
    assert tokens == [
        "uv",
        "run",
        "pytest",
        target,
        f"--junitxml={report}",
    ]


def test_posix_command_quoting_and_splitting() -> None:
    report = "/tmp/my dir/pytest.xml"
    quoted = quote_command_arg(report, is_windows=False)
    cmd = f"uv run pytest tests/test_smoke.py --junitxml={quoted}"
    tokens = split_command_args(cmd, is_windows=False)
    assert tokens == ["uv", "run", "pytest", "tests/test_smoke.py", f"--junitxml={report}"]


def test_configure_windows_stdio_handles_reconfigurable_and_plain_streams(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str]] = []

    class FakeStream:
        encoding = "cp1252"

        def reconfigure(self, *, encoding: str, errors: str) -> None:
            calls.append((encoding, errors))

    monkeypatch.setattr("spechatch.cli._ORIGINAL_STDOUT_ENCODING", None)
    monkeypatch.setattr("spechatch.cli.sys.stdout", FakeStream())
    monkeypatch.setattr("spechatch.cli.sys.stderr", FakeStream())

    orig = configure_windows_stdio(is_windows=True)
    assert orig == "cp1252"
    assert calls == [("utf-8", "replace"), ("utf-8", "replace")]

    # Non-reconfigurable stream (e.g. StringIO) does not raise
    monkeypatch.setattr("spechatch.cli._ORIGINAL_STDOUT_ENCODING", None)
    monkeypatch.setattr("spechatch.cli.sys.stdout", io.StringIO())
    monkeypatch.setattr("spechatch.cli.sys.stderr", io.StringIO())
    configure_windows_stdio(is_windows=True)


def test_mcp_returns_posix_paths_and_generated_files_use_lf_newlines(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8", newline="\n"
    )
    assert run_cli(["constitute"], cwd=tmp_path) == 0

    toolset = SpechatchMCPToolset(tmp_path, global_env=tmp_path / "missing.env")
    created = toolset.new_spec(kind="spec", title="Cross Platform", remote=False)
    assert "error" not in created
    assert "\\" not in created["path"]
    assert created["path"].startswith("specs/")

    listed = toolset.list_specs()
    assert listed["count"] == 1
    assert "\\" not in listed["specs"][0]["path"]

    synced = toolset.roadmap_sync(remote=False)
    assert "\\" not in synced["path"]

    roadmap_path, _, _ = sync_roadmap(cfg, tmp_path)
    raw = roadmap_path.read_bytes()
    assert b"\r\n" not in raw
    assert b"\n" in raw
