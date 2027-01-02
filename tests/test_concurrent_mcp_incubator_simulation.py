"""Spec 000127: 5-developer concurrent MCP, Incubator, and Live Spec Board simulation.

Exercises 5 concurrent `spechatch mcp` stdio client sessions (each rooted in its own
isolated temporary Git repository with a distinct developer API key) plus a 6th
concurrent Live Spec Board viewer (authenticated BoardSession cookie + open SSE stream
+ `/board/data` polling) against a real live `uvicorn` Incubator HTTP server.

Parametrized across SQLite (always executed in `make test`), PostgreSQL
(`INCUBATOR_TEST_POSTGRES_URL`), and MySQL (`INCUBATOR_TEST_MYSQL_URL`).
"""

from __future__ import annotations

import asyncio
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
import yaml
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from spechatch.cli import _build_incubator_server, run_cli
from spechatch.incubator.database import clear_engine_cache
from spechatch.incubator.events import get_event_bus
from spechatch.incubator.routes_board import BOARD_COOKIE_NAME
from spechatch.settings import get_settings

NUM_DEVS = 5
ADMIN_KEY = "shk_sim_admin_secret_000127"


@dataclass
class DevAccount:
    index: int
    username: str
    api_key: str
    repo_dir: Path


@dataclass
class BoardWatcherResult:
    sse_status: int = 0
    sse_events: list[str] = field(default_factory=list)
    mid_burst_snapshots: int = 0
    errors: list[str] = field(default_factory=list)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_json(
    base_url: str,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, Any] | list[Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_headers = {"Accept": "application/json"}
    if data is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        headers=req_headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body: dict[str, Any] | list[Any] = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            body = {"raw": raw}
        return exc.code, body


def _wait_for_health(base_url: str, timeout_s: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_err: str = ""
    while time.monotonic() < deadline:
        try:
            status, _ = _http_json(base_url, "GET", "/api/spechatch/v1/health", timeout=2.0)
            if status == 200:
                return
            last_err = f"HTTP {status}"
        except Exception as exc:  # pragma: no cover - transient startup retry
            last_err = str(exc)
        time.sleep(0.05)
    raise RuntimeError(f"Ephemeral Incubator failed to become healthy: {last_err}")


def _resolve_backend_db_url(backend: str, tmp_path: Path) -> str:
    if backend == "sqlite":
        return f"sqlite:///{(tmp_path / 'incubator_sim.db').as_posix()}"
    if backend == "postgres":
        url = os.environ.get("INCUBATOR_TEST_POSTGRES_URL", "").strip()
        if not url:
            pytest.skip("Set INCUBATOR_TEST_POSTGRES_URL to run PostgreSQL concurrency simulation")
        return url
    if backend == "mysql":
        url = os.environ.get("INCUBATOR_TEST_MYSQL_URL", "").strip()
        if not url:
            pytest.skip("Set INCUBATOR_TEST_MYSQL_URL to run MySQL concurrency simulation")
        return url
    if backend == "mariadb":
        url = os.environ.get("INCUBATOR_TEST_MARIADB_URL", "").strip()
        if not url:
            pytest.skip("Set INCUBATOR_TEST_MARIADB_URL to run MariaDB concurrency simulation")
        return url
    raise ValueError(f"Unsupported backend: {backend}")


def _scaffold_dev_repo(
    repo_dir: Path,
    *,
    project_slug: str,
    dev_index: int,
    empty_env: Path,
) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    assert run_cli(["init", "--project", project_slug], cwd=repo_dir, global_env=empty_env) == 0
    assert run_cli(["constitute"], cwd=repo_dir, global_env=empty_env) == 0

    # Configure a fast deterministic Python runner that writes JUnit XML for dev_index
    test_rel = f"tests/test_dev_{dev_index}.py"
    runner_script = repo_dir / "fast_junit_runner.py"
    runner_script.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        f'xml = \'<testsuite tests="1" failures="0">'
        f'<testcase classname="tests.test_dev_{dev_index}" '
        f'name="test_dev_{dev_index}_ok" file="{test_rel}"/>'
        "</testsuite>'\n"
        "Path(sys.argv[1]).write_text(xml, encoding='utf-8')\n",
        encoding="utf-8",
    )
    strict_verify = dev_index <= 3
    cfg_path = repo_dir / "spechatch.project.yml"
    cfg_data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    cfg_data.setdefault("tests", {})["runners"] = {
        "fast": {"command": f'"{sys.executable}" "{runner_script.as_posix()}" {{report}}'}
    }
    cfg_data["verify"] = {
        "live_spec_drift": strict_verify,
        "strict_scope": strict_verify,
        "lint_tests": strict_verify,
    }
    cfg_path.write_text(yaml.safe_dump(cfg_data, sort_keys=False), encoding="utf-8")

    src_dir = repo_dir / "src" / f"dev_{dev_index}"
    src_dir.mkdir(parents=True, exist_ok=True)
    (src_dir / "__init__.py").write_text("", encoding="utf-8")
    (src_dir / "feature.py").write_text(
        f"def dev_value() -> int:\n    return {dev_index}\n",
        encoding="utf-8",
    )

    (repo_dir / "tests").mkdir(exist_ok=True)
    if strict_verify:
        (repo_dir / test_rel).write_text(
            f"from src.dev_{dev_index}.feature import dev_value\n\n\n"
            f"def test_dev_{dev_index}_ok() -> None:\n"
            f"    assert dev_value() == {dev_index}\n",
            encoding="utf-8",
        )
    else:
        # Deliberately vacuous stub to verify lint_tests=False does not fail
        (repo_dir / test_rel).write_text(
            f"def test_dev_{dev_index}_ok() -> None:\n    assert True\n",
            encoding="utf-8",
        )
    (repo_dir / "pyproject.toml").write_text(
        f'[project]\nname = "{project_slug}"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (repo_dir / "README.md").write_text(
        f"# {project_slug}\n\n![Version](https://img.shields.io/badge/version-0.1.0-6366f1)\n",
        encoding="utf-8",
    )

    # Initialize isolated git repository on a feature branch
    git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    subprocess.run(
        ["git", "init", "-b", f"feature/dev-{dev_index}"],
        cwd=repo_dir,
        env=git_env,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", f"Dev {dev_index}"],
        cwd=repo_dir,
        env=git_env,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", f"dev{dev_index}@example.com"],
        cwd=repo_dir,
        env=git_env,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "add", "."], cwd=repo_dir, env=git_env, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "chore: init sim repo"],
        cwd=repo_dir,
        env=git_env,
        check=True,
        capture_output=True,
    )


def _redeem_board_cookie(base_url: str, project_slug: str, viewer_key: str) -> str:
    status, body = _http_json(
        base_url,
        "POST",
        f"/api/spechatch/v1/projects/{project_slug}/board/session",
        headers={"Authorization": f"Bearer {viewer_key}"},
        payload={"ttl_seconds": 3600, "view": "board"},
    )
    assert status == 200, f"Board session creation failed: {status} {body}"
    assert isinstance(body, dict)
    launch_url = str(body["launch_url"])
    ticket = parse_qs(urlparse(launch_url).query)["ticket"][0]

    parsed = urlparse(base_url)
    conn = http.client.HTTPConnection(parsed.hostname or "127.0.0.1", parsed.port or 80, timeout=10)
    try:
        conn.request("GET", f"/ui/projects/{project_slug}/board/redeem?ticket={ticket}")
        resp = conn.getresponse()
        resp.read()
        assert resp.status == 303, f"Expected 303 on board redeem, got {resp.status}"
        set_cookie = resp.getheader("Set-Cookie") or ""
        assert f"{BOARD_COOKIE_NAME}=" in set_cookie
        return set_cookie.split(";", 1)[0]
    finally:
        conn.close()


def _run_board_sse_watcher(
    *,
    host: str,
    port: int,
    project_slug: str,
    cookie_header: str,
    ready_event: threading.Event,
    stop_polling: threading.Event,
    result: BoardWatcherResult,
) -> None:
    """6th concurrent client: holds open SSE stream + polls `/board/data` during the burst."""

    def _poller() -> None:
        base_url = f"http://{host}:{port}"
        report_cycle: tuple[dict[str, object], ...] = (
            {"report_type": "roadmap_summary", "audience": "stakeholders"},
            {"report_type": "retro", "window": "30d"},
            {"report_type": "changelog", "include_unreleased": True},
            {"report_type": "estimate_calibrate"},
            {"report_type": "understand", "spec_id": "000001", "brief_audience": "non-technical"},
        )
        tick = 0
        while not stop_polling.is_set():
            try:
                st, payload = _http_json(
                    base_url,
                    "GET",
                    f"/api/spechatch/v1/projects/{project_slug}/board/data",
                    headers={"Cookie": cookie_header},
                    timeout=10.0,
                )
                if st == 200 and isinstance(payload, dict) and "nodes" in payload:
                    result.mid_burst_snapshots += 1
                else:
                    result.errors.append(f"board/data unexpected status={st}")

                rep_req = report_cycle[tick % len(report_cycle)]
                tick += 1
                rst, rpayload = _http_json(
                    base_url,
                    "POST",
                    f"/api/spechatch/v1/projects/{project_slug}/board/reports",
                    payload=rep_req,
                    headers={"Cookie": cookie_header, "X-SpecHatch-Board": "1"},
                    timeout=10.0,
                )
                if not (rst == 200 and isinstance(rpayload, dict) and "markdown" in rpayload):
                    result.errors.append(
                        f"board/reports ({rep_req['report_type']}) unexpected status={rst}"
                    )
            except Exception as exc:
                result.errors.append(f"board/data error: {exc}")
            stop_polling.wait(0.15)

    poll_thread = threading.Thread(target=_poller, daemon=True)
    poll_thread.start()

    conn = http.client.HTTPConnection(host, port, timeout=20)
    try:
        conn.request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/events",
            headers={"Cookie": cookie_header, "Accept": "text/event-stream"},
        )
        resp = conn.getresponse()
        result.sse_status = resp.status
        ready_event.set()
        if resp.status != 200:
            result.errors.append(f"SSE status={resp.status}")
            return

        while True:
            raw_line = resp.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").strip()
            if line.startswith("event:"):
                result.sse_events.append(line.split(":", 1)[1].strip())
    except Exception as exc:
        if not stop_polling.is_set():
            result.errors.append(f"SSE stream error: {exc}")
    finally:
        ready_event.set()
        conn.close()
        poll_thread.join(timeout=5.0)


async def _call_mcp_json(
    session: ClientSession,
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    res = await session.call_tool(tool_name, arguments)
    assert res.content, f"{tool_name} returned empty content"
    first = res.content[0]
    text = getattr(first, "text", None)
    assert isinstance(text, str), f"{tool_name} returned non-text content: {first!r}"
    data = json.loads(text)
    assert isinstance(data, dict), f"{tool_name} returned non-dict JSON: {data!r}"
    return data


def _build_mcp_subprocess_env(
    *,
    base_url: str,
    dev: DevAccount,
    isolated_home: Path,
) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("SPECHATCH_")}
    env.update(
        {
            "HOME": str(isolated_home),
            "USERPROFILE": str(isolated_home),
            "SPECHATCH_URL": base_url,
            "SPECHATCH_API_KEY": dev.api_key,
            "SPECHATCH_AUTHOR": dev.username,
            "SPECHATCH_INCUBATOR_AUTO_SYNC": "true",
            "PYTHONUTF8": "1",
        }
    )
    return env


async def _simulate_developer(
    *,
    dev: DevAccount,
    project_slug: str,
    base_url: str,
    isolated_home: Path,
    shared_spec_id: str,
    shared_epic_id: str,
    barriers: dict[str, asyncio.Barrier],
) -> dict[str, Any]:
    """Run one developer's isolated `spechatch mcp` stdio session across synchronized waves."""
    # HF-0035: Launch dev-4 from an Antigravity workspace plugin subdirectory to verify
    # bounded parent-directory project root discovery under real multi-dev MCP concurrency.
    launch_cwd = dev.repo_dir
    if dev.index == 4:
        launch_cwd = dev.repo_dir / ".agents" / "plugins" / "spechatch"
        launch_cwd.mkdir(parents=True, exist_ok=True)
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from spechatch.cli import main; raise SystemExit(main())", "mcp"],
        cwd=str(launch_cwd),
        env=_build_mcp_subprocess_env(base_url=base_url, dev=dev, isolated_home=isolated_home),
    )

    async with (
        stdio_client(server_params) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()

        # Wave 1: Simultaneous doctor + context orientation
        await barriers["wave1"].wait()
        doctor_res = await _call_mcp_json(session, "spechatch_doctor", {"remote_only": True})
        assert doctor_res.get("ok") is True, f"dev-{dev.index} doctor failed: {doctor_res}"

        ctx_res = await _call_mcp_json(session, "spechatch_context", {"remote": True})
        assert "error" not in ctx_res, f"dev-{dev.index} context error: {ctx_res}"
        assert ctx_res.get("remote") is not None

        # Wave 2: Simultaneous atomic spec creation burst
        await barriers["wave2"].wait()
        new_args: dict[str, Any] = {
            "kind": "spec",
            "title": f"Concurrent Feature By Dev {dev.index}",
            "epic_id": shared_epic_id,
        }
        if dev.index == NUM_DEVS:
            # 000135: Link dev-5's spec downstream of shared_spec_id for invalidation SSE test
            new_args["depends_on"] = [shared_spec_id]
        new_res = await _call_mcp_json(session, "spechatch_new_spec", new_args)
        assert "error" not in new_res, f"dev-{dev.index} new_spec failed: {new_res}"
        spec_id = str(new_res["id"])
        assert new_res.get("auto_synced") is True

        # Link this dev's fast test file + declared scope globs + BDD AC in the newly scaffolded spec
        spec_md = dev.repo_dir / str(new_res["path"]) / "specification.md"
        raw_md = spec_md.read_text(encoding="utf-8")
        raw_md = raw_md.replace(
            "tests:\n  required: true",
            f"scope:\n  - src/dev_{dev.index}/**\n  - tests/test_dev_{dev.index}.py\n"
            f"tests:\n  required: true\n  files:\n    - tests/test_dev_{dev.index}.py",
        )
        raw_md = raw_md.replace(
            "- [ ] **AC-1:** WHEN <trigger or condition>, THE SYSTEM SHALL <observable behavior>.",
            f"- [ ] **AC-1:** **GIVEN** dev {dev.index} repo, **WHEN** tests run, **THEN** spec {spec_id} passes.",
        )
        spec_md.write_text(raw_md, encoding="utf-8")

        # Wave 3: Simultaneous soft-lease race on shared_spec_id
        await barriers["wave3"].wait()
        claim_res = await _call_mcp_json(
            session,
            "spechatch_spec_lifecycle",
            {
                "action": "claim",
                "spec_id": shared_spec_id,
                "ttl_seconds": 600,
            },
        )

        # Wave 4: Full SDD MCP lifecycle + concurrent test_run + roadmap_sync + epic + security + version
        await barriers["wave4"].wait()
        clarify_res = await _call_mcp_json(
            session,
            "spechatch_clarify",
            {"spec_id": spec_id, "mark_clarified": True, "remote": True},
        )
        assert "error" not in clarify_res, f"dev-{dev.index} clarify failed: {clarify_res}"

        inspect_res = await _call_mcp_json(
            session,
            "spechatch_verify",
            {"mode": "inspect", "spec_id": spec_id},
        )
        assert inspect_res.get("passed") is True, f"dev-{dev.index} inspect failed: {inspect_res}"

        trans_res = await _call_mcp_json(
            session,
            "spechatch_spec_lifecycle",
            {
                "action": "transition",
                "spec_id": spec_id,
                "status": "in_progress",
                "version": f"0.1.{dev.index}",
                "remote": True,
            },
        )
        assert "error" not in trans_res, f"dev-{dev.index} transition failed: {trans_res}"
        assert trans_res.get("version") == f"0.1.{dev.index}"

        epic_res = await _call_mcp_json(
            session,
            "spechatch_epic",
            {"action": "next", "epic_id": shared_epic_id, "remote": True},
        )
        assert "error" not in epic_res, f"dev-{dev.index} epic next failed: {epic_res}"

        test_res = await _call_mcp_json(
            session,
            "spechatch_test_run",
            {"runner": "fast", "branch": f"feature/dev-{dev.index}", "remote": True},
        )
        assert "error" not in test_res, f"dev-{dev.index} test_run failed: {test_res}"
        assert test_res.get("passed") is True
        assert spec_id in test_res.get("healthy_spec_ids", [])

        # 000134 & 000133: Each dev writes a unique local LL-* lesson (dev-1 includes error_signature)
        lessons_dir = dev.repo_dir / "specs" / "lessons"
        lessons_dir.mkdir(parents=True, exist_ok=True)
        dev_lesson_id = f"LL-{dev.index:04d}"
        err_sig_line = (
            'error_signature: "Simulated concurrency failure signature"\n' if dev.index == 1 else ""
        )
        (lessons_dir / f"{dev_lesson_id}-dev-{dev.index}.md").write_text(
            f"---\n"
            f"id: {dev_lesson_id}\n"
            f"title: Dev {dev.index} concurrent lesson\n"
            f"status: active\n"
            f"severity: high\n"
            f"source_spec: '{spec_id}'\n"
            f"{err_sig_line}"
            f"scope:\n"
            f"  - src/dev_{dev.index}/**\n"
            f"tags:\n"
            f"  - concurrency\n"
            f"---\n\n# {dev_lesson_id}\n",
            encoding="utf-8",
        )
        if dev.index == 1:
            # 000133: Verify failing JUnit traceback matches LL-0001 error_signature via MCP
            runner_script = dev.repo_dir / "fast_junit_runner.py"
            orig_runner_src = runner_script.read_text(encoding="utf-8")
            try:
                runner_script.write_text(
                    "import sys\n"
                    "from pathlib import Path\n"
                    'xml = \'<testsuite tests="1" failures="1">'
                    '<testcase classname="tests.test_dev_1" name="test_dev_1_ok" '
                    'file="tests/test_dev_1.py">'
                    '<failure message="RuntimeError">Simulated concurrency failure signature</failure>'
                    "</testcase></testsuite>'\n"
                    "Path(sys.argv[1]).write_text(xml, encoding='utf-8')\n"
                    "raise SystemExit(1)\n",
                    encoding="utf-8",
                )
                fail_res = await _call_mcp_json(
                    session,
                    "spechatch_test_run",
                    {"runner": "fast", "branch": "feature/dev-1", "remote": False},
                )
                assert fail_res.get("passed") is False
                matched_ids = [m["lesson_id"] for m in fail_res.get("matched_lessons", [])]
                assert "LL-0001" in matched_ids, f"Expected LL-0001 match, got: {fail_res}"
            finally:
                runner_script.write_text(orig_runner_src, encoding="utf-8")
        les_st, _les_body = _http_json(
            base_url,
            "PUT",
            f"/api/spechatch/v1/projects/{project_slug}/lessons/LL-0099",
            headers={"Authorization": f"Bearer {dev.api_key}"},
            payload={
                "lesson_id": "LL-0099",
                "title": f"Contested shared lesson updated by dev-{dev.index}",
                "status": "active",
                "severity": "critical",
                "source_spec": shared_spec_id,
                "scope": ["src/**"],
                "tags": ["contested"],
                "file_path": "specs/lessons/LL-0099-shared.md",
            },
        )
        assert les_st == 200, f"dev-{dev.index} contested LL-0099 upsert failed: status={les_st}"

        rm_res = await _call_mcp_json(
            session,
            "spechatch_roadmap_sync",
            {"remote": True},
        )
        assert "error" not in rm_res, f"dev-{dev.index} roadmap_sync failed: {rm_res}"

        if dev.index == NUM_DEVS:
            # 000135: Revise upstream shared_spec_id -> must emit spec.needs_revalidation SSE
            rev_res = await _call_mcp_json(
                session,
                "spechatch_spec_lifecycle",
                {
                    "action": "revise",
                    "spec_id": shared_spec_id,
                    "summary": "Concurrent upstream contract update",
                    "no_local_delta": True,
                },
            )
            assert "error" not in rev_res, f"dev-{dev.index} revise failed: {rev_res}"

        # 000136: Bounded repair loop telemetry on focused verify & context
        ver_spec = await _call_mcp_json(
            session,
            "spechatch_verify",
            {"mode": "verify", "spec_id": spec_id, "check_roadmap": False},
        )
        assert ver_spec.get("passed") is True, f"dev-{dev.index} focused verify failed: {ver_spec}"
        rl_ver = ver_spec.get("repair_loop") or {}
        assert rl_ver.get("verdict") == "accepted", f"Unexpected repair_loop: {ver_spec}"
        assert rl_ver.get("needs_human") is False
        ctx_spec = await _call_mcp_json(
            session,
            "spechatch_context",
            {"spec_id": spec_id, "remote": False},
        )
        assert (ctx_spec.get("spec") or {}).get("repair_loop", {}).get("verdict") == "accepted"

        sec_res = await _call_mcp_json(
            session,
            "spechatch_security",
            {"mode": "audit"},
        )
        assert "error" not in sec_res, f"dev-{dev.index} security audit failed: {sec_res}"

        ver_res = await _call_mcp_json(
            session,
            "spechatch_version",
            {"action": "show"},
        )
        assert "error" not in ver_res, f"dev-{dev.index} version show failed: {ver_res}"

        # Wave 5: Concurrent roadmap drift + strict scope + lint_tests verification (AC-10, AC-11)
        await barriers["wave5"].wait()
        git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        in_scope_file = dev.repo_dir / "src" / f"dev_{dev.index}" / "feature.py"
        in_scope_file.write_text(
            f"def dev_value() -> int:\n    return {dev.index}\n\n"
            f"def dev_label() -> str:\n    return 'dev-{dev.index}'\n",
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "add", f"src/dev_{dev.index}/feature.py"],
            cwd=dev.repo_dir,
            env=git_env,
            check=True,
            capture_output=True,
        )
        verify_clean = await _call_mcp_json(
            session,
            "spechatch_verify",
            {"mode": "verify", "staged": True, "check_roadmap": True},
        )
        assert verify_clean.get("passed") is True, (
            f"dev-{dev.index} unexpected verify failure on in-scope staged file: {verify_clean}"
        )
        non_lesson_findings = [
            f for f in verify_clean.get("findings", []) if f.get("code") != "active_lesson_scope"
        ]
        assert non_lesson_findings == []

        drift_detected = False
        scope_creep_detected = False
        relaxed_unscoped_passed = False
        if dev.index == 1:
            # Mutate title on disk without syncing specs/ROADMAP.md -> must flag roadmap_drift
            drifted_md = spec_md.read_text(encoding="utf-8").replace(
                f"Concurrent Feature By Dev {dev.index}",
                f"Concurrent Feature By Dev {dev.index} (Drifted)",
            )
            spec_md.write_text(drifted_md, encoding="utf-8")
            verify_drifted = await _call_mcp_json(
                session,
                "spechatch_verify",
                {"mode": "verify", "staged": True, "check_roadmap": True},
            )
            assert verify_drifted.get("passed") is False, (
                f"Expected roadmap_drift finding, got: {verify_drifted}"
            )
            finding_codes = [f.get("code") for f in verify_drifted.get("findings", [])]
            assert "roadmap_drift" in finding_codes, f"Missing roadmap_drift in {verify_drifted}"
            drift_detected = True

            # Re-sync roadmap locally & remotely -> drift must clear cleanly
            resync_res = await _call_mcp_json(
                session,
                "spechatch_roadmap_sync",
                {"remote": True},
            )
            assert "error" not in resync_res, f"dev-1 re-sync failed: {resync_res}"
            verify_recovered = await _call_mcp_json(
                session,
                "spechatch_verify",
                {"mode": "verify", "staged": True, "check_roadmap": True},
            )
            assert verify_recovered.get("passed") is True, (
                f"dev-1 drift failed to clear after re-sync: {verify_recovered}"
            )

        if dev.index == 2:
            # Stage an out-of-scope file -> strict_scope + live_spec_drift must fail with spec_scope_creep
            rogue_file = dev.repo_dir / "src" / "unscoped" / "rogue.py"
            rogue_file.parent.mkdir(parents=True, exist_ok=True)
            rogue_file.write_text("ROGUE = True\n", encoding="utf-8")
            subprocess.run(
                ["git", "add", "src/unscoped/rogue.py"],
                cwd=dev.repo_dir,
                env=git_env,
                check=True,
                capture_output=True,
            )
            verify_creep = await _call_mcp_json(
                session,
                "spechatch_verify",
                {"mode": "verify", "staged": True, "check_roadmap": True},
            )
            assert verify_creep.get("passed") is False, (
                f"Expected spec_scope_creep failure, got: {verify_creep}"
            )
            creep_codes = [f.get("code") for f in verify_creep.get("findings", [])]
            assert "spec_scope_creep" in creep_codes, f"Missing spec_scope_creep in {verify_creep}"
            scope_creep_detected = True

            # Unstage & delete out-of-scope file -> verify must pass cleanly again
            subprocess.run(
                ["git", "reset", "HEAD", "src/unscoped/rogue.py"],
                cwd=dev.repo_dir,
                env=git_env,
                check=True,
                capture_output=True,
            )
            rogue_file.unlink()
            verify_clean_again = await _call_mcp_json(
                session,
                "spechatch_verify",
                {"mode": "verify", "staged": True, "check_roadmap": True},
            )
            assert verify_clean_again.get("passed") is True, (
                f"dev-2 failed to recover after unstaging rogue file: {verify_clean_again}"
            )

        if dev.index == 4:
            # Verify flags OFF (live_spec_drift=False, strict_scope=False, lint_tests=False):
            # staging an out-of-scope file alongside a vacuous test must still pass cleanly.
            relaxed_file = dev.repo_dir / "src" / "unscoped" / "relaxed.py"
            relaxed_file.parent.mkdir(parents=True, exist_ok=True)
            relaxed_file.write_text("RELAXED = True\n", encoding="utf-8")
            subprocess.run(
                ["git", "add", "src/unscoped/relaxed.py"],
                cwd=dev.repo_dir,
                env=git_env,
                check=True,
                capture_output=True,
            )
            verify_relaxed = await _call_mcp_json(
                session,
                "spechatch_verify",
                {"mode": "verify", "staged": True, "check_roadmap": True},
            )
            assert verify_relaxed.get("passed") is True, (
                f"dev-4 (verify flags OFF) should pass on out-of-scope file, got: {verify_relaxed}"
            )
            relaxed_unscoped_passed = True

        return {
            "dev": dev.username,
            "spec_id": spec_id,
            "claim_res": claim_res,
            "test_res": test_res,
            "drift_detected": drift_detected,
            "scope_creep_detected": scope_creep_detected,
            "relaxed_unscoped_passed": relaxed_unscoped_passed,
        }


@pytest.mark.parametrize("backend", ["sqlite", "postgres", "mysql", "mariadb"])
def test_five_concurrent_developers_mcp_and_live_board(
    backend: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-1..AC-6: 5 concurrent MCP devs + 6th Live Board SSE viewer against live Incubator."""
    db_url = _resolve_backend_db_url(backend, tmp_path)
    run_id = uuid.uuid4().hex[:8]
    project_slug = f"sim-{backend}-{run_id}"
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"

    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "SimAdminPass123!")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", ADMIN_KEY)
    get_settings.cache_clear()
    clear_engine_cache()

    server = _build_incubator_server(host="127.0.0.1", port=port)
    server.config.log_level = "warning"
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    sse_ready = threading.Event()
    stop_polling = threading.Event()
    watcher_result = BoardWatcherResult()
    sse_thread: threading.Thread | None = None

    try:
        _wait_for_health(base_url)
        admin_hdr = {"Authorization": f"Bearer {ADMIN_KEY}"}

        # Provision project
        st, body = _http_json(
            base_url,
            "POST",
            "/api/spechatch/v1/projects",
            headers=admin_hdr,
            payload={"slug": project_slug, "name": f"Sim {backend} {run_id}"},
        )
        assert st == 201, f"Project creation failed: {st} {body}"

        # Provision 5 distinct developer users + personal API keys + isolated Git repos (AC-1)
        empty_env = tmp_path / "empty.env"
        isolated_home = tmp_path / "isolated_home"
        isolated_home.mkdir()
        devs: list[DevAccount] = []
        for idx in range(1, NUM_DEVS + 1):
            uname = f"dev-{idx}-{run_id}"
            st, u_body = _http_json(
                base_url,
                "POST",
                "/api/spechatch/v1/users",
                headers=admin_hdr,
                payload={
                    "username": uname,
                    "password": f"DevPass{idx}123!",
                    "full_name": f"Developer {idx}",
                    "role": "member",
                    "actor_type": "human",
                },
            )
            assert st == 201 and isinstance(u_body, dict), f"User creation failed: {st} {u_body}"
            uid = u_body["id"]

            st, m_body = _http_json(
                base_url,
                "POST",
                f"/api/spechatch/v1/projects/{project_slug}/members",
                headers=admin_hdr,
                payload={"user_id": uid, "role": "developer"},
            )
            assert st == 201, f"Member add failed: {st} {m_body}"

            st, k_body = _http_json(
                base_url,
                "POST",
                f"/api/spechatch/v1/users/{uid}/api-keys",
                headers=admin_hdr,
                payload={"name": f"dev-{idx}-mcp", "actor_type": "human"},
            )
            assert st == 201 and isinstance(k_body, dict), f"API key failed: {st} {k_body}"

            repo_dir = tmp_path / f"dev-{idx}"
            _scaffold_dev_repo(
                repo_dir,
                project_slug=project_slug,
                dev_index=idx,
                empty_env=empty_env,
            )
            devs.append(
                DevAccount(
                    index=idx,
                    username=uname,
                    api_key=str(k_body["api_key"]),
                    repo_dir=repo_dir,
                )
            )

        # Provision 6th user: Board viewer with redeemed HttpOnly BoardSession cookie (AC-5)
        viewer_name = f"viewer-{run_id}"
        st, v_body = _http_json(
            base_url,
            "POST",
            "/api/spechatch/v1/users",
            headers=admin_hdr,
            payload={
                "username": viewer_name,
                "password": "ViewerPass123!",
                "full_name": "Board Viewer",
                "role": "member",
                "actor_type": "human",
            },
        )
        assert st == 201 and isinstance(v_body, dict)
        st, _ = _http_json(
            base_url,
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/members",
            headers=admin_hdr,
            payload={"user_id": v_body["id"], "role": "viewer"},
        )
        assert st == 201
        st, vk_body = _http_json(
            base_url,
            "POST",
            f"/api/spechatch/v1/users/{v_body['id']}/api-keys",
            headers=admin_hdr,
            payload={"name": "board-viewer-key", "actor_type": "human"},
        )
        assert st == 201 and isinstance(vk_body, dict)
        board_cookie = _redeem_board_cookie(base_url, project_slug, str(vk_body["api_key"]))

        # Seed shared Epic E-0001 and shared Spec 000001 (allocating ID 000001 via /ids so devs get 000002..000006)
        st, id_body = _http_json(
            base_url,
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/ids",
            headers={**admin_hdr, "Idempotency-Key": f"seed-shared-{run_id}"},
            payload={"counter_name": "global", "prefix": "", "start": 1, "pad": 6, "step": 1},
        )
        assert st == 201 and isinstance(id_body, dict)
        shared_spec_id = str(id_body["id"])
        shared_epic_id = "E-0001"

        st, _ = _http_json(
            base_url,
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/roadmap/bulk",
            headers=admin_hdr,
            payload={
                "specs": [
                    {
                        "spec_id": shared_epic_id,
                        "kind": "epic",
                        "title": "Concurrent Simulation Epic",
                        "status": "in_progress",
                    },
                    {
                        "spec_id": shared_spec_id,
                        "kind": "spec",
                        "title": "Shared Contested Spec",
                        "status": "approved",
                        "epic_id": shared_epic_id,
                        "estimate": 5,
                    },
                ]
            },
        )
        assert st == 200

        # Start 6th concurrent client: Live Board SSE stream + periodic `/board/data` poller
        sse_thread = threading.Thread(
            target=_run_board_sse_watcher,
            kwargs={
                "host": "127.0.0.1",
                "port": port,
                "project_slug": project_slug,
                "cookie_header": board_cookie,
                "ready_event": sse_ready,
                "stop_polling": stop_polling,
                "result": watcher_result,
            },
            daemon=True,
        )
        sse_thread.start()
        assert sse_ready.wait(timeout=10.0), "Board SSE watcher failed to connect"
        assert watcher_result.sse_status == 200

        # Launch all 5 developers concurrently across synchronized barriers (AC-2, AC-3, AC-4)
        async def _run_all_devs() -> list[dict[str, Any]]:
            barriers = {
                "wave1": asyncio.Barrier(NUM_DEVS),
                "wave2": asyncio.Barrier(NUM_DEVS),
                "wave3": asyncio.Barrier(NUM_DEVS),
                "wave4": asyncio.Barrier(NUM_DEVS),
                "wave5": asyncio.Barrier(NUM_DEVS),
            }
            return list(
                await asyncio.gather(
                    *(
                        _simulate_developer(
                            dev=dev,
                            project_slug=project_slug,
                            base_url=base_url,
                            isolated_home=isolated_home,
                            shared_spec_id=shared_spec_id,
                            shared_epic_id=shared_epic_id,
                            barriers=barriers,
                        )
                        for dev in devs
                    )
                )
            )

        dev_results = asyncio.run(_run_all_devs())

        # AC-2: Strictly 5 unique, monotonic spec IDs allocated (000002..000006)
        allocated_ids = [r["spec_id"] for r in dev_results]
        assert len(set(allocated_ids)) == NUM_DEVS, f"Duplicate spec IDs: {allocated_ids}"
        assert sorted(allocated_ids) == [f"{n:06d}" for n in range(2, 2 + NUM_DEVS)]

        # AC-4: Soft-lease race -> exactly 1 winner, 4 deterministic conflicts (no 5xx)
        claim_winners = [r for r in dev_results if "error" not in r["claim_res"]]
        claim_losers = [r for r in dev_results if "error" in r["claim_res"]]
        assert len(claim_winners) == 1, f"Expected exactly 1 lease winner, got: {dev_results}"
        assert len(claim_losers) == NUM_DEVS - 1
        for loser in claim_losers:
            err_msg = str(loser["claim_res"]["error"]).lower()
            assert (
                "409" in err_msg
                or "conflict" in err_msg
                or "leased" in err_msg
                or "claim" in err_msg
            )

        # AC-3 & AC-5: Final Live Spec Board snapshot matches all 5 specs, health, and active lease
        stop_polling.set()
        st, board_data = _http_json(
            base_url,
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/board/data",
            headers={"Cookie": board_cookie},
        )
        assert st == 200 and isinstance(board_data, dict)
        nodes_by_id = {row["id"]: row for row in board_data["nodes"]}
        for sid in allocated_ids:
            assert sid in nodes_by_id, f"Spec {sid} missing from Live Board snapshot"
            assert nodes_by_id[sid]["status"] == "in_progress"
            assert nodes_by_id[sid]["health"] == "healthy"

        assert shared_spec_id in nodes_by_id
        assert nodes_by_id[shared_spec_id].get("estimate") == 5
        assert nodes_by_id[shared_epic_id].get("epic_points_total") == 5
        assert nodes_by_id[shared_spec_id].get("lease") is not None
        assert nodes_by_id[shared_spec_id]["lease"]["claimed_by"] == claim_winners[0]["dev"]
        assert board_data["summary"]["total"] == NUM_DEVS + 2
        assert board_data["summary"]["active_leases"] == 1
        assert board_data["summary"]["regressed"] == 0

        # 000134 (AC-4): All 5 unique dev lessons + contested LL-0099 visible on Live Board with 0 duplicates
        board_lessons = board_data.get("lessons", [])
        board_lesson_ids = [item["id"] for item in board_lessons]
        assert len(board_lesson_ids) == len(set(board_lesson_ids)), (
            f"Duplicate lesson IDs on Live Board: {board_lesson_ids}"
        )
        expected_lesson_ids = {f"LL-{i:04d}" for i in range(1, NUM_DEVS + 1)} | {"LL-0099"}
        assert expected_lesson_ids.issubset(set(board_lesson_ids)), (
            f"Missing lessons on Live Board: expected {expected_lesson_ids}, got {board_lesson_ids}"
        )

        # AC-10 & AC-11: Drift (dev-1), strict scope creep (dev-2, flags ON), and relaxed pass (dev-4, flags OFF)
        assert sum(1 for r in dev_results if r["drift_detected"]) == 1
        assert sum(1 for r in dev_results if r["scope_creep_detected"]) == 1
        assert sum(1 for r in dev_results if r["relaxed_unscoped_passed"]) == 1
        st, roadmap_rows = _http_json(
            base_url,
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/roadmap",
            headers=admin_hdr,
        )
        assert st == 200 and isinstance(roadmap_rows, list)
        rm_by_id = {row["spec_id"]: row for row in roadmap_rows}
        assert len(rm_by_id) == NUM_DEVS + 2
        assert rm_by_id[shared_spec_id].get("estimate") == 5
        for sid in allocated_ids:
            assert rm_by_id[sid]["status"] == "in_progress"
            assert rm_by_id[sid]["health"] == "healthy"
            assert rm_by_id[sid]["content_hash"]

        # AC-5 & 000135: SSE stream received live events (including spec.needs_revalidation) without errors
        assert watcher_result.errors == [], f"Board watcher errors: {watcher_result.errors}"
        assert len(watcher_result.sse_events) >= NUM_DEVS, (
            f"Expected >= {NUM_DEVS} live SSE events, got {watcher_result.sse_events}"
        )
        assert "spec.needs_revalidation" in watcher_result.sse_events, (
            f"Expected spec.needs_revalidation SSE event, got {watcher_result.sse_events}"
        )
        assert watcher_result.mid_burst_snapshots >= 1

        # 000139 (AC-4 / DEC-0001): Concurrent bulk POST /tests/ingest batches SSE events
        # without overflowing the 50-event replay buffer or corrupting committed spec health.
        from concurrent.futures import ThreadPoolExecutor

        def _bulk_regress(dev_item: DevAccount) -> tuple[int, object]:
            return _http_json(
                base_url,
                "POST",
                f"/api/spechatch/v1/projects/{project_slug}/tests/ingest",
                headers={"Authorization": f"Bearer {dev_item.api_key}"},
                payload={
                    "commit_sha": f"bulkreg-{dev_item.index}",
                    "branch": f"feature/dev-{dev_item.index}",
                    "results": [
                        {
                            "spec_id": sid,
                            "executed_count": 2,
                            "failed_count": 1,
                            "failed_tests": [f"tests/test_dev_{dev_item.index}.py::test_bulk"],
                        }
                        for sid in allocated_ids
                    ],
                },
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            bulk_reg_results = list(pool.map(_bulk_regress, devs[:2]))
        for status_code, body in bulk_reg_results:
            assert status_code == 200, f"Concurrent bulk regress failed: {status_code} {body}"
            assert isinstance(body, dict) and body.get("specs_updated") == NUM_DEVS

        # Recover all 5 specs in one bulk ingest -> 1 batched spec.recovered SSE event
        rec_st, rec_body = _http_json(
            base_url,
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/tests/ingest",
            headers={"Authorization": f"Bearer {devs[0].api_key}"},
            payload={
                "commit_sha": "bulkrec-0",
                "branch": "develop",
                "results": [
                    {
                        "spec_id": sid,
                        "executed_count": 2,
                        "failed_count": 0,
                        "failed_tests": [],
                    }
                    for sid in allocated_ids
                ],
            },
        )
        assert rec_st == 200 and isinstance(rec_body, dict)
        assert rec_body.get("specs_updated") == NUM_DEVS

        recent_events = get_event_bus().recent(project_slug, limit=50)
        batched_reg = [
            ev
            for ev in recent_events
            if ev.event == "spec.regressed" and ev.data.get("batched") is True
        ]
        batched_rec = [
            ev
            for ev in recent_events
            if ev.event == "spec.recovered" and ev.data.get("batched") is True
        ]
        assert len(batched_reg) == 2, f"Expected 2 batched spec.regressed events, got {batched_reg}"
        assert len(batched_rec) == 1, f"Expected 1 batched spec.recovered event, got {batched_rec}"
        assert set(batched_rec[0].data.get("spec_ids", [])) == set(allocated_ids)

        st_after, board_after = _http_json(
            base_url,
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/board/data",
            headers={"Cookie": board_cookie},
        )
        assert st_after == 200 and isinstance(board_after, dict)
        assert board_after["summary"]["regressed"] == 0

        # 000142 (AC-5 / DEC-0001): Concurrent multi-developer active test run spinners
        # do not clobber each other across overlapping start -> board/data -> finish calls.
        def _start_dev_run(dev_item: DevAccount) -> tuple[int, object]:
            return _http_json(
                base_url,
                "POST",
                f"/api/spechatch/v1/projects/{project_slug}/tests/start",
                headers={"Authorization": f"Bearer {dev_item.api_key}"},
                payload={
                    "run_id": f"sim_run_{dev_item.index}",
                    "runner": "pytest",
                    "branch": f"feature/dev-{dev_item.index}",
                    "mode": "standard",
                },
            )

        with ThreadPoolExecutor(max_workers=3) as pool:
            start_results = list(pool.map(_start_dev_run, devs[:3]))
        for st_s, body_s in start_results:
            assert st_s == 200 and isinstance(body_s, dict)

        st_mid, board_mid = _http_json(
            base_url,
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/board/data",
            headers={"Cookie": board_cookie},
        )
        assert st_mid == 200 and isinstance(board_mid, dict)
        active_actors = {r["actor"] for r in board_mid.get("active_test_runs", [])}
        assert active_actors == {d.username for d in devs[:3]}

        # Finishing dev-0's run leaves dev-1 and dev-2 active
        f0_st, f0_body = _http_json(
            base_url,
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/tests/finish",
            headers={"Authorization": f"Bearer {devs[0].api_key}"},
            payload={"run_id": f"sim_run_{devs[0].index}"},
        )
        assert f0_st == 200 and isinstance(f0_body, dict)
        assert f0_body.get("cleared_run_ids") == [f"sim_run_{devs[0].index}"]

        st_rem, board_rem = _http_json(
            base_url,
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/board/data",
            headers={"Cookie": board_cookie},
        )
        assert st_rem == 200 and isinstance(board_rem, dict)
        assert {r["actor"] for r in board_rem.get("active_test_runs", [])} == {
            d.username for d in devs[1:3]
        }

        # Clean up remaining simulated runs
        for d_rem in devs[1:3]:
            fin_st, _ = _http_json(
                base_url,
                "POST",
                f"/api/spechatch/v1/projects/{project_slug}/tests/finish",
                headers={"Authorization": f"Bearer {d_rem.api_key}"},
                payload={"run_id": f"sim_run_{d_rem.index}"},
            )
            assert fin_st == 200

        st_done, board_done = _http_json(
            base_url,
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/board/data",
            headers={"Cookie": board_cookie},
        )
        assert st_done == 200 and isinstance(board_done, dict)
        assert board_done.get("active_test_runs") == []

        # 000157 (AC-5 / DEC-0001): Concurrent sliding-window session renewals across 5 readers
        from datetime import UTC, datetime, timedelta

        from sqlmodel import Session as _SimSession
        from sqlmodel import select as _sim_select

        from spechatch.incubator.database import get_db_engine as _sim_get_engine
        from spechatch.incubator.models import BoardSession as _SimBoardSession

        with _SimSession(_sim_get_engine()) as _db:
            _sess_rows = list(_db.exec(_sim_select(_SimBoardSession)).all())
            for _sr in _sess_rows:
                if _sr.session_expires_at is not None and _sr.revoked_at is None:
                    _sr.session_expires_at = datetime.now(UTC) + timedelta(seconds=600)
                    _db.add(_sr)
            _db.commit()

        def _concurrent_board_slide(_idx: int) -> int:
            st_s, _ = _http_json(
                base_url,
                "GET",
                f"/api/spechatch/v1/projects/{project_slug}/board/data",
                headers={"Cookie": board_cookie},
            )
            return st_s

        with ThreadPoolExecutor(max_workers=5) as _slide_pool:
            slide_statuses = list(_slide_pool.map(_concurrent_board_slide, range(5)))
        assert slide_statuses == [200, 200, 200, 200, 200]

        # 000159 (AC-5 / DEC-0001): Concurrent MCP spechatch_verify(coverage=True) calls stay clean
        from spechatch.mcp_server import SpechatchMCPToolset as _SimMCPToolset

        def _concurrent_mcp_verify_cov(dev: DevAccount) -> bool:
            res = _SimMCPToolset(dev.repo_dir).verify(coverage=True)
            return bool(res.get("passed"))

        with ThreadPoolExecutor(max_workers=3) as _cov_pool:
            cov_results = list(_cov_pool.map(_concurrent_mcp_verify_cov, devs[:3]))
        assert all(cov_results)

    finally:
        stop_polling.set()
        # AC-5: Verify Incubator shuts down cleanly even with an active Board SSE client attached
        get_event_bus().close_all()
        server.should_exit = True
        server_thread.join(timeout=10.0)
        assert not server_thread.is_alive(), (
            "Incubator server hung during shutdown with active SSE client"
        )
        if sse_thread is not None:
            sse_thread.join(timeout=5.0)
        clear_engine_cache()
        get_settings.cache_clear()
        get_event_bus().clear()
