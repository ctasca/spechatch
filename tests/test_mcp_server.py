"""Tests for the native spechatch MCP server, resources, local/remote tools, and CLI."""

from __future__ import annotations

import builtins
import io
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.constitution import render_constitution_markdown
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
from spechatch.mcp_server import MCPServerError, SpechatchMCPToolset, create_mcp_server
from spechatch.settings import get_settings


def _bridge_urlopen(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    """Bridge urllib.request.urlopen directly to FastAPI TestClient (no socket bind needed)."""

    class _FakeResp:
        def __init__(self, body: bytes, status: int) -> None:
            self._body = body
            self.status = status

        def read(self) -> bytes:
            return self._body

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 15.0) -> _FakeResp:
        url = req.full_url
        path = url.split("http://127.0.0.1:8787", 1)[-1]
        method = req.get_method()
        headers = dict(req.header_items())
        content = req.data
        resp = client.request(method, path, headers=headers, content=content)
        if resp.status_code >= 400:
            raise urllib.error.HTTPError(
                url,
                resp.status_code,
                resp.reason_phrase,
                hdrs=resp.headers,  # type: ignore[arg-type]
                fp=io.BytesIO(resp.content),
            )
        return _FakeResp(resp.content, resp.status_code)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)


def test_mcp_toolset_resources_and_local_tools_standalone(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "mcpdemo"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0

    toolset = SpechatchMCPToolset(tmp_path)

    # Resources
    const_text = toolset.read_constitution()
    assert "Project Constitution" in const_text
    cfg_json = json.loads(toolset.read_config())
    assert cfg_json["project"] == "mcpdemo"
    assert "# SPECS-ROADMAP" in toolset.read_roadmap()

    # Local new_spec (with locale override)
    created = toolset.new_spec(kind="spec", title="MCP Core Feature", locale="it-IT")
    assert created["id"] == "000001"
    assert created["locale"] == "it-IT"

    # list_specs
    listed = toolset.list_specs(kind="spec")
    assert listed["count"] == 1
    assert listed["specs"][0]["id"] == "000001"

    # context (local-only)
    ctx = toolset.context(spec_id="000001")
    assert ctx["project"] == "mcpdemo"
    assert ctx["constitution_hash"] is not None
    assert ctx["spec"]["id"] == "000001"
    assert len(ctx["active_specs"]) == 1

    # step
    step_res = toolset.step(spec_id="000001")
    assert step_res["tasks_total"] == 2
    assert step_res["tasks_done"] == 0
    assert step_res["synced_remote"] is False

    # clarify & inspect
    clarify_res = toolset.clarify(spec_id="000001")
    assert clarify_res["spec_id"] == "000001"
    assert "ready_for_clarified" in clarify_res
    inspect_res = toolset.inspect(spec_id="000001", locale="it-IT")
    assert inspect_res["specs_inspected"] == 1
    assert inspect_res["passed"] is True

    # security_audit & security_scan
    sec_res = toolset.security_audit()
    assert sec_res["project"] == "mcpdemo"
    assert sec_res["passed"] is True
    scan_res = toolset.security_scan()
    assert scan_res["project"] == "mcpdemo"
    assert scan_res["passed"] is True

    # roadmap_sync
    rm_res = toolset.roadmap_sync()
    assert rm_res["changed"] is True
    assert (tmp_path / "specs" / "ROADMAP.md").is_file()

    # verify
    verify_res = toolset.verify()
    assert verify_res["passed"] is True
    assert verify_res["specs_checked"] == 1


def test_mcp_toolset_remote_incubator_tools(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "mcp_inc.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    clear_engine_cache()
    get_settings.cache_clear()

    repo = tmp_path / "repo"
    repo.mkdir()
    assert run_cli(["init", "--project", "mcpremote"], cwd=repo) == 0
    assert run_cli(["constitute"], cwd=repo) == 0

    app = create_app()
    with TestClient(app) as client:
        _bridge_urlopen(monkeypatch, client)

        # Create project on incubator
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "mcpremote", "name": "MCP Remote"},
            ).status_code
            == 201
        )

        toolset = SpechatchMCPToolset(repo, global_env=tmp_path / "empty.env")

        # Create epic + child spec remotely
        epic = toolset.new_spec(kind="epic", title="Phase 4 Epic", remote=True)
        assert epic["id"] == "E-0001"

        child = toolset.new_spec(
            kind="spec",
            title="MCP Server",
            epic_id="E-0001",
            remote=True,
        )
        assert child["id"] == "000001"

        # Claim & release lease
        claimed = toolset.claim(spec_id="000001", ttl_seconds=900)
        assert claimed["claimed_by"] == "anonymous"

        # Epic status & next
        ep_status = toolset.epic_status(epic_id="E-0001")
        assert ep_status["epic_id"] == "E-0001"
        ep_next = toolset.epic_next(epic_id="E-0001")
        assert ep_next["epic_id"] == "E-0001"

        # Release claim
        released = toolset.claim(spec_id="000001", release=True)
        assert released["claimed_by"] is None

        # Living revision with local Change Delta
        rev = toolset.revise(
            spec_id="000001",
            summary="Add streamable-http transport",
            added=["Support --transport streamable-http"],
        )
        assert rev["rev"] == 2
        spec_md = (repo / "specs" / "000001-mcp-server" / "specification.md").read_text(
            encoding="utf-8"
        )
        assert "Add streamable-http transport" in spec_md

        # Remote context
        ctx = toolset.context(spec_id="000001", remote=True)
        assert "remote" in ctx
        assert ctx["remote"]["project_slug"] == "mcpremote"

        # Remote atomic version show & bump via spechatch_version MCP tool
        (repo / "VERSION").write_text("0.1.0\n", encoding="utf-8")
        ver_show = toolset.version(action="show", remote=True)
        assert ver_show["version"] == "0.1.0"
        assert ver_show["remote_version"] is None
        ver_bump = toolset.version(action="bump", target="minor", remote=True)
        assert ver_bump["previous"] == "0.1.0"
        assert ver_bump["current"] == "0.2.0"
        assert ver_bump["remote_allocated"] is True
        assert (repo / "VERSION").read_text(encoding="utf-8") == "0.2.0\n"
        ver_after = toolset.version(action="show", remote=True)
        assert ver_after["remote_version"] == "0.2.0"
        assert ver_after["drifted"] is False

    clear_engine_cache()
    get_settings.cache_clear()


def test_create_mcp_server_and_missing_dependency_hint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run_cli(["init", "--project", "mcpdemo"], cwd=tmp_path) == 0

    # When mcp is installed in dev/mcp extra, create_mcp_server returns a FastMCP instance
    server = create_mcp_server(tmp_path)
    assert server.name == "spechatch"

    # Simulate missing optional `mcp` package
    real_import = builtins.__import__

    def _blocked_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "mcp" or name.startswith("mcp."):
            raise ImportError("No module named 'mcp'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _blocked_import)
    with pytest.raises(MCPServerError, match="uv sync --extra mcp"):
        create_mcp_server(tmp_path)

    rc = run_cli(["mcp"], cwd=tmp_path)
    assert rc == 1
    assert "uv sync --extra mcp" in capsys.readouterr().err


def test_read_constitution_missing_returns_helpful_message(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "noconst"], cwd=tmp_path) == 0
    toolset = SpechatchMCPToolset(tmp_path)
    msg = toolset.read_constitution()
    assert "spechatch constitute" in msg
    assert render_constitution_markdown is not None


def test_run_mcp_server_tty_hint_and_clean_ctrl_c(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import sys

    from spechatch import mcp_server

    assert run_cli(["init", "--project", "mcptty"], cwd=tmp_path) == 0
    capsys.readouterr()

    class _FakeMCP:
        def __init__(self, *, raise_interrupt: bool = False) -> None:
            self.raise_interrupt = raise_interrupt
            self.called_with: tuple[Any, ...] = ()

        def run(self, **kwargs: Any) -> None:
            self.called_with = (kwargs,)
            if self.raise_interrupt:
                raise KeyboardInterrupt()

    class _FakeStream:
        def __init__(self, tty: bool) -> None:
            self._tty = tty

        def isatty(self) -> bool:
            return self._tty

    # 1. Interactive TTY prints hint to stderr (never stdout) and handles Ctrl+C cleanly
    monkeypatch.setattr(sys, "stdin", _FakeStream(tty=True))
    monkeypatch.setattr(
        mcp_server,
        "create_mcp_server",
        lambda *a, **kw: _FakeMCP(raise_interrupt=True),
    )
    rc = run_cli(["mcp"], cwd=tmp_path)
    captured = capsys.readouterr()
    assert rc == 0
    assert captured.out == ""
    assert "listening on stdio" in captured.err
    assert "spechatch MCP server stopped." in captured.err

    # 2. Non-TTY (piped IDE client) stays completely silent on stdout and stderr
    monkeypatch.setattr(sys, "stdin", _FakeStream(tty=False))
    monkeypatch.setattr(
        mcp_server,
        "create_mcp_server",
        lambda *a, **kw: _FakeMCP(raise_interrupt=False),
    )
    rc_pipe = run_cli(["mcp"], cwd=tmp_path)
    captured_pipe = capsys.readouterr()
    assert rc_pipe == 0
    assert captured_pipe.out == ""
    assert captured_pipe.err == ""

    # 3. Single SIGINT in stdio mode exits immediately via os._exit(0) without hanging
    import os
    import signal

    exit_codes: list[int] = []
    monkeypatch.setattr(os, "_exit", lambda code: exit_codes.append(code))
    monkeypatch.setattr(sys, "stdin", _FakeStream(tty=True))

    class _SigintFakeMCP:
        def run(self, **kwargs: Any) -> None:
            handler = signal.getsignal(signal.SIGINT)
            assert callable(handler)
            handler(signal.SIGINT, None)

    monkeypatch.setattr(mcp_server, "create_mcp_server", lambda *a, **kw: _SigintFakeMCP())
    prev_handler = signal.getsignal(signal.SIGINT)
    rc_sig = run_cli(["mcp"], cwd=tmp_path)
    captured_sig = capsys.readouterr()
    assert rc_sig == 0
    assert exit_codes == [0]
    assert "spechatch MCP server stopped." in captured_sig.err
    assert signal.getsignal(signal.SIGINT) is prev_handler
