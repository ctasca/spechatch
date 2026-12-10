"""Tests for Spec 000072 — Interactive CLI status cockpit, Kanban board, and dependency graph."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.status_view import (
    build_status_snapshot,
    render_status_board,
    render_status_cockpit,
    render_status_graph,
)


def _seed_workspace(tmp_path: Path) -> Path:
    assert run_cli(["init", "--project", "cockpit-demo"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "cockpit-demo"\nversion = "1.2.0"\n',
        encoding="utf-8",
    )

    assert run_cli(["new", "epic", "Auth Platform"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "JWT Core", "--epic", "E-0001"], cwd=tmp_path) == 0
    assert (
        run_cli(
            ["new", "spec", "OAuth Flow", "--epic", "E-0001", "--depends-on", "000001"],
            cwd=tmp_path,
        )
        == 0
    )
    assert (
        run_cli(
            ["new", "spec", "Session Revocation", "--epic", "E-0001", "--depends-on", "000002"],
            cwd=tmp_path,
        )
        == 0
    )

    # Mark 000001 done with an active and a superseded decision
    spec1 = tmp_path / "specs" / "000001-jwt-core" / "specification.md"
    spec1.write_text(
        """---
id: '000001'
kind: spec
title: JWT Core
status: done
epic_id: E-0001
version: 1.1.0
created: '2026-12-01 09:00'
updated: '2026-12-05 12:00'
decisions:
  - id: DEC-001
    status: active
    choice: Use HS256 for internal tokens
    rejected:
      - RS512
    reason: Low latency internal verification
    scope:
      - src/auth/**
  - id: DEC-002
    status: superseded
    choice: Cookie sessions
    reason: Replaced by stateless JWT
    superseded_by: DEC-001
---

# 000001 — JWT Core
""",
        encoding="utf-8",
    )

    # Mark 000002 in_progress with 1/2 tasks complete
    spec2 = tmp_path / "specs" / "000002-oauth-flow" / "specification.md"
    spec2.write_text(
        """---
id: '000002'
kind: spec
title: OAuth Flow
status: in_progress
epic_id: E-0001
depends_on:
  - '000001'
version: 1.2.0
created: '2026-12-06 09:00'
updated: '2026-12-09 10:00'
---

# 000002 — OAuth Flow
""",
        encoding="utf-8",
    )
    (tmp_path / "specs" / "000002-oauth-flow" / "tasks.md").write_text(
        "# Tasks\n\n- [x] T-1 Done\n- [ ] T-2 Pending\n",
        encoding="utf-8",
    )

    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    return tmp_path


def test_status_cockpit_board_graph_and_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-1, AC-2, AC-3, AC-4: Cockpit, Kanban board, dependency graph, and JSON output."""
    _seed_workspace(tmp_path)
    capsys.readouterr()

    # AC-1: Default cockpit
    rc = run_cli(["status", "--local", "--no-color"], cwd=tmp_path)
    assert rc == 0
    out = capsys.readouterr().out
    assert "cockpit-demo v1.2.0" in out
    assert "Roadmap OK" in out
    assert "Decisions: 1 active" in out
    assert "ACTIVE / OPEN SPECS" in out
    assert "000002" in out
    assert "1/2" in out
    assert "DEC-001" in out
    assert "DEC-002" not in out  # superseded excluded
    assert "RECENTLY SHIPPED" in out
    assert "v1.1.0" in out
    assert "\033[" not in out

    # AC-2: Kanban board
    rc = run_cli(["status", "--local", "--board", "--recent", "3", "--no-color"], cwd=tmp_path)
    assert rc == 0
    board_out = capsys.readouterr().out
    assert "Kanban Board" in board_out
    assert "OPEN (" in board_out
    assert "IN PROGRESS (1)" in board_out
    assert "000002 OAuth Flow" in board_out
    assert "000001 JWT Core" in board_out

    # AC-3: Dependency graph
    rc = run_cli(["status", "--local", "--graph", "--epic", "E-0001", "--no-color"], cwd=tmp_path)
    assert rc == 0
    graph_out = capsys.readouterr().out
    assert "E-0001 Auth Platform" in graph_out
    assert "000001 JWT Core" in graph_out
    assert "[done]" in graph_out
    assert "000002 OAuth Flow" in graph_out
    assert "[ready]" in graph_out
    assert "000003 Session Revocation" in graph_out
    assert "[blocked by 000002]" in graph_out

    # AC-4: JSON output
    rc = run_cli(["status", "--local", "--json"], cwd=tmp_path)
    assert rc == 0
    json_raw = capsys.readouterr().out
    assert "\033[" not in json_raw
    data = json.loads(json_raw)
    assert data["project"] == "cockpit-demo"
    assert data["version"] == "1.2.0"
    assert data["health"]["roadmap_ok"] is True
    assert data["health"]["active_decisions_count"] == 1
    assert [d["id"] for d in data["active_decisions"]] == ["DEC-001"]
    assert len(data["epics"]) == 1
    assert data["epics"][0]["epic_id"] == "E-0001"


def test_status_empty_repo_and_ascii_fallback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-5: Empty repo exits 0 cleanly and ASCII mode is fully cp1252-encodable."""
    assert run_cli(["init", "--project", "empty-proj"], cwd=tmp_path) == 0
    capsys.readouterr()

    for extra in ([], ["--board"], ["--graph"], ["--json"]):
        rc = run_cli(["status", "--local", "--no-color", *extra], cwd=tmp_path)
        assert rc == 0
        out = capsys.readouterr().out
        assert out.strip() != ""
        assert "\033[" not in out

    config = load_project_config(tmp_path / "spechatch.project.yml")
    snap = build_status_snapshot(config, tmp_path)
    for rendered in (
        render_status_cockpit(snap, color=False, unicode_ui=False),
        render_status_board(snap, color=False, unicode_ui=False),
        render_status_graph(snap, color=False, unicode_ui=False),
    ):
        rendered.encode("cp1252")
        assert "\033[" not in rendered


def test_status_remote_error_and_auto_sync_graceful_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Explicit --remote fails cleanly when offline; auto-sync warns and falls back to local."""
    assert run_cli(["init", "--project", "remote-test"], cwd=tmp_path) == 0
    capsys.readouterr()
    monkeypatch.setenv("SPECHATCH_URL", "http://127.0.0.1:1")

    rc = run_cli(["status", "--remote"], cwd=tmp_path)
    assert rc == 1
    assert "Error fetching Incubator status" in capsys.readouterr().err

    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "true")
    rc = run_cli(["status", "--no-color"], cwd=tmp_path)
    assert rc == 0
    captured = capsys.readouterr()
    assert "Warning: auto-sync skipped remote status" in captured.err
    assert "Incubator: offline" in captured.out
