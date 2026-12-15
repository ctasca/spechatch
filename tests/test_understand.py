"""Tests for `spechatch understand` and core `spechatch-understand` skill (spec 000092)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from spechatch.agents import SKILL_CATALOG, render_skill
from spechatch.cli import run_cli
from spechatch.config import AgentsConfig, default_project_config, render_project_config_yaml
from spechatch.understand import UnderstandingReport, render_understanding_report, understand_spec


def _init_git(repo: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "dev@example.com"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Dev User"],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _seed_project(tmp_path: Path, *, with_git: bool = True) -> Path:
    repo = tmp_path / "acme"
    repo.mkdir()
    if with_git:
        _init_git(repo)
    cfg = default_project_config("acme")
    (repo / "spechatch.project.yml").write_text(render_project_config_yaml(cfg), encoding="utf-8")
    (repo / "specs").mkdir(exist_ok=True)
    (repo / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    return repo


def test_understand_technical_and_non_technical_with_git_and_surfaces(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-1, AC-2, AC-4: Technical brief includes surfaces/commits/tests; non-technical is plain English."""
    repo = _seed_project(tmp_path, with_git=True)
    (repo / "src").mkdir()
    (repo / "src" / "billing.py").write_text(
        "from pydantic import BaseModel\n\nclass Invoice(BaseModel):\n    amount: int\n\ndef charge_card(amount: int) -> bool:\n    return amount > 0\n",
        encoding="utf-8",
    )
    (repo / "tests").mkdir()
    (repo / "tests" / "test_billing.py").write_text(
        "def test_charge_ok():\n    assert True\n\ndef test_charge_zero():\n    assert True\n",
        encoding="utf-8",
    )
    spec_dir = repo / "specs" / "000001-billing"
    spec_dir.mkdir(parents=True)
    (spec_dir / "specification.md").write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Billing Card Charges\n"
        "status: done\n"
        "version: 1.0.0\n"
        "files:\n"
        "  - src/billing.py\n"
        "contracts:\n"
        "  - charge_card\n"
        "tests:\n"
        "  required: true\n"
        "  paths:\n"
        "    - tests/test_billing.py\n"
        "---\n\n"
        "# 000001 — Billing Card Charges\n\n"
        "## 1. Intent & Problem\n\n"
        "Allow customers to pay invoices securely by card.\n\n"
        "## 3. Acceptance Criteria\n\n"
        "- [x] **AC-1:** **GIVEN** a valid invoice, **WHEN** the user submits payment, "
        "**THEN** the card is charged and a receipt is returned.\n",
        encoding="utf-8",
    )
    (spec_dir / "plan.md").write_text(
        "# Plan\n\n- Implement `Invoice` model and `charge_card()` helper.\n",
        encoding="utf-8",
    )
    (spec_dir / "tasks.md").write_text("- [x] T-1: Build billing module\n", encoding="utf-8")

    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat(billing): add card charging (spec 000001, v1.0.0)"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    # AC-1: Technical mode
    rc_tech = run_cli(["understand", "000001"], cwd=repo)
    assert rc_tech == 0
    out_tech = capsys.readouterr().out
    assert "000001 (spec) — Billing Card Charges" in out_tech
    assert "src/billing.py" in out_tech
    assert "Invoice" in out_tech
    assert "tests/test_billing.py (2 test(s))" in out_tech
    assert "feat(billing): add card charging (spec 000001, v1.0.0)" in out_tech

    # AC-2: Non-technical mode (plain English, no file paths / diff stats / code symbols)
    rc_nontech = run_cli(["understand", "000001", "--audience", "non-technical"], cwd=repo)
    assert rc_nontech == 0
    out_nontech = capsys.readouterr().out
    assert "Allow customers to pay invoices securely by card." in out_nontech
    assert "The card is charged and a receipt is returned." in out_nontech
    assert "1/1 acceptance criteria verified" in out_nontech
    assert "src/billing.py" not in out_nontech
    assert "Git Commits" not in out_nontech

    # AC-4: JSON & Markdown formats
    rc_json = run_cli(["understand", "000001", "--format", "json"], cwd=repo)
    assert rc_json == 0
    parsed = UnderstandingReport.model_validate_json(capsys.readouterr().out)
    assert parsed.id == "000001"
    assert len(parsed.commits) == 1
    assert parsed.tests[0].test_count == 2

    md = render_understanding_report(parsed, audience="technical", fmt="markdown")
    assert md.startswith("# 000001 (spec)")
    assert "## Code Footprint" in md


def test_understand_epic_rolls_up_child_specs(tmp_path: Path) -> None:
    """AC-3: Understanding an Epic aggregates child specs, ACs, files, and tests."""
    repo = _seed_project(tmp_path, with_git=False)
    (repo / "specs" / "epics").mkdir(parents=True)
    (repo / "specs" / "epics" / "E-0001-payments.md").write_text(
        "---\nid: E-0001\nkind: epic\ntitle: Payments Platform\nstatus: done\nversion: 1.2.0\n---\n\n"
        "# E-0001 — Payments Platform\n\n## 1. Intent & Problem\n\nLaunch end-to-end payments.\n",
        encoding="utf-8",
    )
    for sid, title, fname in (
        ("000001", "Card Intake", "src/intake.py"),
        ("000002", "Settlement", "src/settle.py"),
    ):
        sdir = repo / "specs" / f"{sid}-item"
        sdir.mkdir(parents=True)
        (sdir / "specification.md").write_text(
            f"---\nid: '{sid}'\nkind: spec\ntitle: {title}\nstatus: done\nepic_id: E-0001\n"
            f"files:\n  - {fname}\n---\n\n# {sid}\n\n## 1. Intent & Problem\n\nDeliver {title}.\n\n"
            f"## 3. Acceptance Criteria\n\n- [x] **AC-1:** **GIVEN** input, **WHEN** run, **THEN** {title} succeeds.\n",
            encoding="utf-8",
        )

    cfg = default_project_config("acme")
    report = understand_spec(cfg, repo, "E-0001", include_git=False)
    assert report.kind == "epic"
    assert len(report.children) == 2
    assert {c.id for c in report.children} == {"000001", "000002"}
    assert len(report.acceptance_criteria) == 2
    assert report.files == ["src/intake.py", "src/settle.py"]


def test_understand_unknown_id_and_non_git_fallback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-5: Unknown ID returns exit 1; non-Git directory & --no-git exit 0 with commits=[]."""
    repo = _seed_project(tmp_path, with_git=False)
    rc_missing = run_cli(["understand", "999999"], cwd=repo)
    assert rc_missing == 1
    assert "not found" in capsys.readouterr().err

    bug_dir = repo / "specs" / "bugfixes"
    bug_dir.mkdir(parents=True)
    (bug_dir / "BUG-0001-fix.md").write_text(
        "---\nid: BUG-0001\nkind: bugfix\ntitle: Fix Crash\nstatus: done\n---\n\n"
        "# BUG-0001\n\n## 1. Bug Summary\n\nPrevents null crash.\n",
        encoding="utf-8",
    )
    rc_ok = run_cli(["understand", "BUG-0001", "--no-git", "--format", "json"], cwd=repo)
    assert rc_ok == 0
    parsed = UnderstandingReport.model_validate_json(capsys.readouterr().out)
    assert parsed.commits == []


def test_core_spechatch_understand_skill_synced_across_all_locales(tmp_path: Path) -> None:
    """AC-6: spechatch-understand is a core skill included in defaults and localized in all 5 locales."""
    entry = next((e for e in SKILL_CATALOG if e.name == "spechatch-understand"), None)
    assert entry is not None
    assert entry.tier == "core"
    assert "spechatch-understand" in AgentsConfig().skills

    repo = _seed_project(tmp_path, with_git=False)
    cfg = default_project_config("acme")
    assert run_cli(["agents", "sync"], cwd=repo) == 0
    skill_path = repo / ".agents" / "skills" / "spechatch-understand" / "SKILL.md"
    assert skill_path.is_file()
    assert "spechatch understand <ID> --format json" in skill_path.read_text(encoding="utf-8")

    for loc in ("en-US", "it-IT", "es-ES", "fr-FR", "de-DE"):
        rendered = render_skill("spechatch-understand", cfg, locale=loc)
        assert "name: spechatch-understand" in rendered
        assert "spechatch understand <ID> --format json" in rendered


def test_mcp_server_remains_at_11_tools(tmp_path: Path) -> None:
    """AC-7 + 000094: Adding spechatch understand CLI does not expand the 11-tool MCP surface."""
    pytest.importorskip("mcp")
    from spechatch.mcp_server import create_mcp_server

    server = create_mcp_server(tmp_path)
    tools = server._tool_manager.list_tools()  # type: ignore[attr-defined]
    assert len(tools) == 11


def test_understand_has_shell_autocompletion_for_spec_ids() -> None:
    """Shell completion scripts (zsh, bash, fish, powershell) complete spec IDs for `understand`."""
    from spechatch.cli import build_parser
    from spechatch.completion import render_completion_script

    parser = build_parser()
    zsh_script = render_completion_script(parser, "zsh")
    assert "understand)" in zsh_script
    assert "'1:spec_id:_spechatch_spec_ids'" in zsh_script

    bash_script = render_completion_script(parser, "bash")
    assert "understand)" in bash_script

    fish_script = render_completion_script(parser, "fish")
    assert "__fish_seen_subcommand_from understand" in fish_script
    assert "__spechatch_spec_ids" in fish_script

    ps_script = render_completion_script(parser, "powershell")
    assert "'understand'" in ps_script
