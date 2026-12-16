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


def test_doctor_incubator_auth_probe_detects_401_missing_valid_and_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BUG-0015 AC-1..AC-4: doctor verifies API key against /auth/me when auth_enabled=true."""
    from spechatch.client import IncubatorClient, IncubatorClientError

    repo = _setup_repo(tmp_path)
    global_env = tmp_path / "global.env"
    global_env.write_text("SPECHATCH_DEMO_API_KEY=shk_wrong_key_1234567890\n", encoding="utf-8")
    global_env.chmod(0o600)

    def _health_auth_on(self: IncubatorClient) -> dict[str, object]:
        return {
            "status": "ok",
            "db_status": "ok",
            "auth_enabled": True,
            "version": "0.83.3",
            "http_latency_ms": 4.2,
            "db_latency_ms": 0.5,
        }

    # AC-1: auth_enabled=true + HTTP 401 -> error with remediation hint
    monkeypatch.setattr(IncubatorClient, "health", _health_auth_on)

    def _auth_me_401(self: IncubatorClient) -> dict[str, object]:
        raise IncubatorClientError("HTTP 401: Invalid API key", status_code=401)

    monkeypatch.setattr(IncubatorClient, "auth_me", _auth_me_401)
    report_401 = run_doctor(repo, global_env=global_env, skip_remote=False)
    assert not report_401.passed
    inc_401 = next(c for c in report_401.checks if c.name == "incubator")
    assert inc_401.status == "error"
    assert "401" in inc_401.summary
    assert "spechatch secret put API_KEY" in (inc_401.hint or "")
    assert "SPECHATCH_DEMO_API_KEY" in (inc_401.hint or "")

    # AC-2: auth_enabled=true + no API key -> error
    report_no_key = run_doctor(repo, global_env=tmp_path / "empty.env", skip_remote=False)
    assert not report_no_key.passed
    inc_no_key = next(c for c in report_no_key.checks if c.name == "incubator")
    assert inc_no_key.status == "error"
    assert "no API key" in inc_no_key.summary

    # AC-3: auth_enabled=true + valid API key -> ok with authenticated username
    def _auth_me_ok(self: IncubatorClient) -> dict[str, object]:
        return {"id": "usr_1", "username": "AWolf81", "role": "superuser"}

    monkeypatch.setattr(IncubatorClient, "auth_me", _auth_me_ok)
    report_ok = run_doctor(repo, global_env=global_env, skip_remote=False)
    assert report_ok.passed
    inc_ok = next(c for c in report_ok.checks if c.name == "incubator")
    assert inc_ok.status == "ok"
    assert "auth=AWolf81" in inc_ok.summary

    # AC-4: auth_enabled=false + no API key -> ok without calling auth_me
    def _health_auth_off(self: IncubatorClient) -> dict[str, object]:
        return {
            "status": "ok",
            "db_status": "ok",
            "auth_enabled": False,
            "version": "0.83.3",
            "http_latency_ms": 2.1,
            "db_latency_ms": 0.3,
        }

    monkeypatch.setattr(IncubatorClient, "health", _health_auth_off)
    report_off = run_doctor(repo, global_env=tmp_path / "empty.env", skip_remote=False)
    assert report_off.passed
    inc_off = next(c for c in report_off.checks if c.name == "incubator")
    assert inc_off.status == "ok"


def test_doctor_tokens_flag_reports_table_json_budget_warning_and_no_mcp_fallback(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec 000093 AC-1..AC-5: doctor --tokens reports static footprint, warns on budget, degrades cleanly."""
    from spechatch import doctor as doctor_mod
    from spechatch.doctor import TokenBudgetReport, compute_token_budget
    from spechatch.settings import load_settings

    repo = _setup_repo(tmp_path)
    assert run_cli(["agents", "sync"], cwd=repo) == 0
    capsys.readouterr()

    # AC-4: without --tokens, token_budget is None and no `tokens` check is emitted
    base_report = run_doctor(repo, global_env=tmp_path / "missing.env", skip_remote=True)
    assert base_report.token_budget is None
    assert all(c.name != "tokens" for c in base_report.checks)

    # AC-1: --tokens prints table and includes `tokens` check
    rc = run_cli(
        ["doctor", "--tokens", "--skip-remote"], cwd=repo, global_env=tmp_path / "missing.env"
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Static AI Context Token Footprint" in out
    assert "Always-on rules (.agents/rules/*.md)" in out
    assert "Skill frontmatter (.agents/skills/*/SKILL.md)" in out

    # AC-2: --tokens --json emits valid TokenBudgetReport
    rc_json = run_cli(
        ["doctor", "--tokens", "--skip-remote", "--json"],
        cwd=repo,
        global_env=tmp_path / "missing.env",
    )
    assert rc_json == 0
    payload = json.loads(capsys.readouterr().out)
    parsed_budget = TokenBudgetReport.model_validate(payload["token_budget"])
    assert parsed_budget.always_on_tokens > 0
    assert parsed_budget.total_session_tokens >= parsed_budget.always_on_tokens

    # AC-3: exceeding --token-budget implies --tokens, emits warn, and fails under --strict
    rc_strict = run_cli(
        ["doctor", "--token-budget", "10", "--skip-remote", "--strict"],
        cwd=repo,
        global_env=tmp_path / "missing.env",
    )
    assert rc_strict == 1
    out_warn = capsys.readouterr().out
    assert "[WARN] tokens" in out_warn
    assert "exceeds budget" in out_warn

    # Non-positive --token-budget exits 1 with clear error
    rc_bad = run_cli(
        ["doctor", "--tokens", "--token-budget", "0", "--skip-remote"],
        cwd=repo,
        global_env=tmp_path / "missing.env",
    )
    assert rc_bad == 1
    assert "--token-budget" in capsys.readouterr().err

    # AC-5: missing [mcp] extra degrades cleanly with mcp_tokens == 0
    monkeypatch.setattr(doctor_mod, "_measure_mcp_profile_chars", lambda _cwd, _p: None)
    budget_no_mcp = compute_token_budget(
        repo,
        config=None,
        settings=load_settings(cwd=repo, global_env=tmp_path / "missing.env"),
    )
    assert budget_no_mcp.mcp_tokens == 0
    assert any("mcp extra not installed" in item.note for item in budget_no_mcp.items)


def test_doctor_sandbox_check_drift_and_os_prerequisites(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000099 (AC-1, AC-2, AC-3): doctor reports sandbox opt-in ok, drift warn, OS prereqs, and errors."""
    from spechatch.config import load_project_config
    from spechatch.doctor import _check_sandbox

    repo = tmp_path / "sbdoc"
    repo.mkdir()
    empty_env = tmp_path / "missing.env"
    assert run_cli(["init", "--project", "sbdoc"], cwd=repo, global_env=empty_env) == 0
    assert run_cli(["constitute"], cwd=repo, global_env=empty_env) == 0
    assert run_cli(["roadmap", "sync", "--local"], cwd=repo, global_env=empty_env) == 0
    capsys.readouterr()

    # AC-1: Disabled sandbox -> status="ok"
    rc_off = run_cli(
        ["doctor", "--skip-remote", "--json"],
        cwd=repo,
        global_env=empty_env,
    )
    assert rc_off == 0
    doc_off = json.loads(capsys.readouterr().out)
    sb_off = next(c for c in doc_off["checks"] if c["name"] == "sandbox")
    assert sb_off["status"] == "ok"
    assert "disabled" in sb_off["summary"].lower()

    # Enable sandbox without compiling -> drift warn via CLI & MCP
    assert (
        run_cli(["config", "set", "sandbox.enabled", "true"], cwd=repo, global_env=empty_env) == 0
    )
    assert (
        run_cli(
            ["config", "add", "sandbox.targets", "claude-code", "jetbrains"],
            cwd=repo,
            global_env=empty_env,
        )
        == 0
    )
    capsys.readouterr()

    # AC-2: Drifted before compile
    assert run_cli(["doctor", "--skip-remote", "--json"], cwd=repo, global_env=empty_env) == 0
    doc_drift = json.loads(capsys.readouterr().out)
    sb_drift = next(c for c in doc_drift["checks"] if c["name"] == "sandbox")
    assert sb_drift["status"] == "warn"
    assert "drift" in sb_drift["summary"].lower()

    mcp_doc = SpechatchMCPToolset(repo, global_env=empty_env).doctor(skip_remote=True)
    sb_mcp = next(c for c in mcp_doc["checks"] if c["name"] == "sandbox")
    assert sb_mcp["status"] == "warn"

    # Compile -> drift resolved
    assert run_cli(["sandbox", "compile"], cwd=repo, global_env=empty_env) == 0
    cfg = load_project_config(repo / "spechatch.project.yml")

    # AC-3: Cross-OS prerequisite checks
    chk_mac_ok = _check_sandbox(
        cfg, repo, platform_name="darwin", which_fn=lambda b: "/usr/bin/sandbox-exec"
    )
    assert chk_mac_ok.status == "ok"
    assert "sandbox-exec" in chk_mac_ok.summary

    chk_linux_missing = _check_sandbox(cfg, repo, platform_name="linux", which_fn=lambda b: None)
    assert chk_linux_missing.status == "warn"
    assert "bwrap" in chk_linux_missing.summary
    assert "socat" in chk_linux_missing.summary

    chk_win = _check_sandbox(cfg, repo, platform_name="win32", which_fn=lambda b: None)
    assert chk_win.status == "ok"
    assert "WSL2" in chk_win.summary

    # Malformed compiled file -> error status without crashing
    (repo / ".claude" / "settings.json").write_text("{bad json", encoding="utf-8")
    chk_err = _check_sandbox(
        cfg, repo, platform_name="darwin", which_fn=lambda b: "/usr/bin/sandbox-exec"
    )
    assert chk_err.status == "error"
