"""Tests for chained multi-spec IDs on step, clarify, inspect, claim, and approve (Spec 000067)."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
from spechatch.settings import get_settings


def _bridge_urlopen(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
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
        resp = client.request(
            req.get_method(),
            path,
            headers=dict(req.header_items()),
            content=req.data,
        )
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


def test_step_multi_spec_space_comma_and_partial_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-1: step accepts space- and comma-separated spec IDs, deduplicates, and reports all."""
    assert run_cli(["init", "--project", "multistep"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Alpha Feature"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Beta Feature"], cwd=tmp_path) == 0
    capsys.readouterr()

    # Space-separated
    assert run_cli(["step", "000001", "000002"], cwd=tmp_path) == 0
    out = capsys.readouterr().out
    assert "000001 (spec, status=draft)" in out
    assert "000002 (spec, status=draft)" in out

    # Comma-separated with duplicate deduplicated
    assert run_cli(["step", "000001,000002", "000001"], cwd=tmp_path) == 0
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    assert len(lines) == 2

    # Partial error: reports valid spec AND flags missing spec with exit code 1
    assert run_cli(["step", "000001", "999999"], cwd=tmp_path) == 1
    captured = capsys.readouterr()
    assert "000001 (spec, status=draft)" in captured.out
    assert "Spec '999999' not found" in captured.err


def test_clarify_multi_spec_json_mark_clarified_and_interactive_guard(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-2: clarify handles multiple specs, preserves single-spec JSON, and guards interactive/answer."""
    assert run_cli(["init", "--project", "multiclarify"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "First Spec"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Second Spec"], cwd=tmp_path) == 0
    capsys.readouterr()

    # Single-spec JSON stays identical (object with spec_id)
    assert run_cli(["clarify", "000001", "--json"], cwd=tmp_path) == 0
    single = json.loads(capsys.readouterr().out)
    assert single["spec_id"] == "000001"
    assert "specs" not in single

    # Multi-spec --mark-clarified --json returns aggregate envelope
    assert run_cli(["clarify", "000001", "000002", "--mark-clarified", "--json"], cwd=tmp_path) == 0
    agg = json.loads(capsys.readouterr().out)
    assert agg["count"] == 2
    assert agg["passed"] is True
    assert [s["spec_id"] for s in agg["specs"]] == ["000001", "000002"]
    assert all(s["transitioned_to_clarified"] is True for s in agg["specs"])

    # Guard: --interactive or --answer with > 1 spec fails cleanly
    assert run_cli(["clarify", "000001", "000002", "--interactive"], cwd=tmp_path) == 1
    assert "single spec ID" in capsys.readouterr().err

    assert run_cli(["clarify", "000001,000002", "--answer", "1=foo"], cwd=tmp_path) == 1
    assert "single spec ID" in capsys.readouterr().err


def test_inspect_multi_spec_and_missing_id(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-3: inspect accepts multiple spec IDs and errors on missing IDs."""
    assert run_cli(["init", "--project", "multiinspect"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Spec One"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Spec Two"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Spec Three"], cwd=tmp_path) == 0
    capsys.readouterr()

    assert run_cli(["inspect", "000001", "000003", "--json"], cwd=tmp_path) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["specs_inspected"] == 2
    assert [r["spec_id"] for r in rep["results"]] == ["000001", "000003"]

    # Comma-separated
    assert run_cli(["inspect", "000002,000003", "--json"], cwd=tmp_path) == 0
    rep2 = json.loads(capsys.readouterr().out)
    assert [r["spec_id"] for r in rep2["results"]] == ["000002", "000003"]

    # Unknown ID fails cleanly
    assert run_cli(["inspect", "000001", "999999"], cwd=tmp_path) == 1
    assert "999999" in capsys.readouterr().err


def test_claim_release_and_approve_multi_spec_remote(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-4: claim, claim --release, and approve support chained spec IDs against the Incubator."""
    db_file = tmp_path / "multi_inc.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:8787")
    clear_engine_cache()
    get_settings.cache_clear()

    repo = tmp_path / "repo"
    repo.mkdir()
    assert run_cli(["init", "--project", "multiremote"], cwd=repo) == 0
    assert run_cli(["constitute"], cwd=repo) == 0

    app = create_app()
    with TestClient(app) as client:
        _bridge_urlopen(monkeypatch, client)
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "multiremote", "name": "Multi Remote"},
            ).status_code
            == 201
        )
        assert run_cli(["new", "spec", "Remote One", "--remote"], cwd=repo) == 0
        assert run_cli(["new", "spec", "Remote Two", "--remote"], cwd=repo) == 0
        capsys.readouterr()

        # Claim both
        assert run_cli(["claim", "000001", "000002"], cwd=repo) == 0
        claim_out = capsys.readouterr().out
        assert "Claimed 000001" in claim_out
        assert "Claimed 000002" in claim_out

        # Release both (comma-separated)
        assert run_cli(["claim", "000001,000002", "--release"], cwd=repo) == 0
        rel_out = capsys.readouterr().out
        assert "Released lease on 000001" in rel_out
        assert "Released lease on 000002" in rel_out

        # Approve both
        assert run_cli(["approve", "000001", "000002", "--phase", "clarify"], cwd=repo) == 0
        app_out = capsys.readouterr().out
        assert "Approved 000001 phase 'clarify'" in app_out
        assert "Approved 000002 phase 'clarify'" in app_out

    clear_engine_cache()
    get_settings.cache_clear()
