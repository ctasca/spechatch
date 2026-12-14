"""Tests for `spechatch hatch` draft spec scaffolding (000090)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from spechatch.clarify import audit_spec_clarity
from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.hatch import (
    discover_brownfield_surfaces,
    hatch_candidates,
    select_candidates_interactively,
)
from spechatch.inspect_specs import inspect_specs
from spechatch.wizard import StdlibAnsiPrompter


def _seed_brownfield_repo(tmp_path: Path, *, init_spechatch: bool = True) -> None:
    src = tmp_path / "src" / "payments"
    src.mkdir(parents=True)
    (src / "refunds.py").write_text(
        "from pydantic import BaseModel\n\n"
        "class RefundRequest(BaseModel):\n"
        "    order_id: str\n\n"
        "@router.post('/refunds')\n"
        "def create_refund():\n"
        "    return {}\n",
        encoding="utf-8",
    )
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_refunds.py").write_text("def test_refund(): assert True\n", encoding="utf-8")

    (tmp_path / "app" / "Http" / "Controllers").mkdir(parents=True)
    (tmp_path / "app" / "Http" / "Controllers" / "OrderController.php").write_text(
        "<?php\nclass OrderController {\n"
        "  #[Route('/api/orders', methods: ['GET'])]\n"
        "  public function index() {}\n}\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "Feature").mkdir(parents=True)
    (tmp_path / "tests" / "Feature" / "OrderTest.php").write_text(
        "<?php class OrderTest {}\n", encoding="utf-8"
    )
    if init_spechatch:
        assert run_cli(["init", "--project", "brownfield"], cwd=tmp_path) == 0


def test_hatch_write_scaffolds_conforming_specs_with_clarify_markers_and_roadmap(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _seed_brownfield_repo(tmp_path)
    capsys.readouterr()

    # AC-1: --all scaffolds both Python and PHP candidates and syncs ROADMAP.md
    rc = run_cli(["hatch", "--all", "--json"], cwd=tmp_path)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is False
    assert payload["created_count"] == 2
    assert payload["skipped_count"] == 0

    created_ids = [r["spec_id"] for r in payload["results"] if r["status"] == "created"]
    assert len(created_ids) == 2

    # AC-2: Every hatched spec passes `spechatch inspect` and surfaces `[NEEDS CLARIFICATION]` in `clarify`
    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    insp = inspect_specs(cfg, tmp_path)
    assert insp.passed is True, f"Inspect findings: {[r.findings for r in insp.results]}"

    for sid in created_ids:
        clar = audit_spec_clarity(cfg, tmp_path, sid)
        assert len(clar.markers) >= 3, f"Expected actionable clarification markers in {sid}"

    # Verify linked tests.paths and hatched_from in generated specification.md
    spec_dirs = sorted((tmp_path / "specs").glob("0000*"))
    assert len(spec_dirs) == 2
    combined_specs_text = "\n".join(
        (d / "specification.md").read_text(encoding="utf-8") for d in spec_dirs
    )
    assert "tests/test_refunds.py" in combined_specs_text
    assert "tests/Feature/OrderTest.php" in combined_specs_text
    assert "hatched_from:" in combined_specs_text
    assert "POST /refunds" in combined_specs_text
    assert "GET /api/orders" in combined_specs_text

    # ROADMAP.md synced automatically
    roadmap_text = (tmp_path / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    for sid in created_ids:
        assert sid in roadmap_text

    # AC-3: Second run without --force skips already-hatched modules idempotently
    rc2 = run_cli(["hatch", "--all", "--json"], cwd=tmp_path)
    assert rc2 == 0
    payload2 = json.loads(capsys.readouterr().out)
    assert payload2["created_count"] == 0
    assert payload2["skipped_count"] == 2

    # --force re-hatches when requested
    rc3 = run_cli(["hatch", "src/payments", "--write", "--force", "--json"], cwd=tmp_path)
    assert rc3 == 0
    payload3 = json.loads(capsys.readouterr().out)
    assert payload3["created_count"] == 1


def test_hatch_dry_run_uninitialized_and_interactive_selection(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Uninitialized repo: --write exits 1 with clear hint
    _seed_brownfield_repo(tmp_path, init_spechatch=False)
    rc_uninit = run_cli(["hatch", "--all"], cwd=tmp_path)
    assert rc_uninit == 1
    assert "spechatch.project.yml not found" in capsys.readouterr().err

    # Initialize repo
    assert run_cli(["init", "--project", "brownfield"], cwd=tmp_path) == 0
    capsys.readouterr()

    # AC-4: --all --dry-run creates zero files
    rc_dry = run_cli(["hatch", "--all", "--dry-run"], cwd=tmp_path)
    assert rc_dry == 0
    dry_out = capsys.readouterr().out
    assert "[DRY-RUN]" in dry_out
    assert list((tmp_path / "specs").glob("0000*")) == []

    # AC-5: Interactive selection picks only candidate #1
    report = discover_brownfield_surfaces(tmp_path)
    assert len(report.candidates) == 2
    prompter = StdlibAnsiPrompter(
        input_stream=io.StringIO("1\n"),
        output_stream=io.StringIO(),
        use_color=False,
    )
    selected = select_candidates_interactively(report.candidates, prompter)
    assert len(selected) == 1

    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    run_res = hatch_candidates(cfg, tmp_path, selected)
    assert run_res.created_count == 1
    assert len(list((tmp_path / "specs").glob("0000*"))) == 1
