"""Tests for offline local-disk epic roll-up, DAG readiness, and CLI fallback (spec 000095)."""

from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.epic_local import (
    LocalEpicError,
    compute_local_epic_next,
    compute_local_epic_progress,
)
from spechatch.settings import get_settings


def _set_spec_status(spec_md: Path, status: str) -> None:
    text = spec_md.read_text(encoding="utf-8")
    updated = text.replace("status: draft", f"status: {status}", 1)
    spec_md.write_text(updated, encoding="utf-8")


def _seed_epic_repo(repo: Path) -> None:
    assert run_cli(["init", "--project", "epiclocal"], cwd=repo) == 0
    assert run_cli(["new", "epic", "Auth Platform", "--local"], cwd=repo) == 0
    assert run_cli(["new", "spec", "Core Tokens", "--epic", "E-0001", "--local"], cwd=repo) == 0
    assert (
        run_cli(
            [
                "new",
                "spec",
                "Session Store",
                "--epic",
                "E-0001",
                "--depends-on",
                "000001",
                "--local",
            ],
            cwd=repo,
        )
        == 0
    )
    assert (
        run_cli(
            [
                "new",
                "spec",
                "OAuth Provider",
                "--epic",
                "E-0001",
                "--depends-on",
                "000002",
                "--local",
            ],
            cwd=repo,
        )
        == 0
    )
    assert (
        run_cli(
            [
                "new",
                "spec",
                "Audit Trail",
                "--epic",
                "E-0001",
                "--local",
            ],
            cwd=repo,
        )
        == 0
    )
    assert (
        run_cli(
            [
                "new",
                "spec",
                "Legacy SAML",
                "--epic",
                "E-0001",
                "--local",
            ],
            cwd=repo,
        )
        == 0
    )

    # 000001: done (complete) -> unblocks 000002
    _set_spec_status(repo / "specs" / "000001-core-tokens" / "specification.md", "done")
    # 000002: draft (open, depends_on 000001=done) -> READY
    # 000003: draft (open, depends_on 000002=draft) -> BLOCKED
    # 000004: in_progress (active)
    _set_spec_status(repo / "specs" / "000004-audit-trail" / "specification.md", "in_progress")
    # 000005: deferred (closed)
    _set_spec_status(repo / "specs" / "000005-legacy-saml" / "specification.md", "deferred")


def test_local_epic_progress_and_next_dag(tmp_path: Path) -> None:
    """000095 (AC-1, AC-2): Accurate local roll-up counts, derived_status, and DAG readiness."""
    _seed_epic_repo(tmp_path)
    cfg = load_project_config(tmp_path / "spechatch.project.yml")

    progress, ready = compute_local_epic_progress(cfg, tmp_path, "E-0001")
    assert progress["epic_id"] == "E-0001"
    assert progress["title"] == "Auth Platform"
    assert progress["source"] == "local"
    assert progress["leases_checked"] is False
    assert progress["total"] == 5
    assert progress["done"] == 1
    assert progress["active"] == 1
    assert progress["open"] == 2
    assert progress["closed"] == 1
    assert progress["ready"] == 1
    assert progress["blocked"] == 1
    assert progress["derived_status"] == "in_progress"
    assert [c["spec_id"] for c in progress["children"]] == [
        "000001",
        "000002",
        "000003",
        "000004",
        "000005",
    ]
    assert [r["spec_id"] for r in ready] == ["000002"]

    nxt = compute_local_epic_next(cfg, tmp_path, "E-0001")
    assert nxt["epic_id"] == "E-0001"
    assert nxt["source"] == "local"
    assert nxt["leases_checked"] is False
    assert [r["spec_id"] for r in nxt["ready"]] == ["000002"]


def test_local_epic_derived_status_ready_to_close(tmp_path: Path) -> None:
    """000095 (AC-1): All non-closed children complete -> derived_status == 'ready_to_close'."""
    assert run_cli(["init", "--project", "epiclose"], cwd=tmp_path) == 0
    assert run_cli(["new", "epic", "Close Me", "--local"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Part A", "--epic", "E-0001", "--local"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Part B", "--epic", "E-0001", "--local"], cwd=tmp_path) == 0
    _set_spec_status(tmp_path / "specs" / "000001-part-a" / "specification.md", "done")
    _set_spec_status(tmp_path / "specs" / "000002-part-b" / "specification.md", "deferred")

    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    progress, ready = compute_local_epic_progress(cfg, tmp_path, "E-0001")
    assert progress["total"] == 2
    assert progress["done"] == 1
    assert progress["closed"] == 1
    assert progress["derived_status"] == "ready_to_close"
    assert ready == []


def test_local_epic_edge_cases(tmp_path: Path) -> None:
    """000095 (AC-5): Empty epic, missing epic ID, non-epic ID, and unknown depends_on target."""
    assert run_cli(["init", "--project", "epicedge"], cwd=tmp_path) == 0
    assert run_cli(["new", "epic", "Empty Epic", "--local"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Standalone Spec", "--local"], cwd=tmp_path) == 0
    cfg = load_project_config(tmp_path / "spechatch.project.yml")

    # Empty epic
    progress, ready = compute_local_epic_progress(cfg, tmp_path, "E-0001")
    assert progress["total"] == 0
    assert progress["derived_status"] == "draft"
    assert progress["children"] == []
    assert ready == []

    # Missing epic
    with pytest.raises(LocalEpicError, match="not found"):
        compute_local_epic_progress(cfg, tmp_path, "E-9999")

    # Non-epic ID
    with pytest.raises(LocalEpicError, match="expected 'epic'"):
        compute_local_epic_progress(cfg, tmp_path, "000001")

    # Unresolved depends_on treats child as blocked without raising
    assert (
        run_cli(
            [
                "new",
                "spec",
                "Ghost Dep",
                "--epic",
                "E-0001",
                "--depends-on",
                "009999",
                "--local",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    progress2, ready2 = compute_local_epic_progress(cfg, tmp_path, "E-0001")
    assert progress2["total"] == 1
    assert progress2["blocked"] == 1
    assert progress2["ready"] == 0
    assert ready2 == []


def test_cli_epic_status_and_next_offline_and_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000095 (AC-4, AC-5): CLI spechatch epic status|next works offline, supports --local/--remote."""
    empty_env = tmp_path / "empty.env"
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "false")
    monkeypatch.delenv("SPECHATCH_INCUBATOR_URL", raising=False)
    get_settings.cache_clear()

    _seed_epic_repo(tmp_path)
    capsys.readouterr()

    # Default offline (auto_sync=false)
    assert run_cli(["epic", "status", "E-0001"], cwd=tmp_path, global_env=empty_env) == 0
    out_st = capsys.readouterr().out
    assert "E-0001 — Auth Platform" in out_st
    assert "1/5 done" in out_st
    assert "[local]" in out_st

    assert run_cli(["epic", "next", "E-0001"], cwd=tmp_path, global_env=empty_env) == 0
    out_nx = capsys.readouterr().out
    assert "000002" in out_nx
    assert "000003" not in out_nx
    assert "soft leases require Incubator" in out_nx

    # Explicit --local
    assert run_cli(["epic", "status", "E-0001", "--local"], cwd=tmp_path, global_env=empty_env) == 0
    assert "[local]" in capsys.readouterr().out

    # Explicit --remote without Incubator configured -> exit 1 (never hits live server)
    assert (
        run_cli(["epic", "status", "E-0001", "--remote"], cwd=tmp_path, global_env=empty_env) == 1
    )
    assert "Error:" in capsys.readouterr().err

    # Auto-sync enabled + no Incubator URL -> warns and falls back to local
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "true")
    get_settings.cache_clear()
    assert run_cli(["epic", "status", "E-0001"], cwd=tmp_path, global_env=empty_env) == 0
    captured = capsys.readouterr()
    assert "[local]" in captured.out
    assert "Warning:" in captured.err

    # Missing epic -> exit 1
    assert run_cli(["epic", "status", "E-9999", "--local"], cwd=tmp_path, global_env=empty_env) == 1
    assert "not found" in capsys.readouterr().err
    get_settings.cache_clear()
