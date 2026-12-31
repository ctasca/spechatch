"""Tests for the native spechatch MCP server, resources, local/remote tools, and CLI."""

from __future__ import annotations

import asyncio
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


EXPECTED_MCP_TOOL_ANNOTATIONS: dict[str, dict[str, bool]] = {
    "spechatch_context": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
    "spechatch_new_spec": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
    "spechatch_clarify": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "spechatch_verify": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "spechatch_roadmap_sync": {
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": True,
        "openWorldHint": True,
    },
    "spechatch_spec_lifecycle": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
    "spechatch_epic": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
    "spechatch_doctor": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
    "spechatch_security": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "spechatch_test_run": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
    "spechatch_version": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
}


def test_mcp_server_all_11_tools_declare_four_boolean_annotations(tmp_path: Path) -> None:
    """Every registered MCP tool declares all four explicit boolean ToolAnnotations hints."""
    assert run_cli(["init", "--project", "mcpann"], cwd=tmp_path) == 0

    server = create_mcp_server(tmp_path)
    tools = asyncio.run(server.list_tools())
    tools_by_name = {tool.name: tool for tool in tools}

    assert set(tools_by_name.keys()) == set(EXPECTED_MCP_TOOL_ANNOTATIONS.keys())
    assert len(tools_by_name) == 11

    for name, expected_hints in EXPECTED_MCP_TOOL_ANNOTATIONS.items():
        tool = tools_by_name[name]
        assert tool.annotations is not None, f"{name} is missing ToolAnnotations"
        dumped = tool.annotations.model_dump(by_alias=True)
        for hint_key, expected_val in expected_hints.items():
            assert hint_key in dumped, f"{name} missing {hint_key}"
            actual_val = dumped[hint_key]
            assert isinstance(actual_val, bool), f"{name}.{hint_key} must be bool"
            assert actual_val is expected_val, (
                f"{name}.{hint_key}: expected {expected_val}, got {actual_val}"
            )


def _call_mcp_tool_json(server: Any, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Invoke a registered MCP tool by exact name and decode its JSON payload."""
    result = asyncio.run(server.call_tool(tool_name, arguments))
    # mcp 2.x returns (content_blocks, structured_dict) or CallToolResult/list
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return result[1]
    if isinstance(result, dict):
        return result
    content = getattr(result, "content", result)
    assert content, f"{tool_name} returned empty content"
    first = content[0]
    text = getattr(first, "text", str(first))
    parsed = json.loads(text)
    assert isinstance(parsed, dict)
    return parsed


def test_mcp_server_call_all_11_tools_and_actions_by_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise all 11 registered MCP tools and consolidated actions through MCPServer.call_tool."""
    db_file = tmp_path / "mcp_all11.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    clear_engine_cache()
    get_settings.cache_clear()

    repo = tmp_path / "repo"
    repo.mkdir()
    assert run_cli(["init", "--project", "mcpall"], cwd=repo) == 0
    assert run_cli(["constitute"], cwd=repo) == 0
    (repo / "VERSION").write_text("0.1.0\n", encoding="utf-8")

    app = create_app()
    with TestClient(app) as client:
        _bridge_urlopen(monkeypatch, client)
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "mcpall", "name": "MCP All 11"},
            ).status_code
            == 201
        )

        server = create_mcp_server(repo)

        # 1. spechatch_doctor (remote_only=True healthcheck + full local doctor)
        hc = _call_mcp_tool_json(
            server, "spechatch_doctor", {"remote_only": True, "db_only": False}
        )
        assert hc["ok"] is True
        doc = _call_mcp_tool_json(server, "spechatch_doctor", {"skip_remote": True})
        assert "checks" in doc and "passed" in doc

        # 2. spechatch_new_spec (epic, spec, brainstorm)
        epic = _call_mcp_tool_json(
            server,
            "spechatch_new_spec",
            {"kind": "epic", "title": "All Tools Epic", "remote": True},
        )
        assert epic["id"] == "E-0001"
        spec = _call_mcp_tool_json(
            server,
            "spechatch_new_spec",
            {"kind": "spec", "title": "Core Tool Spec", "epic_id": "E-0001", "remote": True},
        )
        assert spec["id"] == "000001"
        bs = _call_mcp_tool_json(
            server,
            "spechatch_new_spec",
            {"kind": "brainstorm", "title": "Promote Idea", "remote": False},
        )
        assert bs["id"] == "BS-0001"

        # 3. spechatch_context (list_only=True + full context)
        listed = _call_mcp_tool_json(
            server, "spechatch_context", {"list_only": True, "kind": "spec"}
        )
        assert listed["count"] == 1
        ctx = _call_mcp_tool_json(server, "spechatch_context", {"spec_id": "000001"})
        assert ctx["project"] == "mcpall"
        assert ctx["spec"]["id"] == "000001"

        # 4. spechatch_clarify
        clarify = _call_mcp_tool_json(server, "spechatch_clarify", {"spec_id": "000001"})
        assert clarify["spec_id"] == "000001"

        # 5. spechatch_spec_lifecycle (step, promote, claim, release, revise)
        step = _call_mcp_tool_json(
            server, "spechatch_spec_lifecycle", {"action": "step", "spec_id": "000001"}
        )
        assert step["tasks_total"] == 2
        promoted = _call_mcp_tool_json(
            server,
            "spechatch_spec_lifecycle",
            {"action": "promote", "spec_id": "BS-0001", "to_kind": "spec", "remote": False},
        )
        assert promoted["source_id"] == "BS-0001"
        assert promoted["id"] == "000002"
        claimed = _call_mcp_tool_json(
            server,
            "spechatch_spec_lifecycle",
            {"action": "claim", "spec_id": "000001", "ttl_seconds": 600},
        )
        assert claimed["claimed_by"] == "anonymous"
        released = _call_mcp_tool_json(
            server,
            "spechatch_spec_lifecycle",
            {"action": "release", "spec_id": "000001"},
        )
        assert released["claimed_by"] is None
        revised = _call_mcp_tool_json(
            server,
            "spechatch_spec_lifecycle",
            {
                "action": "revise",
                "spec_id": "000001",
                "summary": "Add hints",
                "added": ["All four hints"],
            },
        )
        assert revised["rev"] == 2
        with pytest.raises(Exception) as exc_info:
            _call_mcp_tool_json(
                server, "spechatch_spec_lifecycle", {"action": "revise", "spec_id": "000001"}
            )
        err_text = f"{exc_info.value} {exc_info.value.__cause__ or ''}"
        assert "summary" in err_text or "spechatch_spec_lifecycle" in err_text

        # 6. spechatch_roadmap_sync
        synced = _call_mcp_tool_json(server, "spechatch_roadmap_sync", {"remote": False})
        assert "changed" in synced

        # 7. spechatch_verify (verify, inspect, all)
        verified = _call_mcp_tool_json(server, "spechatch_verify", {})
        assert verified["passed"] is True
        insp = _call_mcp_tool_json(
            server, "spechatch_verify", {"mode": "inspect", "spec_id": "000001"}
        )
        assert insp["specs_inspected"] == 1
        both = _call_mcp_tool_json(server, "spechatch_verify", {"mode": "all", "spec_id": "000001"})
        assert both["mode"] == "all"
        assert "verify" in both and "inspect" in both

        # 8. spechatch_epic (status + next)
        ep_status = _call_mcp_tool_json(
            server, "spechatch_epic", {"epic_id": "E-0001", "action": "status"}
        )
        assert ep_status["epic_id"] == "E-0001"
        ep_next = _call_mcp_tool_json(
            server, "spechatch_epic", {"epic_id": "E-0001", "action": "next"}
        )
        assert ep_next["epic_id"] == "E-0001"

        # 9. spechatch_version
        ver = _call_mcp_tool_json(
            server,
            "spechatch_version",
            {"action": "show", "remote": False},
        )
        assert ver["version"] == "0.1.0"

        # 10. spechatch_security (audit, scan, all)
        sec_audit = _call_mcp_tool_json(server, "spechatch_security", {"mode": "audit"})
        assert sec_audit["project"] == "mcpall"
        sec_scan = _call_mcp_tool_json(server, "spechatch_security", {"mode": "scan"})
        assert sec_scan["project"] == "mcpall"
        sec_all = _call_mcp_tool_json(server, "spechatch_security", {"mode": "all"})
        assert sec_all["project"] == "mcpall"

        # 11. spechatch_test_run
        test_res = _call_mcp_tool_json(server, "spechatch_test_run", {"remote": False})
        assert "No test runners configured" in test_res["error"]

    clear_engine_cache()
    get_settings.cache_clear()


def test_mcp_all_11_tools_have_rich_descriptions_and_parameter_schemas(tmp_path: Path) -> None:
    """HF-0009 + 000094 + HF-0016: All 11 MCP tools have rich yet compact docstrings and 100% parameter descriptions."""
    pytest.importorskip("mcp")
    assert run_cli(["init", "--project", "tdqs"], cwd=tmp_path) == 0

    server = create_mcp_server(tmp_path)
    tools = asyncio.run(server.list_tools())
    assert len(tools) == 11

    by_name = {tool.name: tool for tool in tools}
    clarify_desc = (by_name["spechatch_clarify"].description or "").strip()
    assert "spechatch_verify" in clarify_desc
    assert "spechatch_spec_lifecycle" in clarify_desc
    assert "mark_clarified" in clarify_desc
    assert "ROADMAP.md" in clarify_desc

    doctor_desc = (by_name["spechatch_doctor"].description or "").strip()
    assert "read-only" in doctor_desc.lower()
    assert "secret" in doctor_desc.lower()
    assert "echoing" in doctor_desc.lower()

    test_run_desc = (by_name["spechatch_test_run"].description or "").strip()
    assert "runner" in test_run_desc
    assert "commit" in test_run_desc
    assert "branch" in test_run_desc
    assert "remote" in test_run_desc

    for tool in tools:
        desc = (tool.description or "").strip()
        assert len(desc) >= 120, f"{tool.name} description too short ({len(desc)} chars): {desc!r}"
        assert len(desc) <= 600, f"{tool.name} description too long ({len(desc)} chars): {desc!r}"

        wire = tool.model_dump(by_alias=True)
        props = (wire.get("inputSchema") or {}).get("properties", {})
        assert props, f"{tool.name} expected at least one parameter in inputSchema"
        for param_name, schema in props.items():
            param_desc = str(schema.get("description", "")).strip()
            assert param_desc, f"{tool.name}.{param_name} is missing a JSON Schema 'description'"
            assert len(param_desc) >= 20, (
                f"{tool.name}.{param_name} description too terse: {param_desc!r}"
            )


def test_mcp_schema_token_budget_stays_compact(tmp_path: Path) -> None:
    """000094 (AC-4) + HF-0016: Guard full (<=18,500 chars) and core (<=8,500 chars) MCP schema footprints."""
    pytest.importorskip("mcp")
    from spechatch.doctor import _measure_mcp_profile_chars

    assert run_cli(["init", "--project", "tokguard"], cwd=tmp_path) == 0
    full_metrics = _measure_mcp_profile_chars(tmp_path, "full")
    core_metrics = _measure_mcp_profile_chars(tmp_path, "core")
    assert full_metrics is not None and core_metrics is not None
    full_count, full_chars = full_metrics
    core_count, core_chars = core_metrics
    assert full_count == 11
    assert core_count == 5
    assert full_chars <= 18_500, f"full MCP schema grew to {full_chars} chars (limit 18,500)"
    assert core_chars <= 8_500, f"core MCP schema grew to {core_chars} chars (limit 8,500)"


def test_mcp_verify_accepts_diff_base_spec_id_and_strict_scope(tmp_path: Path) -> None:
    """000113 (AC-8): spechatch_verify MCP tool supports diff_base, spec_id, and strict_scope."""
    assert run_cli(["init", "--project", "mcpver"], cwd=tmp_path) == 0
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    toolset = SpechatchMCPToolset(cwd=tmp_path)
    res = toolset.verify(staged=False, diff_base=None, spec_id=None, strict_scope=False)
    assert res["passed"] is True

    # Invalid diff_base returns structured error JSON cleanly
    err_res = toolset.verify(diff_base="nonexistent-ref-xyz")
    assert "error" in err_res


def test_mcp_tdqs_disambiguation_boundaries(tmp_path: Path) -> None:
    """HF-0018 (AC-1): Tool descriptions state sharp, non-overlapping boundaries."""
    pytest.importorskip("mcp")
    assert run_cli(["init", "--project", "tdqs"], cwd=tmp_path) == 0
    server = create_mcp_server(tmp_path)
    tools = {t.name: (t.description or "") for t in asyncio.run(server.list_tools())}

    assert "Never checks drift" in tools["spechatch_context"]
    assert "Drafting-phase ambiguity editor" in tools["spechatch_clarify"]
    assert "pre-commit/CI pass-fail gate" in tools["spechatch_verify"]
    assert "Single-spec state transitions" in tools["spechatch_spec_lifecycle"]
    assert "Repository-wide ROADMAP.md regenerator" in tools["spechatch_roadmap_sync"]
    assert "Operational setup and connectivity diagnostics" in tools["spechatch_doctor"]
    assert "spechatch_security" in tools["spechatch_doctor"]
    assert "Threat and vulnerability scanner" in tools["spechatch_security"]
    assert "spechatch_doctor" in tools["spechatch_security"]


def test_mcp_profile_core_vs_full_and_env_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """000077 (AC-1, AC-2, AC-3): core profile registers 5 tools + 3 resources; CLI overrides env."""
    pytest.importorskip("mcp")
    from spechatch.mcp_server import MCP_CORE_TOOLS, MCPServerError

    monkeypatch.delenv("SPECHATCH_MCP_PROFILE", raising=False)
    assert run_cli(["init", "--project", "prof"], cwd=tmp_path) == 0

    # AC-1: default is full (11 tools + 3 resources)
    full_server = create_mcp_server(tmp_path)
    full_tools = {t.name for t in asyncio.run(full_server.list_tools())}
    full_resources = {str(r.uri) for r in asyncio.run(full_server.list_resources())}
    assert len(full_tools) == 11
    assert full_resources == {
        "spechatch://constitution",
        "spechatch://roadmap",
        "spechatch://config",
    }

    # AC-2: explicit profile="core" registers strictly the 5 core tools + 3 resources
    core_server = create_mcp_server(tmp_path, profile="core")
    core_tools = {t.name for t in asyncio.run(core_server.list_tools())}
    core_resources = {str(r.uri) for r in asyncio.run(core_server.list_resources())}
    assert core_tools == MCP_CORE_TOOLS
    assert len(core_tools) == 5
    assert core_resources == full_resources

    # AC-2 via env var SPECHATCH_MCP_PROFILE=core
    monkeypatch.setenv("SPECHATCH_MCP_PROFILE", "core")
    env_core_server = create_mcp_server(tmp_path)
    env_core_tools = {t.name for t in asyncio.run(env_core_server.list_tools())}
    assert env_core_tools == MCP_CORE_TOOLS

    # AC-3: explicit profile="full" overrides SPECHATCH_MCP_PROFILE=core
    override_server = create_mcp_server(tmp_path, profile="full")
    override_tools = {t.name for t in asyncio.run(override_server.list_tools())}
    assert len(override_tools) == 11

    # Invalid profile raises MCPServerError
    with pytest.raises(MCPServerError, match="Invalid MCP profile"):
        create_mcp_server(tmp_path, profile="minimal")  # type: ignore[arg-type]

    # Invalid SPECHATCH_MCP_PROFILE raises MCPServerError
    monkeypatch.setenv("SPECHATCH_MCP_PROFILE", "bogus")
    with pytest.raises(MCPServerError, match="SPECHATCH_MCP_PROFILE"):
        create_mcp_server(tmp_path)


def test_mcp_cli_forwards_profile_argument(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """000077 (AC-2, AC-3): `spechatch mcp --profile core|full` forwards profile to run_mcp_server."""
    captured: dict[str, object] = {}

    def _fake_run_mcp_server(cwd: Path, **kwargs: object) -> None:
        captured["cwd"] = cwd
        captured.update(kwargs)

    monkeypatch.setattr("spechatch.cli.run_mcp_server", _fake_run_mcp_server)

    assert run_cli(["mcp", "--profile", "core"], cwd=tmp_path) == 0
    assert captured["profile"] == "core"

    captured.clear()
    assert run_cli(["mcp"], cwd=tmp_path) == 0
    assert captured["profile"] is None


def test_mcp_context_touched_files_prioritizes_decisions(tmp_path: Path) -> None:
    """000077 (AC-4, AC-5): touched_files prioritizes matching active decisions with or without spec_id."""
    assert run_cli(["init", "--project", "ctxscope"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Auth Refactor"], cwd=tmp_path) == 0

    # Add files: ["src/auth/login.py"] to spec 000001
    spec_file = next((tmp_path / "specs").glob("000001-*/specification.md"))
    spec_text = spec_file.read_text(encoding="utf-8")
    spec_file.write_text(
        spec_text.replace("status: draft\n", "status: draft\nfiles:\n  - src/auth/login.py\n", 1),
        encoding="utf-8",
    )

    # Create two standalone active decisions with distinct scopes
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "Use Argon2id for password hashes",
                "--reason",
                "Memory-hard hashing resists GPU cracking",
                "--scope",
                "src/auth/**",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "Store monetary amounts as integer minor units",
                "--reason",
                "Avoid binary floating-point rounding drift",
                "--scope",
                "src/billing/**",
            ],
            cwd=tmp_path,
        )
        == 0
    )

    toolset = SpechatchMCPToolset(tmp_path)

    # Empty / whitespace-only touched_files without spec_id omits matches_spec_scope
    ctx_empty = toolset.context(touched_files=["", "   "], remote=False)
    assert len(ctx_empty["active_decisions"]) == 2
    assert all("matches_spec_scope" not in d for d in ctx_empty["active_decisions"])

    # AC-4: touched_files without spec_id puts billing decision first with matches_spec_scope=True
    ctx_billing = toolset.context(touched_files=["src/billing/invoice.py"], remote=False)
    decisions_billing = ctx_billing["active_decisions"]
    assert decisions_billing[0]["id"] == "DEC-0002"
    assert decisions_billing[0]["matches_spec_scope"] is True
    assert decisions_billing[1]["id"] == "DEC-0001"
    assert decisions_billing[1]["matches_spec_scope"] is False

    # AC-5: spec_id (src/auth/login.py) + touched_files (src/billing/invoice.py) matches both
    ctx_merged = toolset.context(
        spec_id="000001",
        touched_files=["src/billing/invoice.py", "src/auth/login.py"],
        remote=False,
    )
    decisions_merged = ctx_merged["active_decisions"]
    assert {d["id"] for d in decisions_merged} == {"DEC-0001", "DEC-0002"}
    assert all(d["matches_spec_scope"] is True for d in decisions_merged)


def test_mcp_spechatch_epic_local_fallback_and_remote_modes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """000095 (AC-1, AC-2, AC-3, AC-5): spechatch_epic works locally and handles remote=None/False/True."""
    pytest.importorskip("mcp")
    empty_env = tmp_path / "empty.env"
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:1")
    get_settings.cache_clear()

    assert run_cli(["init", "--project", "epicoffline"], cwd=tmp_path, global_env=empty_env) == 0
    assert (
        run_cli(["new", "epic", "Offline Epic", "--local"], cwd=tmp_path, global_env=empty_env) == 0
    )
    assert (
        run_cli(
            ["new", "spec", "Step One", "--epic", "E-0001", "--local"],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )
    assert (
        run_cli(
            [
                "new",
                "spec",
                "Step Two",
                "--epic",
                "E-0001",
                "--depends-on",
                "000001",
                "--local",
            ],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )

    server = create_mcp_server(tmp_path, global_env=empty_env)

    # remote=False -> local computation without network
    st_local = _call_mcp_tool_json(
        server, "spechatch_epic", {"epic_id": "E-0001", "action": "status", "remote": False}
    )
    assert st_local["epic_id"] == "E-0001"
    assert st_local["source"] == "local"
    assert st_local["leases_checked"] is False
    assert st_local["total"] == 2
    assert st_local["ready"] == 1
    assert st_local["blocked"] == 1
    assert "remote_warning" not in st_local

    nx_local = _call_mcp_tool_json(
        server, "spechatch_epic", {"epic_id": "E-0001", "action": "next", "remote": False}
    )
    assert nx_local["source"] == "local"
    assert nx_local["leases_checked"] is False
    assert [item["spec_id"] for item in nx_local["ready"]] == ["000001"]

    # remote=True without Incubator -> strict error, no fallback
    st_remote_err = _call_mcp_tool_json(
        server, "spechatch_epic", {"epic_id": "E-0001", "action": "status", "remote": True}
    )
    assert "error" in st_remote_err

    # remote=None with SPECHATCH_INCUBATOR_AUTO_SYNC=true and no Incubator -> graceful fallback
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "true")
    get_settings.cache_clear()
    st_fallback = _call_mcp_tool_json(
        server, "spechatch_epic", {"epic_id": "E-0001", "action": "status"}
    )
    assert st_fallback["source"] == "local"
    assert st_fallback["leases_checked"] is False
    assert st_fallback.get("remote_warning")

    nx_fallback = _call_mcp_tool_json(
        server, "spechatch_epic", {"epic_id": "E-0001", "action": "next"}
    )
    assert nx_fallback["source"] == "local"
    assert nx_fallback.get("remote_warning")

    # Missing epic -> clear error
    missing = _call_mcp_tool_json(
        server, "spechatch_epic", {"epic_id": "E-9999", "action": "status", "remote": False}
    )
    assert "not found" in missing["error"]
    get_settings.cache_clear()


def test_hf0035_mcp_auto_discovers_project_root_from_workspace_plugin_and_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF-0035 AC-1..AC-3: bounded parent walk-up, explicit --config root, and .git boundary."""
    empty_env = tmp_path / "empty.env"
    repo = tmp_path / "my-repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    assert run_cli(["init", "--project", "plugin-demo"], cwd=repo, global_env=empty_env) == 0
    assert run_cli(["constitute"], cwd=repo, global_env=empty_env) == 0
    assert run_cli(["roadmap", "sync", "--local"], cwd=repo, global_env=empty_env) == 0

    # AC-1: Launch from .agents/plugins/spechatch/ workspace plugin directory
    plugin_dir = repo / ".agents" / "plugins" / "spechatch"
    plugin_dir.mkdir(parents=True)
    toolset_plugin = SpechatchMCPToolset(cwd=plugin_dir, global_env=empty_env)
    assert toolset_plugin.cwd == repo.resolve()
    ctx = toolset_plugin.context(remote=False)
    assert "error" not in ctx
    assert ctx["project"] == "plugin-demo"
    doc = toolset_plugin.doctor(skip_remote=True)
    assert doc["passed"] is True, doc

    # AC-2: Explicit --config from outside the repository resolves cwd to config's parent
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    toolset_cfg = SpechatchMCPToolset(
        cwd=outside_dir,
        config_path=repo / "spechatch.project.yml",
        global_env=empty_env,
    )
    assert toolset_cfg.cwd == repo.resolve()
    ctx_cfg = toolset_cfg.context(remote=False)
    assert ctx_cfg["project"] == "plugin-demo"

    # AC-2b: Absolute SPECHATCH_CONFIG env var also resolves cwd to config's parent
    monkeypatch.setenv("SPECHATCH_CONFIG", str(repo / "spechatch.project.yml"))
    get_settings.cache_clear()
    try:
        toolset_env = SpechatchMCPToolset(cwd=outside_dir, global_env=empty_env)
        assert toolset_env.cwd == repo.resolve()
    finally:
        monkeypatch.delenv("SPECHATCH_CONFIG", raising=False)
        get_settings.cache_clear()

    # AC-3a: Nested Git repo without spechatch.project.yml MUST NOT escape past its .git root
    nested_repo = repo / "vendor" / "other-git-repo"
    (nested_repo / ".git").mkdir(parents=True)
    nested_sub = nested_repo / "sub" / "pkg"
    nested_sub.mkdir(parents=True)
    toolset_nested = SpechatchMCPToolset(cwd=nested_sub, global_env=empty_env)
    assert toolset_nested.cwd == nested_sub.resolve()

    # AC-3b: Empty container directory (no .git, no config) fails open without raising
    isolated_empty = tmp_path / "empty-container"
    isolated_empty.mkdir()
    toolset_empty = SpechatchMCPToolset(cwd=isolated_empty, global_env=empty_env)
    assert toolset_empty.cwd == isolated_empty.resolve()
