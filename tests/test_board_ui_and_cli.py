from __future__ import annotations

import io
import json
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.board_local import (
    LOCAL_BOARD_CSP,
    build_local_board_data,
    create_local_board_server,
)
from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
from spechatch.settings import get_settings

STATIC_DIR = Path(__file__).resolve().parents[1] / "src/spechatch/incubator/static"


class _FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def _bridge_urlopen(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
        del timeout
        url = req.full_url
        path = "/" + url.split("://", 1)[1].split("/", 1)[1]
        method = req.get_method()
        headers = dict(req.header_items())
        content = req.data if isinstance(req.data, bytes) else None
        resp = client.request(method, path, headers=headers, content=content)
        if resp.status_code >= 400:
            raise urllib.error.HTTPError(
                url,
                resp.status_code,
                resp.reason_phrase,
                hdrs=None,  # type: ignore[arg-type]
                fp=io.BytesIO(resp.content),
            )
        return _FakeHTTPResponse(resp.content, status=resp.status_code)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)


def test_board_static_assets_zero_xss_and_enterprise_features() -> None:
    """000122 (AC-1, AC-2): Strict zero-XSS static scan & enterprise Board/Graph/SSE features."""
    html_text = (STATIC_DIR / "board.html").read_text(encoding="utf-8")
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    css_text = (STATIC_DIR / "board.css").read_text(encoding="utf-8")

    # Zero unsafe DOM/script sinks across HTML & JS
    forbidden_patterns = (
        r"\.innerHTML\b",
        r"\.outerHTML\b",
        r"\binsertAdjacentHTML\b",
        r"\bdocument\.write\b",
        r"\beval\s*\(",
        r"\bnew\s+Function\b",
        r"javascript:",
    )
    for pat in forbidden_patterns:
        assert not re.search(pat, html_text, re.IGNORECASE), (
            f"Forbidden XSS pattern '{pat}' found in board.html"
        )
        assert not re.search(pat, js_text, re.IGNORECASE), (
            f"Forbidden XSS pattern '{pat}' found in board.js"
        )

    # Zero inline <script> body, <style> block, or on*= event attributes in board.html
    assert not re.search(r"<style\b", html_text, re.IGNORECASE)
    assert not re.search(r"\son[a-z]+\s*=", html_text, re.IGNORECASE)
    assert re.search(r'<script\s+src="/ui/static/board\.js"', html_text)
    assert re.search(r'<link\s+rel="stylesheet"\s+href="/ui/static/board\.css"', html_text)
    assert re.search(
        r'<link\s+rel="icon"\s+type="image/svg\+xml"\s+href="/ui/static/spechatch-icon\.svg"',
        html_text,
    )
    assert "/ui/static/spechatch-icon.svg" in js_text

    # Enterprise features & security hygiene present in board.js / board.css
    for token in (
        "createElementNS",
        "EventSource",
        "roadmap.upserted",
        "spec.claimed",
        "spec.regressed",
        "version.bumped",
        "X-SpecHatch-Board",
        "noopener noreferrer",
        "renderBoardView",
        "renderGraphView",
        "renderDecisionsView",
        "renderDrawer",
        "doneCollapsed",
    ):
        assert token in js_text, f"Missing expected feature token '{token}' in board.js"

    for css_token in (
        '[data-theme="dark"]',
        '[data-theme="light"]',
        ".st-in_progress",
        ".st-done",
        ".kd-epic",
        ".kd-hotfix",
        ".sh-drawer",
    ):
        assert css_token in css_text, f"Missing expected style token '{css_token}' in board.css"


def test_cli_board_incubator_launch_no_open_and_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000122 (AC-3): `spechatch board --no-open --view graph --json` returns one-time launch URL."""
    db_url = f"sqlite:///{(tmp_path / 'cli_board.db').as_posix()}"
    api_key = "shk_cli_board_test_key_000122"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "root")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "RootPass123!")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", api_key)
    monkeypatch.setenv("SPECHATCH_URL", "http://testserver")
    monkeypatch.setenv("SPECHATCH_API_KEY", api_key)
    get_settings.cache_clear()
    clear_engine_cache()

    client = TestClient(create_app(run_startup=True))
    client.__enter__()
    assert (
        client.post(
            "/api/spechatch/v1/projects",
            json={"slug": "demo-board", "name": "Demo Board"},
            headers={"Authorization": f"Bearer {api_key}"},
        ).status_code
        == 201
    )
    _bridge_urlopen(client, monkeypatch)

    cfg = default_project_config("demo-board")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )

    code = run_cli(
        ["board", "--no-open", "--view", "graph", "--ttl", "3600", "--json"],
        cwd=tmp_path,
        global_env=tmp_path / "missing.env",
    )
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["project_slug"] == "demo-board"
    assert out["expires_in_seconds"] == 30
    assert out["session_ttl_seconds"] == 3600
    assert out["launch_url"].endswith("#view=graph")
    assert api_key not in out["launch_url"]


def test_local_board_data_and_loopback_server_security_headers(tmp_path: Path) -> None:
    """000122 (AC-4): Local board builder & 127.0.0.1 server serve data & strict CSP offline."""
    cfg = default_project_config("local-demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    spec_dir = tmp_path / "specs" / "000001-demo"
    spec_dir.mkdir(parents=True)
    (spec_dir / "specification.md").write_text(
        "---\nid: '000001'\nkind: spec\ntitle: Local Demo Spec\nstatus: in_progress\n"
        "created: 2026-12-22 10:00\nupdated: 2026-12-22 10:00\n---\n# 000001\n",
        encoding="utf-8",
    )
    (spec_dir / "tasks.md").write_text("- [x] T1\n- [ ] T2\n", encoding="utf-8")

    data = build_local_board_data(cfg, tmp_path)
    assert data["local_mode"] is True
    assert data["summary"]["total"] == 1
    assert data["summary"]["in_progress"] == 1
    assert data["nodes"][0]["tasks_done"] == 1
    assert data["nodes"][0]["tasks_total"] == 2

    server = create_local_board_server(cfg, tmp_path, port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/ui/projects/local-demo/board", timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Security-Policy"] == LOCAL_BOARD_CSP
            assert resp.headers["X-Frame-Options"] == "DENY"
            assert resp.headers["X-Content-Type-Options"] == "nosniff"
            assert b"/ui/static/board.js" in resp.read()

        with urllib.request.urlopen(
            f"{base}/api/spechatch/v1/projects/local-demo/board/data", timeout=5
        ) as resp:
            assert resp.status == 200
            body = json.loads(resp.read().decode("utf-8"))
            assert body["local_mode"] is True
            assert body["nodes"][0]["id"] == "000001"

        with urllib.request.urlopen(f"{base}/ui/static/board.js", timeout=5) as resp:
            assert resp.status == 200

        with urllib.request.urlopen(f"{base}/ui/static/spechatch-icon.svg", timeout=5) as resp:
            assert resp.status == 200
            assert "image/svg+xml" in resp.headers["Content-Type"]
            assert b"<svg" in resp.read()

        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base}/ui/static/board.html", timeout=5)
        assert exc_info.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
