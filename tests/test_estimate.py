"""Tests for Fibonacci complexity estimation, ROADMAP Points, and spechatch-planning-poker skill (spec 000145)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.agents import SKILL_CATALOG, render_skill
from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.estimate import (
    EstimateError,
    build_calibration_anchors,
    clear_spec_estimate,
    estimate_spec_from_tasks,
    nearest_fibonacci,
    set_spec_estimate,
)
from spechatch.i18n import SUPPORTED_LOCALES
from spechatch.roadmap import render_roadmap
from spechatch.specs import FIBONACCI_DECK, discover_specs


def _init_project(tmp_path: Path, *, locale: str = "en-US") -> Path:
    cfg = default_project_config("demo", locale=locale)
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg),
        encoding="utf-8",
    )
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    return tmp_path


def _write_spec_dir(
    root: Path,
    spec_id: str,
    title: str,
    *,
    status: str = "draft",
    epic_id: str | None = None,
    estimate: int | None = None,
    version: str | None = None,
    tasks_md: str | None = None,
) -> Path:
    spec_dir = root / "specs" / f"{spec_id}-sample"
    spec_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "---",
        f"id: '{spec_id}'",
        "kind: spec",
        f"title: {title}",
        f"status: {status}",
    ]
    if epic_id:
        lines.append(f"epic_id: {epic_id}")
    if estimate is not None:
        lines.append(f"estimate: {estimate}")
    if version:
        lines.append(f"version: {version}")
    lines.extend(["---", f"# {spec_id} — {title}", ""])
    (spec_dir / "specification.md").write_text("\n".join(lines), encoding="utf-8")
    if tasks_md is not None:
        (spec_dir / "tasks.md").write_text(tasks_md, encoding="utf-8")
    return spec_dir


def _write_epic_dir(root: Path, epic_id: str, title: str) -> Path:
    epic_dir = root / "specs" / "epics" / f"{epic_id}-sample"
    epic_dir.mkdir(parents=True, exist_ok=True)
    (epic_dir / "EPIC.md").write_text(
        f"---\nid: {epic_id}\nkind: epic\ntitle: {title}\nstatus: in_progress\n---\n# {epic_id} — {title}\n",
        encoding="utf-8",
    )
    return epic_dir


def test_fibonacci_frontmatter_validation_accepts_deck_and_rejects_invalid(
    tmp_path: Path,
) -> None:
    """AC-1: Valid Fibonacci cards parse onto SpecRecord.estimate; non-Fibonacci values fail validation."""
    root = _init_project(tmp_path)
    cfg = default_project_config("demo")

    for idx, card in enumerate(FIBONACCI_DECK, start=1):
        _write_spec_dir(root, f"{idx:06d}", f"Card {card}", estimate=card)

    specs, errors = discover_specs(cfg, root)
    assert errors == []
    assert {s.estimate for s in specs} == set(FIBONACCI_DECK)

    # Non-Fibonacci estimate (4) produces a validation error
    _write_spec_dir(root, "000099", "Invalid Card", estimate=4)
    _, errs_invalid = discover_specs(cfg, root)
    assert len(errs_invalid) == 1
    assert "Fibonacci" in errs_invalid[0]


def test_estimate_from_tasks_rollup_and_nearest_fibonacci(tmp_path: Path) -> None:
    """AC-2: `--from-tasks` sums `[N]` markers in tasks.md and rounds up to nearest Fibonacci card."""
    root = _init_project(tmp_path)
    cfg = default_project_config("demo")
    _write_spec_dir(
        root,
        "000001",
        "Task Rollup Spec",
        tasks_md=(
            "# 000001 — Atomic Tasks\n\n"
            "- [ ] **T1 — Schema** [2]\n"
            "- [x] **T2 — Engine** [3]\n"
            "- [ ] **T3 — Tests** [2]\n"
        ),
    )

    assert nearest_fibonacci(7) == 8
    assert nearest_fibonacci(5) == 5
    assert nearest_fibonacci(30) == 21

    res = estimate_spec_from_tasks(cfg, root, "000001")
    assert res.raw_task_sum == 7
    assert res.estimate == 8
    assert not res.split_recommended

    specs, errors = discover_specs(cfg, root)
    assert errors == []
    assert specs[0].estimate == 8
    assert specs[0].task_points_total == 7

    # Spec with no task tags raises EstimateError
    _write_spec_dir(root, "000002", "No Tags", tasks_md="- [ ] **T1 — Plain task**\n")
    with pytest.raises(EstimateError, match="No task point markers"):
        estimate_spec_from_tasks(cfg, root, "000002")


def test_split_warning_on_high_estimate_and_cli_flows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-3: Setting 13 or 21 succeeds and prints a split recommendation warning; clear removes it."""
    root = _init_project(tmp_path)
    _write_spec_dir(root, "000010", "Large Spec")

    rc = run_cli(["estimate", "000010", "13"], cwd=root)
    assert rc == 0
    out = capsys.readouterr().out
    assert "13 pts" in out
    assert "splitting" in out.lower()

    # Invalid card fails cleanly on stderr
    rc_bad = run_cli(["estimate", "000010", "6"], cwd=root)
    assert rc_bad == 1
    assert "Allowed deck" in capsys.readouterr().err

    # Clear removes estimate
    rc_clear = run_cli(["estimate", "clear", "000010"], cwd=root)
    assert rc_clear == 0
    assert "Cleared estimate" in capsys.readouterr().out

    cfg = default_project_config("demo")
    specs, _ = discover_specs(cfg, root)
    assert specs[0].estimate is None


def test_roadmap_points_column_is_conditional_and_rolls_up_epics(tmp_path: Path) -> None:
    """AC-4: ROADMAP.md omits Points when zero specs are estimated and shows Points + Epic roll-up once estimated."""
    root = _init_project(tmp_path)
    cfg = default_project_config("demo")
    _write_epic_dir(root, "E-0001", "Estimation Epic")
    _write_spec_dir(root, "000001", "Child One", epic_id="E-0001")
    _write_spec_dir(root, "000002", "Child Two", epic_id="E-0001")

    specs_before, _ = discover_specs(cfg, root)
    md_before = render_roadmap(cfg, specs_before, root)
    assert "| Points |" not in md_before

    set_spec_estimate(cfg, root, "000001", 3)
    set_spec_estimate(cfg, root, "000002", 5)

    specs_after, _ = discover_specs(cfg, root)
    md_after = render_roadmap(cfg, specs_after, root)
    assert "| Points |" in md_after
    assert "| `E-0001` |" in md_after
    assert "| `8` |" in md_after  # Epic roll-up: 3 + 5 = 8
    assert "| `3` |" in md_after
    assert "| `5` |" in md_after

    clear_spec_estimate(cfg, root, "000001")
    clear_spec_estimate(cfg, root, "000002")
    specs_cleared, _ = discover_specs(cfg, root)
    md_cleared = render_roadmap(cfg, specs_cleared, root)
    assert "| Points |" not in md_cleared


def test_calibration_anchors_offline_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-5: `spechatch estimate calibrate --json` returns shipped anchors grouped by Fibonacci card."""
    root = _init_project(tmp_path)
    cfg = default_project_config("demo")

    empty_report = build_calibration_anchors(cfg, root)
    assert empty_report.total_estimated_done == 0
    assert empty_report.anchors_by_card == {}

    _write_spec_dir(root, "000001", "Tiny Fix", status="done", estimate=1, version="0.1.0")
    _write_spec_dir(root, "000002", "Medium Feature", status="done", estimate=5, version="0.2.0")
    _write_spec_dir(root, "000003", "Draft Ignored", status="draft", estimate=8)

    rc = run_cli(["estimate", "calibrate", "--json"], cwd=root)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total_estimated_done"] == 2
    assert set(payload["anchors_by_card"].keys()) == {"1", "5"}
    assert payload["anchors_by_card"]["1"][0]["id"] == "000001"
    assert payload["anchors_by_card"]["5"][0]["id"] == "000002"


@pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
def test_planning_poker_methodology_skill_renders_all_locales(locale: str) -> None:
    """AC-6: `spechatch-planning-poker` is a methodology skill rendering cleanly in all 5 locales."""
    entries = {e.name: e for e in SKILL_CATALOG}
    assert "spechatch-planning-poker" in entries
    assert entries["spechatch-planning-poker"].tier == "methodology"

    cfg = default_project_config("demo", locale=locale)
    rendered = render_skill("spechatch-planning-poker", cfg, locale=locale)
    assert "name: spechatch-planning-poker" in rendered
    assert "spechatch estimate" in rendered
    assert "<!-- managed-by: spechatch -->" in rendered


def test_local_board_payload_includes_spec_estimates_and_epic_rollup(tmp_path: Path) -> None:
    """Spec 000146 (AC-2): Local Spec Board payload exposes spec estimate & summed epic_points_total."""
    from spechatch.board_local import build_local_board_data

    root = _init_project(tmp_path)
    cfg = default_project_config("demo")
    _write_epic_dir(root, "E-0001", "Board Points Epic")
    _write_spec_dir(root, "000001", "First Child", epic_id="E-0001", estimate=3)
    _write_spec_dir(root, "000002", "Second Child", epic_id="E-0001", estimate=8)
    _write_spec_dir(root, "000003", "Unestimated Spec")

    data = build_local_board_data(cfg, root)
    by_id = {node["id"]: node for node in data["nodes"]}
    assert by_id["000001"]["estimate"] == 3
    assert by_id["000002"]["estimate"] == 8
    assert by_id["000003"]["estimate"] is None
    assert by_id["E-0001"]["epic_points_total"] == 11
