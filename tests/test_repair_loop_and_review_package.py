"""000136: Tests for Bounded Repair Loop, Stall Detection, and Human Review Package."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.board_local import build_local_board_data
from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.lessons import create_lesson
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.repair_loop import (
    DefectItem,
    load_run_ledger,
    record_attempt,
    reset_run_ledger,
)
from spechatch.specs import discover_specs, revalidate_spec


def _init_repo(tmp_path: Path) -> Path:
    cfg = default_project_config("demo")
    cfg.verify.max_attempts = 4
    cfg.verify.stall_threshold = 2
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    (tmp_path / "src" / "demo").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "demo" / "app.py").write_text("x = 1\n", encoding="utf-8")
    return tmp_path


def _write_spec(
    root: Path,
    spec_id: str,
    title: str,
    *,
    status: str = "in_progress",
    depends_on: list[str] | None = None,
    limits_yaml: str = "",
) -> Path:
    spec_dir = root / "specs" / f"{spec_id}-{title.lower().replace(' ', '-')}"
    spec_dir.mkdir(parents=True, exist_ok=True)
    deps_yaml = ""
    if depends_on:
        deps_yaml = "depends_on:\n" + "\n".join(f"  - '{d}'" for d in depends_on) + "\n"
    md = spec_dir / "specification.md"
    md.write_text(
        f"---\n"
        f"id: '{spec_id}'\n"
        f"kind: spec\n"
        f"title: {title}\n"
        f"status: {status}\n"
        f"version: 0.1.0\n"
        f"{deps_yaml}"
        f"{limits_yaml}"
        f"scope:\n"
        f"  - src/demo/**\n"
        f"tests:\n"
        f"  required: false\n"
        f"---\n\n# {spec_id} — {title}\n\n"
        f"## 3. Acceptance Criteria\n\n"
        f"- [x] **AC-1:** **GIVEN** a, **WHEN** b, **THEN** c.\n"
        f"- [ ] **AC-2:** **GIVEN** d, **WHEN** e, **THEN** f.\n",
        encoding="utf-8",
    )
    (spec_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text(
        "- [x] **T1:** Done task\n- [ ] **T2:** Open task\n", encoding="utf-8"
    )
    return md


def test_repair_loop_stall_exhausted_accepted_and_per_spec_limits(tmp_path: Path) -> None:
    """000136 (AC-1): Persisted ledger tracks progress, detects stalls/exhaustion, honors limits override."""
    _init_repo(tmp_path)
    _write_spec(
        tmp_path,
        "000001",
        "Bounded Feature",
        limits_yaml="limits:\n  max_attempts: 4\n  stall_threshold: 2\n",
    )
    cfg = default_project_config("demo")
    specs, _ = discover_specs(cfg, tmp_path)
    spec = specs[0]

    d1 = DefectItem(code="err_a", path="src/demo/app.py", message="Failure A")
    d2 = DefectItem(code="err_b", path="src/demo/app.py", message="Failure B")

    # Attempt 1: 2 defects -> repair_needed
    l1 = record_attempt(cfg, tmp_path, spec, [d1, d2])
    assert l1.verdict == "repair_needed"
    assert l1.needs_human is False
    assert l1.consecutive_stalls == 0

    # Attempt 2: same 2 defects -> consecutive_stalls=1, still repair_needed
    l2 = record_attempt(cfg, tmp_path, spec, [d1, d2])
    assert l2.verdict == "repair_needed"
    assert l2.consecutive_stalls == 1

    # Attempt 3: still 2 defects -> consecutive_stalls=2 == stall_threshold -> blocked + needs_human
    l3 = record_attempt(cfg, tmp_path, spec, [d1, d2])
    assert l3.verdict == "blocked"
    assert l3.needs_human is True
    assert l3.consecutive_stalls == 2

    # Attempt 4: reaches max_attempts=4 with defects -> exhausted + needs_human
    l4 = record_attempt(cfg, tmp_path, spec, [d1])
    assert l4.verdict == "exhausted"
    assert l4.needs_human is True

    # Reset and record clean acceptance
    assert reset_run_ledger(tmp_path, "000001") is True
    assert load_run_ledger(tmp_path, "000001") is None
    l_ok = record_attempt(cfg, tmp_path, spec, [])
    assert l_ok.verdict == "accepted"
    assert l_ok.needs_human is False

    # Corrupted JSON is handled gracefully
    run_file = tmp_path / ".spechatch" / "runs" / "000001.json"
    run_file.write_text("{not valid json", encoding="utf-8")
    assert load_run_ledger(tmp_path, "000001") is None


def test_mcp_verify_context_review_package_and_local_board_needs_human(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """000136 (AC-2, AC-3, AC-4): MCP repair_loop, understand --review-package, and board needs_human."""
    _init_repo(tmp_path)
    s1 = _write_spec(tmp_path, "000001", "Upstream Spec", status="done")
    _write_spec(
        tmp_path,
        "000002",
        "Downstream Spec",
        status="in_review",
        depends_on=["000001"],
        limits_yaml="limits:\n  max_attempts: 2\n  stall_threshold: 1\n",
    )
    cfg = default_project_config("demo")
    revalidate_spec(cfg, tmp_path, "000002")
    # Mutate upstream so 000002 becomes stale
    s1.write_text(s1.read_text(encoding="utf-8") + "\nUpdated upstream.\n", encoding="utf-8")

    # Add a scoped lesson matching src/demo/**
    create_lesson(
        cfg,
        tmp_path,
        title="Always validate demo payloads",
        severity="high",
        scope=["src/demo/**"],
    )

    # Record a stalled attempt on 000002 so needs_human=True
    specs, _ = discover_specs(cfg, tmp_path)
    spec2 = next(s for s in specs if s.id == "000002")
    d = DefectItem(code="lint_fail", path="src/demo/app.py", message="Type error")
    record_attempt(cfg, tmp_path, spec2, [d])
    ledger = record_attempt(cfg, tmp_path, spec2, [d])
    assert ledger.needs_human is True
    assert ledger.verdict == "exhausted"

    # MCP context surfaces repair_loop for focused spec
    svc = SpechatchMCPToolset(cwd=tmp_path)
    ctx = svc.context(spec_id="000002", remote=False)
    assert ctx["spec"]["repair_loop"]["needs_human"] is True
    assert ctx["spec"]["repair_loop"]["verdict"] == "exhausted"

    # Local board surfaces needs_human and repair_verdict on node 000002
    board = build_local_board_data(cfg, tmp_path)
    node2 = next(n for n in board["nodes"] if n["id"] == "000002")
    assert node2["needs_human"] is True
    assert node2["repair_verdict"] == "exhausted"

    # CLI `spechatch understand 000002 --review-package --json`
    assert run_cli(["understand", "000002", "--review-package", "--json"], cwd=tmp_path) == 0
    pkg = json.loads(capsys.readouterr().out)
    assert pkg["spec_id"] == "000002"
    assert pkg["ac_checked"] == 1
    assert pkg["ac_total"] == 2
    assert pkg["tasks_done"] == 1
    assert pkg["tasks_total"] == 2
    assert pkg["needs_revalidation"] is True
    assert pkg["stale_upstream_ids"] == ["000001"]
    assert pkg["matched_lessons"][0]["id"] == "LL-0001"
    assert pkg["repair_loop"]["needs_human"] is True

    # CLI `spechatch understand 000002 --review-package -o review.md`
    assert (
        run_cli(["understand", "000002", "--review-package", "-o", "review.md"], cwd=tmp_path) == 0
    )
    capsys.readouterr()
    md_text = (tmp_path / "review.md").read_text(encoding="utf-8")
    assert "# Human Review Package — `000002`" in md_text
    assert "## 4. Bounded Repair Loop Telemetry" in md_text
    assert "## 5. Human Checkpoint Sign-Off" in md_text

    # MCP verify records clean attempt -> accepted
    ver = svc.verify(spec_id="000002", check_roadmap=False)
    assert ver["repair_loop"]["verdict"] == "accepted"
    assert ver["repair_loop"]["needs_human"] is False
