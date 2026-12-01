from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.doctor import run_doctor
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.roadmap import sync_roadmap


def _setup_repo(tmp_path: Path) -> Path:
    cfg = default_project_config("demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    (tmp_path / "specs").mkdir(exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Demo Constitution\n", encoding="utf-8")
    sync_roadmap(cfg, tmp_path)
    return tmp_path


def test_doctor_reports_missing_config_as_error(tmp_path: Path) -> None:
    report = run_doctor(tmp_path, global_env=tmp_path / "missing.env", skip_remote=True)
    assert not report.passed
    assert report.error_count == 1
    cfg_check = next(c for c in report.checks if c.name == "config")
    assert cfg_check.status == "error"


def test_doctor_passes_clean_repo_and_never_leaks_secrets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _setup_repo(tmp_path)
    global_env = tmp_path / "global.env"
    global_env.write_text(
        "SPECHATCH_API_KEY=shk_super_secret_do_not_leak\nSPECHATCH_AUTHOR=alice\n",
        encoding="utf-8",
    )
    global_env.chmod(0o600)

    rc = run_cli(["doctor", "--skip-remote", "--json"], cwd=repo, global_env=global_env)
    assert rc == 0
    raw_out = capsys.readouterr().out
    assert "shk_super_secret_do_not_leak" not in raw_out

    payload = json.loads(raw_out)
    assert payload["passed"] is True
    assert payload["error_count"] == 0
    names = {c["name"] for c in payload["checks"]}
    assert {
        "config",
        "constitution",
        "specs",
        "git-hooks",
        "agents",
        "secrets",
        "shell-docs",
    } <= names
    assert "incubator" not in names  # skipped via --skip-remote

    # Strict mode fails when warnings (e.g. git-hooks / agents) exist
    rc_strict = run_cli(["doctor", "--skip-remote", "--strict"], cwd=repo, global_env=global_env)
    assert rc_strict == 1


def test_mcp_toolset_doctor(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    toolset = SpechatchMCPToolset(repo, global_env=tmp_path / "missing.env")
    res = toolset.doctor(skip_remote=True)
    assert res["passed"] is True
    assert res["error_count"] == 0


def test_cli_auto_sync_graceful_fallback_and_local_opt_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _setup_repo(tmp_path)
    global_env = tmp_path / "global.env"
    # Point to an unreachable loopback port with auto-sync enabled
    global_env.write_text(
        "SPECHATCH_INCUBATOR_AUTO_SYNC=true\nSPECHATCH_URL=http://127.0.0.1:1\n",
        encoding="utf-8",
    )
    global_env.chmod(0o600)

    # 1. `spechatch new` auto-syncs, warns gracefully when offline, and still succeeds locally
    rc_new = run_cli(["new", "brainstorm", "Auto Sync Idea"], cwd=repo, global_env=global_env)
    assert rc_new == 0
    captured = capsys.readouterr()
    assert "Created brainstorm BS-0001" in captured.out
    assert "Warning: auto-sync skipped" in captured.err

    # 2. `--local` suppresses auto-sync completely (no warning on stderr)
    rc_local = run_cli(
        ["new", "nice-to-have", "Offline Idea", "--local"], cwd=repo, global_env=global_env
    )
    assert rc_local == 0
    captured_local = capsys.readouterr()
    assert "Created nice-to-have NTH-0001" in captured_local.out
    assert "Warning: auto-sync" not in captured_local.err

    # 3. `spechatch promote` auto-syncs with graceful offline fallback
    rc_promote = run_cli(["promote", "BS-0001"], cwd=repo, global_env=global_env)
    assert rc_promote == 0
    captured_promote = capsys.readouterr()
    assert "Promoted brainstorm BS-0001 -> spec 000001" in captured_promote.out
    assert "Warning: auto-sync skipped" in captured_promote.err

    # 4. `spechatch roadmap sync` auto-syncs with graceful offline fallback
    rc_rm = run_cli(["roadmap", "sync"], cwd=repo, global_env=global_env)
    assert rc_rm == 0
    captured_rm = capsys.readouterr()
    assert "Warning: auto-sync skipped roadmap upsert" in captured_rm.err

    # 5. `spechatch step` auto-syncs with graceful offline fallback
    rc_step = run_cli(["step", "000001"], cwd=repo, global_env=global_env)
    assert rc_step == 0
    captured_step = capsys.readouterr()
    assert "000001" in captured_step.out
    assert "Warning: auto-sync skipped" in captured_step.err

    # 6. Explicit `--remote` still hard-fails when unreachable
    rc_strict_remote = run_cli(["roadmap", "sync", "--remote"], cwd=repo, global_env=global_env)
    assert rc_strict_remote == 1


def test_doctor_windows_mode_checks_powershell_and_console_encoding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "win_repo"
    repo.mkdir()
    assert run_cli(["init", "--project", "winproj"], cwd=repo) == 0
    assert run_cli(["constitute"], cwd=repo) == 0
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))

    # Non-UTF-8 console encoding -> warns on console, man=n/a on Windows, hints powershell completion
    report_cp1252 = run_doctor(
        repo,
        global_env=tmp_path / "missing.env",
        skip_remote=True,
        is_windows=True,
        stdout_encoding="cp1252",
    )
    checks = {c.name: c for c in report_cp1252.checks}
    assert checks["shell-docs"].status == "warn"
    assert "man=n/a (Windows" in checks["shell-docs"].summary
    assert "spechatch completion powershell --install" in (checks["shell-docs"].hint or "")
    assert checks["console"].status == "warn"
    assert "cp1252" in checks["console"].summary

    # Install PowerShell completion + UTF-8 console -> both shell-docs and console are ok
    ps_path = tmp_path / "Documents" / "PowerShell" / "Completions" / "spechatch.ps1"
    ps_path.parent.mkdir(parents=True, exist_ok=True)
    ps_path.write_text("# ps completion\n", encoding="utf-8")

    report_utf8 = run_doctor(
        repo,
        global_env=tmp_path / "missing.env",
        skip_remote=True,
        is_windows=True,
        stdout_encoding="utf-8",
    )
    checks_utf8 = {c.name: c for c in report_utf8.checks}
    assert checks_utf8["shell-docs"].status == "ok"
    assert checks_utf8["console"].status == "ok"
