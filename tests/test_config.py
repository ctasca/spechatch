from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.config import (
    ConfigError,
    default_project_config,
    load_project_config,
    render_project_config_yaml,
)


def test_default_config_roundtrip(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    assert cfg.project == "demo"
    assert cfg.mode == "strict"
    assert "bugfix" in cfg.paths.kinds
    assert "hotfix" in cfg.paths.kinds
    assert "bugfix" in cfg.tests.required
    assert "hotfix" in cfg.tests.required
    assert cfg.statuses.definitions["done"].category == "complete"
    assert cfg.statuses.definitions["done"].requires_test is True
    assert cfg.statuses.definitions["done"].requires_human_approval is True
    assert cfg.statuses.definitions["clarified"].requires_no_ambiguity is True

    yaml_text = render_project_config_yaml(cfg)
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text(yaml_text, encoding="utf-8")

    loaded = load_project_config(config_file)
    assert loaded == cfg


def test_minimal_yaml_fills_defaults(tmp_path: Path) -> None:
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text("schema_version: 1\nproject: minimal\n", encoding="utf-8")

    loaded = load_project_config(config_file)
    assert loaded.project == "minimal"
    assert loaded.paths.constitution_file == "specs/constitution.md"
    assert loaded.agents.rule_packs == ["spechatch-core"]


def test_missing_config_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_project_config(tmp_path / "missing.yml")


def test_malformed_yaml_raises_config_error(tmp_path: Path) -> None:
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text("project: [unclosed\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="Invalid YAML"):
        load_project_config(config_file)


def test_unknown_counter_reference_raises_config_error(tmp_path: Path) -> None:
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text(
        """
schema_version: 1
project: bad-counters
counters:
  spec:
    counter: nonexistent
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="unknown counter"):
        load_project_config(config_file)


def test_invalid_status_category_raises_config_error(tmp_path: Path) -> None:
    config_file = tmp_path / "spechatch.project.yml"
    config_file.write_text(
        """
schema_version: 1
project: bad-status
statuses:
  default: draft
  definitions:
    draft:
      category: invalid_category
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="Invalid configuration"):
        load_project_config(config_file)


def test_default_brainstorm_and_nice_to_have_counter_prefixes() -> None:
    cfg = default_project_config("demo")
    assert cfg.counters["brainstorm"].prefix == "BS-"
    assert cfg.counters["brainstorm"].pad == 4
    assert cfg.counters["nice-to-have"].prefix == "NTH-"
    assert cfg.counters["nice-to-have"].pad == 4


def test_builtin_wont_fix_status_and_closed_reason_across_reports_and_search(
    tmp_path: Path,
) -> None:
    """000109 (AC-1, AC-2, AC-4): wont_fix is a built-in closed status and closed_reason propagates."""
    from spechatch.ci_init import _select_touched_specs
    from spechatch.cli import run_cli
    from spechatch.epic_local import compute_local_epic_progress
    from spechatch.roadmap_summary import build_roadmap_summary, render_summary_markdown
    from spechatch.search import search_repository
    from spechatch.specs import discover_specs
    from spechatch.understand import render_understanding_report, understand_spec
    from spechatch.verify import verify_repository

    # AC-1: Built-in default definition
    cfg = default_project_config("wontfixdemo")
    assert "wont_fix" in cfg.statuses.definitions
    wf = cfg.statuses.definitions["wont_fix"]
    assert wf.category == "closed"
    assert wf.requires_test is False
    assert wf.requires_no_ambiguity is False
    assert wf.requires_human_approval is False

    # AC-2 & AC-4: End-to-end local spec with status=wont_fix + closed_reason
    assert run_cli(["init", "--project", "wontfixdemo"], cwd=tmp_path) == 0
    assert run_cli(["new", "epic", "Core Platform"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Python Only Hook", "--epic", "E-0001"], cwd=tmp_path) == 0
    spec_file = next((tmp_path / "specs").glob("000001-*/specification.md"))
    spec_file.write_text(
        """---
id: '000001'
kind: spec
title: Python Only Hook
status: wont_fix
epic_id: E-0001
closed_reason: Keep SpecHatch strictly language-agnostic; Python-only hooks are out of vision.
created: 2026-12-19 10:00
updated: 2026-12-19 10:00
tests:
  required: true
---

# 000001 — Python Only Hook

## 1. Intent & Problem
Example rejected idea.
""",
        encoding="utf-8",
    )

    loaded_cfg = load_project_config(tmp_path / "spechatch.project.yml")
    specs, errors = discover_specs(loaded_cfg, tmp_path)
    assert errors == []
    spec_rec = next(s for s in specs if s.id == "000001")
    assert spec_rec.status == "wont_fix"
    assert (
        spec_rec.closed_reason
        == "Keep SpecHatch strictly language-agnostic; Python-only hooks are out of vision."
    )

    # Verification passes without requiring tests on closed wont_fix spec
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    verify_res = verify_repository(loaded_cfg, tmp_path)
    assert verify_res.passed is True

    # Excluded from open/active PR summary & counted as closed in epic roll-up
    assert all(s.id != "000001" for s in _select_touched_specs(specs, tmp_path, []))
    epic_prog, ready = compute_local_epic_progress(loaded_cfg, tmp_path, "E-0001")
    assert epic_prog["closed"] == 1
    assert epic_prog["open"] == 0
    assert ready == []

    # Understand, roadmap summarize, and search all surface closed_reason
    under = understand_spec(loaded_cfg, tmp_path, "000001", include_git=False)
    assert under.closed_reason == spec_rec.closed_reason
    rendered_under = render_understanding_report(under, audience="non-technical", fmt="text")
    assert "Closed reason: Keep SpecHatch strictly language-agnostic" in rendered_under

    summary = build_roadmap_summary(loaded_cfg, tmp_path)
    assert summary.metrics.closed == 1
    assert summary.other[0].closed_reason == spec_rec.closed_reason
    md_summary = render_summary_markdown(summary)
    assert "Keep SpecHatch strictly language-agnostic" in md_summary

    search_res = search_repository(loaded_cfg, tmp_path, "language-agnostic")
    assert any(h.id == "000001" for h in search_res.results)
