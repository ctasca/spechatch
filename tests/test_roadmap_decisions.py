"""Tests for Spec 000075 — ROADMAP.md Architectural Decisions Ledger & roadmap summarize."""

from __future__ import annotations

import json
from pathlib import Path

from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.roadmap import diff_roadmap, render_roadmap
from spechatch.roadmap_summary import build_roadmap_summary, render_roadmap_summary
from spechatch.specs import discover_specs


def _bootstrap_repo(tmp_path: Path) -> Path:
    assert run_cli(["init", "--project", "demo-rm-dec"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Auth Service"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Payments Engine"], cwd=tmp_path) == 0
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    return tmp_path


def test_roadmap_omits_decisions_section_when_zero_decisions(tmp_path: Path) -> None:
    """AC-2: ROADMAP.md omits Architectural Decisions when a repo has 0 decisions."""
    _bootstrap_repo(tmp_path)
    roadmap_text = (tmp_path / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "## Architectural Decisions" not in roadmap_text
    assert "<details>" not in roadmap_text


def test_roadmap_renders_active_table_retired_details_and_all_5_locales(tmp_path: Path) -> None:
    """AC-1 & AC-3: Active table, clickable links, collapsible retired block, drift, and 5 locales."""
    _bootstrap_repo(tmp_path)

    # Create 3 decisions: DEC-0001 (will supersede), DEC-0002 (active), DEC-0003 (deprecated)
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "In-memory cache",
                "--rejected",
                "Redis",
                "--reason",
                "Zero external deps",
                "--scope",
                "src/cache.py",
                "--specs",
                "000001",
                "--version",
                "0.68.0",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "SQLite WAL cache",
                "--rejected",
                "In-memory cache",
                "--reason",
                "Survive restarts",
                "--scope",
                "src/cache.py",
                "--scope",
                "src/store.py",
                "--scope",
                "tests/test_cache.py",
                "--specs",
                "000001,000002",
                "--version",
                "0.69.0",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "XML webhooks",
                "--reason",
                "Legacy integration",
                "--version",
                "0.67.0",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    assert run_cli(["decisions", "supersede", "DEC-0001", "--by", "DEC-0002"], cwd=tmp_path) == 0
    assert run_cli(["decisions", "deprecate", "DEC-0003"], cwd=tmp_path) == 0

    # Roadmap drift detected before sync
    config = load_project_config(tmp_path / "spechatch.project.yml")
    has_drift, _ = diff_roadmap(config, tmp_path)
    assert has_drift is True

    # Sync ROADMAP.md
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    roadmap_text = (tmp_path / "specs" / "ROADMAP.md").read_text(encoding="utf-8")

    # Active table has DEC-0002 with clickable link, version, specs, and truncated 3rd scope
    assert "## Architectural Decisions" in roadmap_text
    assert "[`DEC-0002`](decisions/DEC-0002-sqlite-wal-cache.md)" in roadmap_text
    assert "`v0.69.0`" in roadmap_text
    assert "`000001`, `000002`" in roadmap_text
    assert "… (+1)" in roadmap_text

    # Retired block has DEC-0001 (superseded -> DEC-0002) and DEC-0003 (deprecated) inside <details>
    assert "<details>" in roadmap_text
    assert "<summary>Superseded / Deprecated Decisions (2)</summary>" in roadmap_text
    assert "`superseded → DEC-0002`" in roadmap_text
    assert "[`DEC-0003`](decisions/DEC-0003-xml-webhooks.md)" in roadmap_text

    # Localized rendering across all 5 locales
    specs, _ = discover_specs(config, tmp_path)
    expected_headings = {
        "en-US": "## Architectural Decisions",
        "es-ES": "## Decisiones Arquitectónicas",
        "it-IT": "## Decisioni Architetturali",
        "fr-FR": "## Décisions d'Architecture",
        "de-DE": "## Architekturentscheidungen",
    }
    for loc, heading in expected_headings.items():
        rendered = render_roadmap(config, specs, tmp_path, locale=loc)
        assert heading in rendered


def test_roadmap_summarize_includes_in_window_decisions(tmp_path: Path) -> None:
    """AC-4: roadmap summarize includes architectural decisions in markdown, html, json, and text."""
    _bootstrap_repo(tmp_path)
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "Use pydantic-settings",
                "--rejected",
                "os.getenv",
                "--reason",
                "Typed validation",
                "--specs",
                "000001",
                "--version",
                "0.70.0",
            ],
            cwd=tmp_path,
        )
        == 0
    )

    config = load_project_config(tmp_path / "spechatch.project.yml")
    report = build_roadmap_summary(config, tmp_path, audience="engineering")
    assert len(report.decisions) == 1
    assert report.decisions[0].id == "DEC-0001"

    md = render_roadmap_summary(report, "markdown")
    assert "## Architectural Decisions" in md
    assert "Use pydantic-settings" in md

    html_out = render_roadmap_summary(report, "html")
    assert "<h2>Architectural Decisions</h2>" in html_out
    assert "Use pydantic-settings" in html_out

    txt = render_roadmap_summary(report, "text")
    assert "ARCHITECTURAL DECISIONS" in txt
    assert "DEC-0001" in txt

    parsed = json.loads(render_roadmap_summary(report, "json"))
    assert [d["id"] for d in parsed["decisions"]] == ["DEC-0001"]


def test_roadmap_decision_row_does_not_double_prefix_v_version(tmp_path: Path) -> None:
    """HF-0026 (AC-1): Decision version already starting with 'v' renders as `v0.90.0`, never `vv0.90.0`."""
    assert run_cli(["init", "--project", "decver"], cwd=tmp_path) == 0
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "Use WAL",
                "--reason",
                "Concurrency",
                "--version",
                "v0.90.0",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    rm = (tmp_path / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "`v0.90.0`" in rm
    assert "`vv0.90.0`" not in rm
