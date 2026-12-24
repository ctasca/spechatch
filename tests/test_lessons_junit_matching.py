"""E-0010 / 000133: Automatic error_signature JUnit matching in spechatch test run & ingest."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.junit import JUnitCase, match_failed_cases_to_lessons, parse_junit_files
from spechatch.lessons import (
    collect_lessons,
    create_lesson,
    match_error_signature,
    retire_lesson,
)
from spechatch.mcp_server import SpechatchMCPToolset


def _init_repo(tmp_path: Path) -> Path:
    cfg = default_project_config("demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    spec_dir = tmp_path / "specs" / "000001-db-feature"
    spec_dir.mkdir(parents=True, exist_ok=True)
    (spec_dir / "specification.md").write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: DB Feature\n"
        "status: in_progress\n"
        "tests:\n"
        "  required: true\n"
        "  files:\n"
        "    - tests/test_db.py\n"
        "---\n# 000001\n",
        encoding="utf-8",
    )
    return tmp_path


def test_parse_junit_preserves_message_and_traceback_details(tmp_path: Path) -> None:
    """000133 (AC-1): JUnitCase captures both short message attr and full traceback body."""
    xml = tmp_path / "junit.xml"
    xml.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<testsuite tests="2" failures="1">\n'
        '  <testcase classname="tests.test_db" name="test_ok" />\n'
        '  <testcase classname="tests.test_db" name="test_mysql_index">\n'
        '    <failure message="OperationalError: migration failed">'
        "Traceback:\npymysql.err.OperationalError: (1071, 'Specified key was too long; max key length is 3072 bytes')"
        "</failure>\n"
        "  </testcase>\n"
        "</testsuite>\n",
        encoding="utf-8",
    )
    cases = parse_junit_files([xml])
    assert len(cases) == 2
    failed = cases[1]
    assert failed.status == "failed"
    assert failed.message == "OperationalError: migration failed"
    assert failed.details is not None
    assert "Specified key was too long" in failed.details
    assert "Specified key was too long" in failed.failure_text


def test_match_error_signature_and_active_severity_ordering(tmp_path: Path) -> None:
    """000133 (AC-2): Substring & regex matching, invalid regex safety, active-only, severity order."""
    assert match_error_signature("specified key was too long", "Error: Specified Key Was Too Long")
    assert match_error_signature("re:key length is \\d+ bytes", "max key length is 3072 bytes")
    assert not match_error_signature("re:[unclosed", "anything")
    assert not match_error_signature("", "anything")

    _init_repo(tmp_path)
    cfg = default_project_config("demo")
    create_lesson(
        cfg,
        tmp_path,
        title="Medium substring match",
        severity="medium",
        error_signature="Specified key was too long",
    )
    create_lesson(
        cfg,
        tmp_path,
        title="Critical regex match",
        severity="critical",
        error_signature="re:max key length is \\d+ bytes",
    )
    create_lesson(
        cfg,
        tmp_path,
        title="Retired lesson should not match",
        severity="high",
        error_signature="Specified key was too long",
    )
    retire_lesson("LL-0003", cfg, tmp_path, reason="Obsolete")

    lessons, _ = collect_lessons(cfg, tmp_path, status="all")
    cases = [
        JUnitCase(
            classname="tests.test_db",
            name="test_pass",
            status="passed",
            message="Specified key was too long",
        ),
        JUnitCase(
            classname="tests.test_db",
            name="test_fail",
            status="failed",
            message="OperationalError",
            details="Specified key was too long; max key length is 3072 bytes",
        ),
    ]
    matches = match_failed_cases_to_lessons(cases, lessons)
    assert [m.lesson_id for m in matches] == ["LL-0002", "LL-0001"]
    assert matches[0].matched_tests == ["tests.test_db::test_fail"]


def test_cli_test_ingest_and_mcp_test_run_surface_matched_lessons(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """000133 (AC-3): CLI test ingest prints matched lessons; MCP test_run returns matched_lessons."""
    _init_repo(tmp_path)
    cfg = default_project_config("demo")
    create_lesson(
        cfg,
        tmp_path,
        title="MySQL utf8mb4 index key length limit",
        severity="high",
        source_spec="000001",
        error_signature="Specified key was too long",
    )
    create_lesson(
        cfg,
        tmp_path,
        title="Unattributed test flake signature",
        severity="medium",
        error_signature="re:Lock wait timeout exceeded",
    )

    xml = tmp_path / "junit.xml"
    xml.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<testsuite tests="2" failures="2">\n'
        '  <testcase classname="tests.test_db" name="test_mysql_index">\n'
        '    <failure message="OperationalError">Specified key was too long</failure>\n'
        "  </testcase>\n"
        '  <testcase classname="tests.test_other" name="test_unlinked">\n'
        '    <failure message="DBError">Lock wait timeout exceeded</failure>\n'
        "  </testcase>\n"
        "</testsuite>\n",
        encoding="utf-8",
    )

    rc = run_cli(["test", "ingest", "--junit", str(xml), "--local"], cwd=tmp_path)
    assert rc == 1
    out = capsys.readouterr().out
    assert "Matched Lesson LL-0001 [high]: MySQL utf8mb4 index key length limit" in out
    assert "Matched Lessons (failed tests):" in out
    assert "LL-0002 [medium]: Unattributed test flake signature" in out

    # MCP spechatch_test_run returns matched_lessons
    parsed_cases = parse_junit_files([xml])
    svc = SpechatchMCPToolset(cwd=tmp_path)
    with patch(
        "spechatch.mcp_server.run_configured_runners",
        return_value=(parsed_cases, [], True),
    ):
        res = svc.test_run(remote=False)

    assert res["passed"] is False
    assert [m["lesson_id"] for m in res["matched_lessons"]] == ["LL-0001", "LL-0002"]
