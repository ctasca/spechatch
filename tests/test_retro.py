"""Tests for Spec 000143 — Evidence-Based Sprint and Release Retrospectives (`spechatch retro`)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli


def _seed_retro_repo(tmp_path: Path) -> Path:
    assert run_cli(["init", "--project", "retro-demo"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0
    assert run_cli(["new", "epic", "Payments"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Checkout API", "--epic", "E-0001"], cwd=tmp_path) == 0
    assert run_cli(["new", "bugfix", "Fix double charge", "--epic", "E-0001"], cwd=tmp_path) == 0
    assert run_cli(["new", "hotfix", "Fix webhook crash"], cwd=tmp_path) == 0

    # Mark 000001 done with a Change Delta (post-merge revision)
    spec1 = tmp_path / "specs" / "000001-checkout-api" / "specification.md"
    spec1.write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Checkout API\n"
        "status: done\n"
        "epic_id: E-0001\n"
        "version: 1.0.0\n"
        "created: '2026-12-10 09:00'\n"
        "updated: '2026-12-15 10:00'\n"
        "---\n\n"
        "# 000001 — Checkout API\n\n"
        "## Change Delta (2026-12-16)\n- Added idempotency key.\n",
        encoding="utf-8",
    )

    # Mark BUG-0001 done (has an LL-0001 lesson)
    bug1 = tmp_path / "specs" / "bugfixes" / "BUG-0001-fix-double-charge.md"
    bug1.write_text(
        "---\n"
        "id: BUG-0001\n"
        "kind: bugfix\n"
        "title: Fix double charge\n"
        "status: done\n"
        "epic_id: E-0001\n"
        "version: 1.0.1\n"
        "created: '2026-12-16 09:00'\n"
        "updated: '2026-12-17 10:00'\n"
        "---\n\n# BUG-0001\n",
        encoding="utf-8",
    )

    # Mark HF-0001 done (NO lesson -> must show in defects_without_lessons!)
    hf1 = tmp_path / "specs" / "hotfixes" / "HF-0001-fix-webhook-crash.md"
    hf1.write_text(
        "---\n"
        "id: HF-0001\n"
        "kind: hotfix\n"
        "title: Fix webhook crash\n"
        "status: done\n"
        "version: 1.0.2\n"
        "created: '2026-12-18 09:00'\n"
        "updated: '2026-12-18 11:00'\n"
        "---\n\n# HF-0001\n",
        encoding="utf-8",
    )

    # Seed LL-0001 for BUG-0001
    lessons_dir = tmp_path / "specs" / "lessons"
    lessons_dir.mkdir(parents=True, exist_ok=True)
    (lessons_dir / "LL-0001-idempotency.md").write_text(
        "---\n"
        "id: LL-0001\n"
        "title: Always enforce idempotency keys on checkout\n"
        "status: active\n"
        "severity: high\n"
        "source_spec: BUG-0001\n"
        "created: '2026-12-17 12:00'\n"
        "updated: '2026-12-17 12:00'\n"
        "---\n\n# LL-0001\n",
        encoding="utf-8",
    )

    # Seed a stalled repair-loop ledger for 000001
    runs_dir = tmp_path / ".spechatch" / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / "000001.json").write_text(
        json.dumps(
            {
                "spec_id": "000001",
                "attempts": [
                    {
                        "attempt_number": 1,
                        "timestamp": "2026-12-15T09:00:00Z",
                        "verdict": "repair_needed",
                        "unresolved_count": 1,
                        "resolved_delta": 0,
                        "defect_fingerprint": "fp1",
                        "defects": [],
                    },
                    {
                        "attempt_number": 2,
                        "timestamp": "2026-12-15T09:10:00Z",
                        "verdict": "blocked",
                        "unresolved_count": 1,
                        "resolved_delta": 0,
                        "defect_fingerprint": "fp1",
                        "defects": [],
                    },
                ],
                "consecutive_stalls": 2,
                "needs_human": True,
                "verdict": "blocked",
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_retro_json_markdown_text_file_and_defect_memory_gap(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """000143 (AC-1, AC-2, AC-3): Retro JSON, Markdown, text, -o output, friction hotspots, and missing lesson detection."""
    _seed_retro_repo(tmp_path)
    capsys.readouterr()

    # AC-1 & AC-2: JSON output
    assert run_cli(["retro", "--format", "json"], cwd=tmp_path) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project"] == "retro-demo"
    assert payload["delivery"]["specs_shipped"] == 1
    assert payload["delivery"]["bugfixes_shipped"] == 1
    assert payload["delivery"]["hotfixes_shipped"] == 1
    assert payload["delivery"]["defect_ratio_pct"] == 66.7

    categories = {(f["spec_id"], f["category"]) for f in payload["friction_hotspots"]}
    assert ("000001", "post_merge_revision") in categories
    assert ("000001", "repair_loop") in categories
    assert ("BUG-0001", "defect") in categories
    assert ("HF-0001", "defect") in categories

    assert payload["memory"]["defects_without_lessons"] == ["HF-0001"]
    assert any("spechatch lessons add --source-spec HF-0001" in a for a in payload["action_items"])

    # Epic filter restricts to E-0001 (excludes HF-0001)
    assert run_cli(["retro", "--epic", "E-0001", "--format", "json"], cwd=tmp_path) == 0
    ep_payload = json.loads(capsys.readouterr().out)
    assert ep_payload["delivery"]["hotfixes_shipped"] == 0
    assert ep_payload["memory"]["defects_without_lessons"] == []

    # AC-3: Markdown, text, and -o file output
    out_file = tmp_path / "reports" / "retro.md"
    assert run_cli(["retro", "--format", "markdown", "-o", str(out_file)], cwd=tmp_path) == 0
    capsys.readouterr()
    md_text = out_file.read_text(encoding="utf-8")
    assert "# Retrospective — `retro-demo`" in md_text
    assert "HF-0001" in md_text

    assert run_cli(["retro", "--format", "text"], cwd=tmp_path) == 0
    txt = capsys.readouterr().out
    assert "Retrospective: retro-demo" in txt
    assert "defect ratio 66.7%" in txt

    # Empty date window exits 0 cleanly without division by zero
    assert (
        run_cli(
            ["retro", "--from", "2020-01-01", "--to", "2020-01-31", "--format", "json"],
            cwd=tmp_path,
        )
        == 0
    )
    empty_payload = json.loads(capsys.readouterr().out)
    assert empty_payload["delivery"]["total_in_window"] == 0
    assert empty_payload["delivery"]["defect_ratio_pct"] == 0.0

    # Mutually exclusive --since and --from exits 1
    assert run_cli(["retro", "--since", "7d", "--from", "2026-12-01"], cwd=tmp_path) == 1
    assert "--since and --from cannot be used together" in capsys.readouterr().err


def test_retro_velocity_and_fibonacci_calibration(tmp_path: Path) -> None:
    """Spec 000146 (AC-1): Retro reports delivered Fibonacci points and per-tier friction calibration."""
    from spechatch.config import default_project_config, render_project_config_yaml
    from spechatch.retro import build_retro_report, render_retro_markdown, render_retro_text

    cfg = default_project_config("demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg),
        encoding="utf-8",
    )
    spec1_dir = tmp_path / "specs" / "000001-small"
    spec1_dir.mkdir(parents=True)
    (spec1_dir / "specification.md").write_text(
        "---\nid: '000001'\nkind: spec\ntitle: Small Feature\nstatus: done\nestimate: 3\nupdated: '2026-12-20'\n---\n# 000001\n",
        encoding="utf-8",
    )
    spec2_dir = tmp_path / "specs" / "000002-large"
    spec2_dir.mkdir(parents=True)
    (spec2_dir / "specification.md").write_text(
        "---\nid: '000002'\nkind: spec\ntitle: Larger Feature\nstatus: done\nestimate: 8\nupdated: '2026-12-21'\n---\n# 000002\n\n## Change Delta\n- Revised post-merge.\n",
        encoding="utf-8",
    )
    spec3_dir = tmp_path / "specs" / "000003-unestimated"
    spec3_dir.mkdir(parents=True)
    (spec3_dir / "specification.md").write_text(
        "---\nid: '000003'\nkind: spec\ntitle: No Estimate\nstatus: done\nupdated: '2026-12-22'\n---\n# 000003\n",
        encoding="utf-8",
    )

    report = build_retro_report(cfg, tmp_path)
    assert report.velocity.total_points_delivered == 11
    assert report.velocity.estimated_shipped_count == 2
    assert report.velocity.unestimated_shipped_count == 1
    tiers = {t.points: t for t in report.velocity.tiers}
    assert set(tiers.keys()) == {3, 8}
    assert tiers[3].revision_rate_pct == 0.0
    assert tiers[8].revision_rate_pct == 100.0

    md = render_retro_markdown(report)
    assert "### Velocity & Fibonacci Calibration" in md
    assert "11 pts" in md
    txt = render_retro_text(report)
    assert "Velocity: 11 pts" in txt
