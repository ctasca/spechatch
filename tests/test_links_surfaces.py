"""Integration tests for external spec links across roadmap, summarize, understand, search, changelog, attest & MCP (Spec 000115)."""

from __future__ import annotations

from pathlib import Path

from spechatch.attest import build_truth_bundle
from spechatch.changelog import build_changelog, render_changelog_markdown
from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.roadmap_summary import (
    build_roadmap_summary,
    render_summary_markdown,
    render_summary_text,
)
from spechatch.search import search_repository
from spechatch.understand import render_understanding_report, understand_spec


def _seed_linked_project(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "acme"], cwd=tmp_path) == 0
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests" / "test_oauth.py").write_text(
        "def test_oauth():\n    assert 1 + 1 == 2\n", encoding="utf-8"
    )
    spec_dir = tmp_path / "specs" / "000001-oauth"
    spec_dir.mkdir(parents=True, exist_ok=True)
    (spec_dir / "specification.md").write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: OAuth Login\n"
        "status: done\n"
        "version: '0.2.0'\n"
        "tests:\n"
        "  required: true\n"
        "  paths:\n"
        "    - tests/test_oauth.py\n"
        "---\n\n"
        "# 000001 — OAuth Login\n\n"
        "## 1. Intent\n\nAdd OAuth login.\n\n"
        "## 3. Acceptance Criteria\n\n"
        "- [x] **AC-1:** **GIVEN** user, **WHEN** login, **THEN** authenticated.\n",
        encoding="utf-8",
    )
    (spec_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")

    assert (
        run_cli(
            [
                "link",
                "add",
                "000001",
                "https://acme.atlassian.net/browse/PROJ-42",
                "--relation",
                "implements",
                "--title",
                "Implement OAuth",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    assert (
        run_cli(
            ["link", "add", "000001", "https://github.com/acme/app/pull/77"],
            cwd=tmp_path,
        )
        == 0
    )
    assert run_cli(["roadmap", "sync", "--local"], cwd=tmp_path) == 0


def test_links_surfaced_across_all_local_surfaces_and_mcp_context(tmp_path: Path) -> None:
    _seed_linked_project(tmp_path)
    cfg = load_project_config(tmp_path / "spechatch.project.yml")

    # 1. ROADMAP.md includes clickable links
    roadmap_md = (tmp_path / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "[PROJ-42](https://acme.atlassian.net/browse/PROJ-42)" in roadmap_md
    assert "[#77](https://github.com/acme/app/pull/77)" in roadmap_md

    # 2. roadmap summarize (markdown & text)
    summary = build_roadmap_summary(cfg, tmp_path, audience="engineering")
    md_summary = render_summary_markdown(summary)
    txt_summary = render_summary_text(summary)
    assert "[PROJ-42](https://acme.atlassian.net/browse/PROJ-42)" in md_summary
    assert "PROJ-42" in txt_summary

    # 3. understand (technical & non-technical)
    tech_rep = understand_spec(cfg, tmp_path, "000001", include_git=False)
    tech_md = render_understanding_report(tech_rep, audience="technical", fmt="markdown")
    non_tech_md = render_understanding_report(tech_rep, audience="non-technical", fmt="markdown")
    assert "External Links" in tech_md
    assert "[PROJ-42](https://acme.atlassian.net/browse/PROJ-42)" in tech_md
    assert "External Links" in non_tech_md
    assert "Implement OAuth" in non_tech_md

    # 4. search locates spec by Jira ref PROJ-42
    search_res = search_repository(cfg, tmp_path, "PROJ-42")
    assert search_res.total_matches >= 1
    assert search_res.results[0].id == "000001"

    # 5. changelog appends clickable external refs
    cl_rep = build_changelog(cfg, tmp_path)
    cl_md = render_changelog_markdown(cl_rep)
    assert "[PROJ-42](https://acme.atlassian.net/browse/PROJ-42)" in cl_md
    assert "[#77](https://github.com/acme/app/pull/77)" in cl_md

    # 6. attest includes provider:ref links
    bundle = build_truth_bundle(cfg, tmp_path)
    assert bundle.specs.records[0].links == ["jira:PROJ-42", "github:#77"]

    # 7. MCP spechatch_context(spec_id="000001") exposes links
    svc = SpechatchMCPToolset(cwd=tmp_path)
    ctx = svc.context(spec_id="000001", remote=False)
    assert "spec" in ctx
    assert len(ctx["spec"]["links"]) == 2
    assert ctx["spec"]["links"][0]["ref"] == "PROJ-42"
