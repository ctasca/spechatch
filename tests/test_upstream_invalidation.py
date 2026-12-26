"""000135: Tests for Selective Upstream Invalidation (needs_revalidation) on depends_on edges."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.board_local import build_local_board_data
from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache, run_migrations
from spechatch.incubator.events import get_event_bus
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.roadmap import render_roadmap
from spechatch.settings import get_settings
from spechatch.specs import (
    SpecError,
    compute_upstream_invalidation,
    discover_specs,
    revalidate_spec,
    transition_spec_status,
)
from spechatch.verify import verify_repository


def _write_spec(
    root: Path,
    spec_id: str,
    title: str,
    *,
    status: str = "draft",
    depends_on: list[str] | None = None,
    body: str = "Initial body.",
) -> Path:
    spec_dir = root / "specs" / f"{spec_id}-{title.lower().replace(' ', '-')}"
    spec_dir.mkdir(parents=True, exist_ok=True)
    deps_yaml = ""
    if depends_on:
        deps_lines = "\n".join(f"  - '{d}'" for d in depends_on)
        deps_yaml = f"depends_on:\n{deps_lines}\n"
    md_path = spec_dir / "specification.md"
    md_path.write_text(
        f"---\n"
        f"id: '{spec_id}'\n"
        f"kind: spec\n"
        f"title: {title}\n"
        f"status: {status}\n"
        f"{deps_yaml}"
        f"tests:\n"
        f"  required: false\n"
        f"---\n\n# {spec_id} — {title}\n\n{body}\n",
        encoding="utf-8",
    )
    return md_path


def _init_repo(tmp_path: Path, *, depth: str = "direct", block_stale_done: bool = False) -> Path:
    cfg = default_project_config("demo")
    cfg.verify.invalidation_depth = depth  # type: ignore[assignment]
    cfg.verify.block_stale_done = block_stale_done
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    return tmp_path


def test_upstream_hashes_stamp_direct_and_transitive_invalidation_and_revalidate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """000135 (AC-1, AC-2): Auto-stamp on transition, direct & transitive invalidation, revalidate CLI."""
    _init_repo(tmp_path)
    s1 = _write_spec(tmp_path, "000001", "Upstream Core", status="done")
    _write_spec(tmp_path, "000002", "Middle Service", status="draft", depends_on=["000001"])
    _write_spec(tmp_path, "000003", "Downstream UI", status="draft", depends_on=["000002"])
    _write_spec(tmp_path, "000004", "Unrelated Feature", status="in_progress")

    cfg = default_project_config("demo")
    # Transitioning 000002 -> in_progress auto-stamps upstream_hashes for 000001
    res = transition_spec_status(cfg, tmp_path, "000002", "in_progress")
    assert "000001" in res.spec.upstream_hashes
    # Also stamp 000003 -> in_progress
    res3 = transition_spec_status(cfg, tmp_path, "000003", "in_progress")
    assert "000002" in res3.spec.upstream_hashes

    # Initially zero stale specs
    specs, _ = discover_specs(cfg, tmp_path)
    assert compute_upstream_invalidation(specs, depth="direct") == {}
    assert compute_upstream_invalidation(specs, depth="transitive") == {}

    # Modify upstream 000001 -> direct flags ONLY 000002; transitive flags 000002 and 000003; NEVER 000004
    s1.write_text(
        s1.read_text(encoding="utf-8") + "\n## Revision\nChanged API contract.\n", encoding="utf-8"
    )
    specs, _ = discover_specs(cfg, tmp_path)
    direct = compute_upstream_invalidation(specs, depth="direct")
    assert direct == {"000002": ["000001"]}

    transitive = compute_upstream_invalidation(specs, depth="transitive")
    assert transitive["000002"] == ["000001"]
    assert transitive["000003"] == ["000002"]
    assert "000004" not in transitive

    # Verify emits upstream_needs_revalidation warning
    report = verify_repository(cfg, tmp_path, check_roadmap=False)
    stale_findings = [f for f in report.findings if f.code == "upstream_needs_revalidation"]
    assert len(stale_findings) == 1
    assert stale_findings[0].spec_id == "000002"
    assert stale_findings[0].severity == "warning"

    # MCP context surfaces stale_specs & focused needs_revalidation
    svc = SpechatchMCPToolset(cwd=tmp_path)
    ctx = svc.context(spec_id="000002", remote=False)
    assert ctx["stale_specs"] == [{"id": "000002", "stale_upstream_ids": ["000001"]}]
    assert ctx["spec"]["needs_revalidation"] is True
    assert ctx["spec"]["stale_upstream_ids"] == ["000001"]

    # ROADMAP marks stale row
    rm_md = render_roadmap(cfg, specs, tmp_path)
    assert "⚠ stale" in rm_md

    # Local board data includes needs_revalidation, stale_upstream_ids, and stale edge
    board = build_local_board_data(cfg, tmp_path)
    nodes_by_id = {n["id"]: n for n in board["nodes"]}
    assert nodes_by_id["000002"]["needs_revalidation"] is True
    assert nodes_by_id["000002"]["stale_upstream_ids"] == ["000001"]
    assert nodes_by_id["000004"]["needs_revalidation"] is False
    dep_edge = next(
        e for e in board["edges"] if e["source"] == "000001" and e["target"] == "000002"
    )
    assert dep_edge["stale"] is True

    # Opt-in block_stale_done blocks transitioning 000002 -> done until revalidated
    cfg_strict = default_project_config("demo")
    cfg_strict.verify.block_stale_done = True
    with pytest.raises(SpecError, match="spechatch revalidate 000002"):
        transition_spec_status(cfg_strict, tmp_path, "000002", "done")

    # CLI `spechatch revalidate --all-stale --json` clears staleness
    assert run_cli(["revalidate", "--all-stale", "--json"], cwd=tmp_path) == 0
    out = json.loads(capsys.readouterr().out)
    assert [item["spec_id"] for item in out["revalidated"]] == ["000002"]

    specs_after, _ = discover_specs(cfg, tmp_path)
    assert "000002" not in compute_upstream_invalidation(specs_after, depth="direct")

    # Now transition to done succeeds even with block_stale_done=True
    done_res = transition_spec_status(cfg_strict, tmp_path, "000002", "done")
    assert done_res.status == "done"


def test_cycle_safe_transitive_invalidation(tmp_path: Path) -> None:
    """000135: Cyclic depends_on graphs terminate safely without infinite loops."""
    _init_repo(tmp_path)
    s1 = _write_spec(tmp_path, "000001", "Cycle A", status="in_progress", depends_on=["000002"])
    _write_spec(tmp_path, "000002", "Cycle B", status="in_progress", depends_on=["000001"])
    cfg = default_project_config("demo")
    revalidate_spec(cfg, tmp_path, "000001")
    revalidate_spec(cfg, tmp_path, "000002")

    s1.write_text(s1.read_text(encoding="utf-8") + "\nMutated.\n", encoding="utf-8")
    specs, _ = discover_specs(cfg, tmp_path)
    stale = compute_upstream_invalidation(specs, depth="transitive")
    assert "000002" in stale


def test_incubator_revise_emits_post_commit_needs_revalidation_sse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """000135 (AC-3): Incubator revise publishes post-commit spec.needs_revalidation SSE for dependents."""
    db_url = f"sqlite:///{(tmp_path / 'inc_reval.db').as_posix()}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "SuperSecret123!")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", "shk_test_admin_reval_000135")
    get_settings.cache_clear()
    clear_engine_cache()
    run_migrations("head", database_url=db_url)

    hdr = {"Authorization": "Bearer shk_test_admin_reval_000135"}
    published: list[tuple[str, dict[str, object]]] = []
    bus = get_event_bus()
    orig_publish = bus.publish

    def _spy_publish(*args: object, **kwargs: object) -> object:
        ev_name = str(kwargs.get("event") if "event" in kwargs else (args[0] if args else ""))
        data = kwargs.get("data") if isinstance(kwargs.get("data"), dict) else {}
        published.append((ev_name, data))
        return orig_publish(*args, **kwargs)  # type: ignore[arg-type]

    bus.publish = _spy_publish  # type: ignore[method-assign]
    try:
        with TestClient(create_app()) as client:
            assert (
                client.post(
                    "/api/spechatch/v1/projects",
                    headers=hdr,
                    json={"slug": "demo", "name": "Demo"},
                ).status_code
                == 201
            )
            assert (
                client.post(
                    "/api/spechatch/v1/projects/demo/roadmap/bulk",
                    headers=hdr,
                    json={
                        "specs": [
                            {
                                "spec_id": "000001",
                                "kind": "spec",
                                "title": "Upstream",
                                "status": "done",
                                "depends_on": [],
                                "content_hash": "aaaaaaaaaaaaaaaa",
                            },
                            {
                                "spec_id": "000002",
                                "kind": "spec",
                                "title": "Downstream",
                                "status": "in_progress",
                                "depends_on": ["000001"],
                                "content_hash": "bbbbbbbbbbbbbbbb",
                            },
                        ]
                    },
                ).status_code
                == 200
            )
            r_rev = client.post(
                "/api/spechatch/v1/projects/demo/specs/000001/revise",
                headers=hdr,
                json={"summary": "Changed API contract"},
            )
            assert r_rev.status_code == 201, r_rev.text

        reval_events = [data for ev, data in published if ev == "spec.needs_revalidation"]
        assert len(reval_events) == 1
        assert reval_events[0]["upstream_spec_id"] == "000001"
        assert reval_events[0]["downstream_spec_ids"] == ["000002"]
    finally:
        bus.publish = orig_publish  # type: ignore[method-assign]
        get_settings.cache_clear()
        clear_engine_cache()


def test_content_and_constitution_hashes_are_crlf_invariant(tmp_path: Path) -> None:
    """HF-0029 (AC-1, AC-2): CRLF checkouts on Windows yield identical content/constitution hashes as LF."""
    from spechatch.specs import compute_constitution_hash, compute_content_hash

    lf_dir = tmp_path / "lf"
    crlf_dir = tmp_path / "crlf"
    (lf_dir / "specs" / "000001-demo").mkdir(parents=True)
    (crlf_dir / "specs" / "000001-demo").mkdir(parents=True)

    spec_md = "---\nid: '000001'\nkind: spec\ntitle: Demo\nstatus: done\n---\n# 000001\nLine 2\n"
    tasks_md = "# Tasks\n- [x] T1\n"
    const_md = "# Constitution\nRule 1\nRule 2\n"

    (lf_dir / "specs" / "000001-demo" / "specification.md").write_bytes(spec_md.encode("utf-8"))
    (lf_dir / "specs" / "000001-demo" / "tasks.md").write_bytes(tasks_md.encode("utf-8"))
    (lf_dir / "specs" / "constitution.md").write_bytes(const_md.encode("utf-8"))

    (crlf_dir / "specs" / "000001-demo" / "specification.md").write_bytes(
        spec_md.replace("\n", "\r\n").encode("utf-8")
    )
    (crlf_dir / "specs" / "000001-demo" / "tasks.md").write_bytes(
        tasks_md.replace("\n", "\r\n").encode("utf-8")
    )
    (crlf_dir / "specs" / "constitution.md").write_bytes(
        const_md.replace("\n", "\r\n").encode("utf-8")
    )

    # Multi-file spec directory hash matches across LF and CRLF
    assert compute_content_hash(lf_dir / "specs" / "000001-demo") == compute_content_hash(
        crlf_dir / "specs" / "000001-demo"
    )
    # Single-file spec hash matches across LF and CRLF
    assert compute_content_hash(
        lf_dir / "specs" / "000001-demo" / "specification.md"
    ) == compute_content_hash(crlf_dir / "specs" / "000001-demo" / "specification.md")
    # Constitution hash matches across LF and CRLF
    cfg = default_project_config("demo")
    assert compute_constitution_hash(cfg, lf_dir) == compute_constitution_hash(cfg, crlf_dir)
