from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.board_local import (
    LOCAL_BOARD_CSP,
    build_local_board_data,
    compute_local_board_fingerprint,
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
        "REFRESH_DEBOUNCE_MS",
        "scheduleBoardRefresh",
        "refreshInFlight",
        "refreshQueued",
        "pendingPulseIds",
        "spec_ids",
        "active_test_runs",
        "tests.started",
        "tests.finished",
        "sh-run-strip",
        "sh-run-pill--regression",
        "sh-card-testing",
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
        "@keyframes sh-spin",
        ".sh-run-pill--standard",
        ".sh-run-pill--regression",
        ".sh-card-testing",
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


def test_board_done_column_spec_id_sort_assets_and_comparator(tmp_path: Path) -> None:
    """000123 (AC-1..AC-5): Done column ASC/DESC Spec ID sort assets, CSS, and natural ordering."""
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    css_text = (STATIC_DIR / "board.css").read_text(encoding="utf-8")

    # AC-1, AC-2, AC-3, AC-4: State, non-mutating natural comparator, and header sort controls
    for token in (
        'doneSort: "desc"',
        "function compareSpecIds(a, b, direction)",
        'localeCompare(idB, undefined, { numeric: true, sensitivity: "base" })',
        "sh-col-actions",
        "sh-col-sort-btn",
        'sortBtn.setAttribute("data-sort-dir", state.doneSort)',
        "Sort Done column by Spec ID ascending",
        "Sort Done column by Spec ID descending",
        "items.slice().sort((a, b) => compareSpecIds(a, b, state.doneSort))",
    ):
        assert token in js_text, f"Missing expected Done-sort token '{token}' in board.js"

    for css_token in (
        ".sh-col-actions",
        ".sh-col.collapsed .sh-col-actions",
        ".sh-col-sort-btn",
    ):
        assert css_token in css_text, f"Missing expected Done-sort CSS token '{css_token}'"

    # AC-5: Served cleanly by local loopback board server with strict CSP
    cfg = default_project_config("sort-demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    server = create_local_board_server(cfg, tmp_path, port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/ui/projects/sort-demo/board", timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Security-Policy"] == LOCAL_BOARD_CSP
        with urllib.request.urlopen(f"{base}/ui/static/board.js", timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["X-Content-Type-Options"] == "nosniff"
            served_js = resp.read().decode("utf-8")
            assert "compareSpecIds" in served_js
            assert "sh-col-sort-btn" in served_js
        with urllib.request.urlopen(f"{base}/ui/static/board.css", timeout=5) as resp:
            assert resp.status == 200
            assert ".sh-col-sort-btn" in resp.read().decode("utf-8")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)

    # AC-1, AC-2, AC-4: Execute compareSpecIds directly in Node.js when available
    node_bin = shutil.which("node")
    if node_bin:
        match = re.search(
            r"function compareSpecIds\(a, b, direction\)\s*\{.*?\n  \}",
            js_text,
            re.DOTALL,
        )
        assert match is not None, "Could not extract compareSpecIds from board.js"
        script = (
            match.group(0)
            + "\n"
            + """
const items = [
  { id: "000001" },
  { id: "BUG-0010" },
  { id: "000122" },
  { id: "BUG-0002" },
  { id: "HF-0022" },
  { id: "E-0001" },
  { id: "" },
];
const asc = items.slice().sort((a, b) => compareSpecIds(a, b, "asc")).map((x) => x.id);
const desc = items.slice().sort((a, b) => compareSpecIds(a, b, "desc")).map((x) => x.id);
console.log(JSON.stringify({ asc, desc }));
"""
        )
        proc = subprocess.run(
            [node_bin, "-e", script],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        result = json.loads(proc.stdout)
        asc = result["asc"]
        desc = result["desc"]
        assert asc.index("000001") < asc.index("000122")
        assert asc.index("BUG-0002") < asc.index("BUG-0010")
        assert desc.index("000122") < desc.index("000001")
        assert desc.index("BUG-0010") < desc.index("BUG-0002")
        assert desc == list(reversed(asc))


def test_local_board_fingerprint_endpoint_and_live_poll_assets(tmp_path: Path) -> None:
    """000124 (AC-5): Local board serves stat-only fingerprint endpoint and board.js polls it."""
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    for token in (
        "localFingerprint: null",
        "function startLocalPoll()",
        "/board/fingerprint",
        "document.hidden",
        "startLocalPoll();",
    ):
        assert token in js_text, f"Missing expected local live-refresh token '{token}' in board.js"

    cfg = default_project_config("poll-demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )

    # Empty specs/ dir returns deterministic hex fingerprint without raising
    empty_fp = compute_local_board_fingerprint(cfg, tmp_path)
    assert len(empty_fp) == 64

    spec_dir = tmp_path / "specs" / "000001-live"
    spec_dir.mkdir(parents=True)
    spec_file = spec_dir / "specification.md"
    spec_file.write_text(
        "---\nid: '000001'\nkind: spec\ntitle: Live Local Spec\nstatus: clarified\n"
        "created: 2026-12-22 14:00\nupdated: 2026-12-22 14:00\n---\n# 000001\n",
        encoding="utf-8",
    )

    server = create_local_board_server(cfg, tmp_path, port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(
            f"{base}/api/spechatch/v1/projects/poll-demo/board/data", timeout=5
        ) as resp:
            assert resp.status == 200
            data_body = json.loads(resp.read().decode("utf-8"))
            fp_initial = data_body["fingerprint"]
            assert fp_initial != empty_fp

        with urllib.request.urlopen(
            f"{base}/api/spechatch/v1/projects/poll-demo/board/fingerprint", timeout=5
        ) as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode("utf-8"))["fingerprint"] == fp_initial

        # Mutate spec status on disk -> fingerprint must change immediately
        spec_file.write_text(
            spec_file.read_text(encoding="utf-8").replace("clarified", "in_progress"),
            encoding="utf-8",
        )
        with urllib.request.urlopen(
            f"{base}/api/spechatch/v1/projects/poll-demo/board/fingerprint", timeout=5
        ) as resp:
            assert resp.status == 200
            fp_after = json.loads(resp.read().decode("utf-8"))["fingerprint"]
            assert fp_after != fp_initial
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_board_collapsible_wont_fix_and_deferred_columns(tmp_path: Path) -> None:
    """000125 (AC-1..AC-5): Collapsible done, deferred, and wont_fix columns & zero-XSS assets."""
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    css_text = (STATIC_DIR / "board.css").read_text(encoding="utf-8")

    for token in (
        "ALWAYS_EXPANDED_STATUSES = new Set([",
        "function isCollapsibleStatus(st)",
        "return !ALWAYS_EXPANDED_STATUSES.has(st);",
        "collapsedCols: {}",
        "function isColumnCollapsed(st, items)",
        "function setColumnCollapsed(st, collapsed)",
        "sh-col-collapse-btn",
        'toggleBtn.setAttribute("aria-expanded"',
        "if (isDone && !collapsed)",
    ):
        assert token in js_text, f"Missing expected collapsible-column token '{token}' in board.js"

    assert ".st-deferred" in css_text, "Missing .st-deferred style rule in board.css"

    # Verify local loopback board server serves updated board.js & board.css cleanly
    cfg = default_project_config("collapse-demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    server = create_local_board_server(cfg, tmp_path, port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/ui/projects/collapse-demo/board", timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Security-Policy"] == LOCAL_BOARD_CSP
        with urllib.request.urlopen(f"{base}/ui/static/board.js", timeout=5) as resp:
            assert resp.status == 200
            served_js = resp.read().decode("utf-8")
            assert "isCollapsibleStatus" in served_js
            assert "sh-col-collapse-btn" in served_js
        with urllib.request.urlopen(f"{base}/ui/static/board.css", timeout=5) as resp:
            assert resp.status == 200
            assert ".st-deferred" in resp.read().decode("utf-8")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_board_static_asset_handlers_use_constant_path_map() -> None:
    """HF-0023 (AC-1, AC-2): Static asset handlers never join user input into _STATIC_DIR / asset."""
    repo_root = Path(__file__).resolve().parents[1]
    for rel_path in ("src/spechatch/board_local.py", "src/spechatch/incubator/routes_board.py"):
        src = (repo_root / rel_path).read_text(encoding="utf-8")
        assert "_STATIC_ASSETS" in src, f"Expected _STATIC_ASSETS constant map in {rel_path}"
        assert "_STATIC_DIR / asset" not in src, (
            f"CodeQL path-injection taint pattern '_STATIC_DIR / asset' found in {rel_path}"
        )


def test_bug_0020_local_board_column_parity_and_collapsible_non_workflow_statuses(
    tmp_path: Path,
) -> None:
    """BUG-0020 (AC-1..AC-3): Local board hides empty secondary columns and board.js collapses all non-workflow columns."""
    cfg = default_project_config("parity-demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)

    # AC-1: Only deferred and wont_fix have specs; blocked and abandoned are empty
    for sid, status_val in (("000001", "draft"), ("000002", "deferred"), ("000003", "wont_fix")):
        spec_dir = specs_dir / f"{sid}-item"
        spec_dir.mkdir(parents=True, exist_ok=True)
        (spec_dir / "specification.md").write_text(
            f"---\nid: '{sid}'\nkind: spec\ntitle: Item {sid}\nstatus: {status_val}\n"
            "created: 2026-12-28 12:00\nupdated: 2026-12-28 12:00\n---\n\n# Spec\n",
            encoding="utf-8",
        )

    data = build_local_board_data(cfg, tmp_path)
    statuses = data["statuses"]
    for core in ("draft", "clarified", "approved", "in_progress", "in_review", "done"):
        assert core in statuses
    assert "deferred" in statuses
    assert "wont_fix" in statuses
    assert "blocked" not in statuses
    assert "abandoned" not in statuses

    # AC-3: Populated blocked/abandoned statuses ARE included
    for sid, status_val in (("000004", "blocked"), ("000005", "abandoned")):
        spec_dir = specs_dir / f"{sid}-item"
        spec_dir.mkdir(parents=True, exist_ok=True)
        (spec_dir / "specification.md").write_text(
            f"---\nid: '{sid}'\nkind: spec\ntitle: Item {sid}\nstatus: {status_val}\n"
            "created: 2026-12-28 12:00\nupdated: 2026-12-28 12:00\n---\n\n# Spec\n",
            encoding="utf-8",
        )

    data_populated = build_local_board_data(cfg, tmp_path)
    assert "blocked" in data_populated["statuses"]
    assert "abandoned" in data_populated["statuses"]

    # AC-2: Every status outside the 5 active workflow columns is collapsible in board.js
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    assert "ALWAYS_EXPANDED_STATUSES = new Set([" in js_text
    for active in ('"draft"', '"clarified"', '"approved"', '"in_progress"', '"in_review"'):
        assert active in js_text
    assert "return !ALWAYS_EXPANDED_STATUSES.has(st);" in js_text


def test_board_decision_and_lesson_card_wrapping_and_casing() -> None:
    """HF-0028 (AC-1, AC-2): Decision rationale uses .sh-dec-reason (normal case) and wraps long paths."""
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    css_text = (STATIC_DIR / "board.css").read_text(encoding="utf-8")

    # AC-1: renderDecisionsView uses .sh-dec-reason instead of uppercase .sh-kpi-lbl
    assert 'el("div", "sh-dec-reason", d.reason)' in js_text
    assert 'el("div", "sh-kpi-lbl", d.reason)' not in js_text

    # AC-2: .sh-dec-card, .sh-dec-reason, and .sh-dec-card .sh-chip prevent overflow on long tokens
    dec_reason_match = re.search(r"\.sh-dec-reason\s*\{([^}]+)\}", css_text)
    assert dec_reason_match is not None, "Missing .sh-dec-reason CSS rule"
    dec_reason_body = dec_reason_match.group(1)
    assert "text-transform" not in dec_reason_body
    assert "overflow-wrap: anywhere" in dec_reason_body
    assert "word-break: break-word" in dec_reason_body

    dec_card_match = re.search(r"\.sh-dec-card\s*\{([^}]+)\}", css_text)
    assert dec_card_match is not None, "Missing .sh-dec-card CSS rule"
    dec_card_body = dec_card_match.group(1)
    assert "min-width: 0" in dec_card_body
    assert "overflow-wrap: anywhere" in dec_card_body

    dec_chip_match = re.search(r"\.sh-dec-card\s+\.sh-chip\s*\{([^}]+)\}", css_text)
    assert dec_chip_match is not None, "Missing .sh-dec-card .sh-chip CSS rule"
    assert "overflow-wrap: anywhere" in dec_chip_match.group(1)


def test_board_kind_filter_includes_all_spec_kinds_and_dynamic_kinds() -> None:
    """HF-0032 (AC-1, AC-2): Board kind filter dropdown includes code-review and dynamic node kinds."""
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")

    kinds_match = re.search(r"BOARD_FILTER_KINDS\s*=\s*\[([^\]]+)\]", js_text)
    assert kinds_match is not None, "Missing BOARD_FILTER_KINDS constant in board.js"
    kinds_body = kinds_match.group(1)
    for kd in (
        '"epic"',
        '"spec"',
        '"bugfix"',
        '"hotfix"',
        '"brainstorm"',
        '"nice-to-have"',
        '"code-review"',
    ):
        assert kd in kinds_body, f"Missing {kd} in BOARD_FILTER_KINDS"

    assert "[...BOARD_FILTER_KINDS, ...extraKinds]" in js_text


def test_board_empty_state_centered_across_grid_views() -> None:
    """HF-0033 (AC-1, AC-2): .sh-empty spans full grid width and centers in Decisions and Lessons."""
    css_text = (STATIC_DIR / "board.css").read_text(encoding="utf-8")

    empty_match = re.search(r"\.sh-empty\s*\{([^}]+)\}", css_text)
    assert empty_match is not None, "Missing .sh-empty CSS rule in board.css"
    empty_body = empty_match.group(1)
    assert "grid-column: 1 / -1" in empty_body
    assert "justify-self: center" in empty_body
    assert "text-align: center" in empty_body


def test_board_reports_tab_zero_xss_exports_and_print_css() -> None:
    """000153 (AC-1, AC-2, AC-3): Reports tab uses POST + CSRF, zero innerHTML, exports & @media print."""
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    css_text = (STATIC_DIR / "board.css").read_text(encoding="utf-8")

    # AC-1: Reports tab wired in switcher, POST /board/reports with CSRF header, all 4 report types
    assert '["reports", "Reports", ICONS.reports]' in js_text
    assert 'else if (state.view === "reports")' in js_text
    assert '"/board/reports"' in js_text
    assert '"X-SpecHatch-Board": "1"' in js_text
    for rtype in ("roadmap_summary", "retro", "changelog", "estimate_calibrate"):
        assert f'"{rtype}"' in js_text

    # AC-2: Strictly zero innerHTML anywhere in board.js + all 4 export actions
    assert "innerHTML" not in js_text
    assert "Copy Markdown" in js_text
    assert "Download .md" in js_text
    assert "Download .json" in js_text
    assert "Print / Save PDF" in js_text
    assert "window.print()" in js_text
    assert "compareSemverDesc" in js_text
    assert '["custom", "Window: Custom"]' in js_text
    assert '["understand", "Spec Brief (understand)"]' in js_text
    assert "function fetchDrawerBrief(specId, audience)" in js_text
    assert "sh-drawer-brief" in js_text
    assert "sh-drawer-brief" in css_text

    # AC-3: Clean @media print styling and scrollable report sections in board.css
    assert "@media print" in css_text
    assert ".sh-report-controls" in css_text
    assert ".sh-report-actions" in css_text
    assert "overflow: visible !important" in css_text
    table_wrap_match = re.search(r"\.sh-report-table-wrap\s*\{([^}]+)\}", css_text)
    assert table_wrap_match is not None
    assert "max-height:" in table_wrap_match.group(1)
    assert "overflow: auto" in table_wrap_match.group(1)


def test_board_ui_expired_session_banner_and_sse_shutdown() -> None:
    """000157 (AC-4): board.js closes EventSource on 401/logout and renders zero-XSS expired banner."""
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    css_text = (STATIC_DIR / "board.css").read_text(encoding="utf-8")

    assert "innerHTML" not in js_text
    assert "eventSource: null" in js_text
    assert "sessionExpired: false" in js_text
    assert "function closeSse()" in js_text
    assert "state.eventSource = es;" in js_text
    assert "function renderExpiredBanner()" in js_text
    assert '"Session expired"' in js_text
    assert '"Copy spechatch board"' in js_text
    assert '"Retry"' in js_text
    assert ".sh-live-dot.expired" in css_text
    assert ".sh-expired-banner" in css_text


def test_board_reports_pdf_print_pagination_and_nowrap_columns() -> None:
    """BUG-0023 (AC-1, AC-2, AC-3): Print CSS avoids blank pages, hides raw Markdown, and prevents metadata wrapping."""
    js_text = (STATIC_DIR / "board.js").read_text(encoding="utf-8")
    css_text = (STATIC_DIR / "board.css").read_text(encoding="utf-8")

    # AC-1: Extract @media print block and verify multi-page containers allow breaking
    print_idx = css_text.index("@media print")
    print_css = css_text[print_idx:]

    # Multi-page containers must break naturally (no break-inside: avoid)
    container_block = re.search(
        r"\.sh-report-section,\s*\.sh-report-table-wrap,\s*\.sh-report-list,\s*\.sh-report-md\s*\{([^}]+)\}",
        print_css,
    )
    assert container_block is not None, "Missing multi-page container print rule"
    assert "break-inside: auto" in container_block.group(1)
    assert "break-inside: avoid" not in container_block.group(1)

    # Compact atomic elements keep break-inside: avoid, headings keep break-after: avoid
    kpi_block = re.search(r"\.sh-report-kpi\s*\{([^}]+)\}", print_css)
    assert kpi_block is not None and "break-inside: avoid" in kpi_block.group(1)
    row_block = re.search(r"\.sh-report-table tr,\s*\.sh-report-list li\s*\{([^}]+)\}", print_css)
    assert row_block is not None and "break-inside: avoid" in row_block.group(1)
    h3_block = re.search(r"\.sh-report-section h3\s*\{([^}]+)\}", print_css)
    assert h3_block is not None and "break-after: avoid" in h3_block.group(1)
    assert "display: table-header-group" in print_css

    # AC-2: Raw Markdown Preview section is tagged and hidden in print
    assert "sh-report-section sh-report-md-section" in js_text
    assert ".sh-report-md-section" in print_css

    # AC-3: Compact metadata columns receive .sh-col-nowrap (white-space: nowrap)
    nowrap_rule = re.search(r"\.sh-col-nowrap\s*\{([^}]+)\}", css_text)
    assert nowrap_rule is not None and "white-space: nowrap" in nowrap_rule.group(1)
    assert "REPORT_NOWRAP_HEADERS" in js_text
    assert '"sh-col-nowrap"' in js_text
    assert "innerHTML" not in js_text
