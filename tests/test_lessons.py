"""E-0010 / 000132: Tests for Git-first Lessons Learned Memory (LL-*)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.agents import render_skill
from spechatch.board_local import build_local_board_data, compute_local_board_fingerprint
from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.constitution import render_constitution_markdown
from spechatch.i18n import SUPPORTED_LOCALES
from spechatch.lessons import (
    collect_lessons,
    create_lesson,
    find_dead_lesson_scopes,
    match_lessons_for_files,
)
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.roadmap import render_roadmap
from spechatch.search import search_repository
from spechatch.specs import discover_specs
from spechatch.templates import LessonTemplateContext, render_lesson_document
from spechatch.verify import verify_repository


def _init_repo(tmp_path: Path) -> Path:
    cfg = default_project_config("demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    (tmp_path / "src" / "demo").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "demo" / "db.py").write_text("x = 1\n", encoding="utf-8")
    return tmp_path


def test_lessons_cli_add_list_show_retire_and_validation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """000132 (AC-1): CLI add, list, show, retire lifecycle & invalid regex rejection."""
    _init_repo(tmp_path)

    # Empty repo returns 0 cleanly
    assert run_cli(["lessons", "list", "--json"], cwd=tmp_path) == 0
    empty_payload = json.loads(capsys.readouterr().out)
    assert empty_payload["lessons"] == []

    # Add lesson
    rc = run_cli(
        [
            "lessons",
            "add",
            "--title",
            "MySQL utf8mb4 unique index key length limit",
            "--severity",
            "high",
            "--source-spec",
            "000127",
            "--scope",
            "src/demo/**",
            "--tag",
            "mysql",
            "--error-signature",
            "re:Specified key was too long",
            "--what-happened",
            "Migration failed on MySQL 8.4.",
            "--root-cause",
            "utf8mb4 uses 4 bytes per char.",
            "--prevention",
            "Keep indexed varchar columns <= 191 chars.",
            "--verification",
            "Run Multi-DB Concurrency suite.",
            "--json",
        ],
        cwd=tmp_path,
    )
    assert rc == 0
    created = json.loads(capsys.readouterr().out)
    assert created["id"] == "LL-0001"
    assert created["status"] == "active"
    assert created["severity"] == "high"
    assert created["source_spec"] == "000127"
    assert (tmp_path / created["file_path"]).is_file()

    # Invalid regex error_signature rejected early
    rc_bad = run_cli(
        [
            "lessons",
            "add",
            "--title",
            "Bad regex lesson",
            "--error-signature",
            "re:[unclosed",
        ],
        cwd=tmp_path,
    )
    assert rc_bad == 1
    assert "Invalid regex" in capsys.readouterr().err

    # List filtered by path & tag
    assert (
        run_cli(
            ["lessons", "list", "--path", "src/demo/db.py", "--tag", "mysql", "--json"],
            cwd=tmp_path,
        )
        == 0
    )
    listed = json.loads(capsys.readouterr().out)
    assert [item["id"] for item in listed["lessons"]] == ["LL-0001"]

    # Show
    assert run_cli(["lessons", "show", "LL-0001", "--json"], cwd=tmp_path) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["id"] == "LL-0001"
    assert "Keep indexed varchar columns <= 191 chars." in shown["body"]

    # Retire
    assert (
        run_cli(
            ["lessons", "retire", "LL-0001", "--reason", "Migrated to Postgres", "--json"],
            cwd=tmp_path,
        )
        == 0
    )
    retired = json.loads(capsys.readouterr().out)
    assert retired["status"] == "retired"
    assert "Migrated to Postgres" in retired["body"]


def test_lessons_promote_requires_confirmation_and_creates_rule_or_decision(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """000132 (AC-2): promote refuses without --yes in non-interactive mode and succeeds with --yes."""
    _init_repo(tmp_path)
    cfg = default_project_config("demo")
    create_lesson(
        cfg,
        tmp_path,
        title="Publish SSE strictly after DB commit",
        severity="critical",
        source_spec="HF-0027",
        scope=["src/demo/**"],
        root_cause="SSE event fired before commit completed.",
        prevention="Call publish() only after session.commit().",
    )
    create_lesson(
        cfg,
        tmp_path,
        title="Use Alembic prefix-safe table names",
        severity="high",
        source_spec="000127",
        scope=["src/demo/**"],
        root_cause="Shared DB tables collided.",
        prevention="Always prefix tables via SPECHATCH_TABLE_PREFIX.",
    )

    # Non-interactive without --yes must refuse
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert run_cli(["lessons", "promote", "LL-0001", "--to", "rule"], cwd=tmp_path) == 1
    assert "confirmation" in capsys.readouterr().err.lower()
    assert not (tmp_path / ".agents" / "rules").exists()

    # With --yes -> writes .agents/rules/lesson-*.md and marks promoted
    assert (
        run_cli(["lessons", "promote", "LL-0001", "--to", "rule", "--yes", "--json"], cwd=tmp_path)
        == 0
    )
    promoted_rule = json.loads(capsys.readouterr().out)
    assert promoted_rule["status"] == "promoted"
    assert promoted_rule["promoted_to"].startswith(".agents/rules/lesson-")
    rule_file = tmp_path / promoted_rule["promoted_to"]
    assert rule_file.is_file()
    assert "promoted-from: LL-0001" in rule_file.read_text(encoding="utf-8")

    # Promote LL-0002 to decision with --yes
    assert (
        run_cli(
            ["lessons", "promote", "LL-0002", "--to", "decision", "--yes", "--json"], cwd=tmp_path
        )
        == 0
    )
    promoted_dec = json.loads(capsys.readouterr().out)
    assert promoted_dec["status"] == "promoted"
    assert promoted_dec["promoted_to"].startswith("DEC-")
    assert (tmp_path / promoted_dec["target_path"]).is_file()


def test_lessons_surface_in_context_search_verify_and_roadmap(tmp_path: Path) -> None:
    """000132 (AC-3): context top-N, BM25 search, verify dead/active scope, and ROADMAP section."""
    _init_repo(tmp_path)
    cfg = default_project_config("demo")

    # Create 6 active lessons to verify top-5 bounding in spechatch_context
    for idx in range(6):
        create_lesson(
            cfg,
            tmp_path,
            title=f"DB guard {idx}",
            severity="critical" if idx == 5 else "medium",
            source_spec="000127",
            scope=["src/demo/**"],
            tags=["db"],
            prevention=f"Guardrail number {idx} for mysql repeatability.",
        )
    # Create 1 active lesson with dead scope glob
    create_lesson(
        cfg,
        tmp_path,
        title="Stale module gotcha",
        severity="low",
        scope=["src/nonexistent/**"],
    )

    # 1. MCP spechatch_context returns bounded top-5 active_lessons, prioritizing critical
    svc = SpechatchMCPToolset(cwd=tmp_path)
    ctx = svc.context(touched_files=["src/demo/db.py"], remote=False)
    assert len(ctx["active_lessons"]) == 5
    assert ctx["active_lessons"][0]["severity"] == "critical"
    assert ctx["active_lessons"][0]["matches_touched_files"] is True

    # 2. BM25 search with kind="lesson"
    search_resp = search_repository(cfg, tmp_path, "mysql repeatability", kinds=["lesson"])
    assert search_resp.total_matches >= 1
    assert all(hit.kind == "lesson" for hit in search_resp.results)

    # 3. Verify emits dead_lesson_scope and active_lesson_scope warnings
    report = verify_repository(cfg, tmp_path, changed_files=["src/demo/db.py"], check_roadmap=False)
    codes = {f.code for f in report.findings}
    assert "dead_lesson_scope" in codes
    assert "active_lesson_scope" in codes

    # 4. ROADMAP renders compact active Lessons Learned section
    specs, _ = discover_specs(cfg, tmp_path)
    roadmap_md = render_roadmap(cfg, specs, tmp_path)
    assert "## Lessons Learned (`LL-*`)" in roadmap_md
    assert "`LL-0001`" in roadmap_md

    # Direct helper checks
    lessons, errors = collect_lessons(cfg, tmp_path, status="active")
    assert not errors
    dead = find_dead_lesson_scopes(lessons, tmp_path)
    assert len(dead) == 1
    assert dead[0][1] == "src/nonexistent/**"
    ranked = match_lessons_for_files(lessons, ["src/demo/db.py"], limit=3)
    assert len(ranked) == 3


def test_lessons_in_local_board_and_five_locales(tmp_path: Path) -> None:
    """000132 (AC-4, AC-5): Local board lessons payload/fingerprint, UI tab, and 5-locale skills/templates."""
    _init_repo(tmp_path)
    cfg = default_project_config("demo")

    fp_before = compute_local_board_fingerprint(cfg, tmp_path)
    create_lesson(
        cfg,
        tmp_path,
        title="SSE commit order",
        severity="high",
        source_spec="HF-0027",
        scope=["src/demo/**"],
        tags=["sse"],
    )
    fp_after = compute_local_board_fingerprint(cfg, tmp_path)
    assert fp_after != fp_before

    board_data = build_local_board_data(cfg, tmp_path)
    assert len(board_data["lessons"]) == 1
    assert board_data["lessons"][0]["id"] == "LL-0001"
    assert board_data["lessons"][0]["severity"] == "high"

    # Shared board JS includes Lessons tab and renderer
    board_js = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "spechatch"
        / "incubator"
        / "static"
        / "board.js"
    ).read_text(encoding="utf-8")
    assert '["lessons", "Lessons", ICONS.lessons]' in board_js
    assert "function renderLessonsView(" in board_js

    # All 5 locales render lesson template, spechatch-lessons skill, and constitution Lessons Directory
    ctx = LessonTemplateContext(id="LL-0001", title="Test Lesson", scope=["src/**"])
    for loc in SUPPORTED_LOCALES:
        doc = render_lesson_document(cfg, tmp_path, ctx, locale=loc)
        assert "LL-0001" in doc
        assert "## 1." in doc and "## 4." in doc

        skill_md = render_skill("spechatch-lessons", cfg, locale=loc)
        assert "name: spechatch-lessons" in skill_md
        assert "specs/lessons" in skill_md

        const_md = render_constitution_markdown(cfg, cwd=tmp_path, locale=loc)
        assert "specs/lessons" in const_md
