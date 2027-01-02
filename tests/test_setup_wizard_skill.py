"""Tests for spechatch-setup-wizard skill and global user skill installation (000158)."""

from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.agents import (
    MANAGED_MARKER,
    AgentSyncError,
    install_global_skills,
    render_skill,
    resolve_global_skill_roots,
)
from spechatch.cli import run_cli
from spechatch.config import default_project_config


@pytest.mark.parametrize("locale", ["en-US", "it-IT", "es-ES", "fr-FR", "de-DE"])
def test_render_setup_wizard_skill_all_locales(locale: str) -> None:
    """AC-1 / 000165 AC-3: spechatch-setup-wizard renders valid, deterministic SKILL.md across all 5 locales."""
    from spechatch.wizard_steps import wizard_default_skills, wizard_skill_template_vars

    cfg = default_project_config(project="demo", locale=locale)
    rendered = render_skill("spechatch-setup-wizard", cfg, locale=locale)

    assert rendered.startswith("---\nname: spechatch-setup-wizard\n")
    assert "description:" in rendered
    assert MANAGED_MARKER in rendered
    # Zero unresolved template placeholders
    assert "{{" not in rendered
    assert "}}" not in rendered
    # Deterministic Q1-Q6 interview structure + secret-hygiene guardrail
    for marker in ("Q1.", "Q2.", "Q3.", "Q4.", "Q5.", "Q6.", "SPECHATCH_API_KEY"):
        assert marker in rendered
    # 1-to-1 Step 3 commands
    for cmd in (
        "spechatch init",
        "--lang",
        "spechatch config set",
        "spechatch constitute",
        "spechatch agents sync",
        "spechatch install-hooks",
        "spechatch hatch --dry-run",
        "spechatch ci init",
        "spechatch doctor",
    ):
        assert cmd in rendered
    # SSOT sync-guard: dynamic default count & truly optional packs injected
    ssot_vars = wizard_skill_template_vars()
    assert str(ssot_vars["wizard_default_skills_count"]) in rendered
    assert "spechatch-retro" in rendered
    assert "spechatch-incubator-ops" in rendered
    assert "typed-config" in rendered
    # Zero default skills appear in the SSOT optional skills string
    opt_skills_str = str(ssot_vars["wizard_optional_skills"])
    for default_skill in wizard_default_skills():
        assert f"`{default_skill}`" not in opt_skills_str


def test_cli_global_install_without_project_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-2: skills add --global works with zero spechatch.project.yml in cwd."""
    empty_cwd = tmp_path / "brand-new-repo"
    empty_cwd.mkdir()
    target_root = tmp_path / "global-skills"

    rc = run_cli(
        [
            "skills",
            "add",
            "spechatch-setup-wizard",
            "--global",
            "--target-dir",
            str(target_root),
        ],
        cwd=empty_cwd,
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "create" in out.lower()

    skill_md = target_root / "spechatch-setup-wizard" / "SKILL.md"
    assert skill_md.is_file()
    content = skill_md.read_text(encoding="utf-8")
    assert MANAGED_MARKER in content
    assert "name: spechatch-setup-wizard" in content

    # Second run is idempotent (unchanged)
    rc2 = run_cli(
        [
            "agents",
            "add",
            "spechatch-setup-wizard",
            "--global",
            "--target-dir",
            str(target_root),
        ],
        cwd=empty_cwd,
    )
    assert rc2 == 0
    assert "unchanged" in capsys.readouterr().out.lower()


def test_global_install_ide_auto_all_and_dry_run(tmp_path: Path) -> None:
    """AC-3: --ide auto detects existing IDE dirs (fallback to antigravity), --ide all writes all 4, --dry-run writes nothing."""
    fake_home = tmp_path / "home"
    fake_home.mkdir()

    # No IDE directories exist -> auto falls back to ~/.gemini/config/skills
    fallback_roots = resolve_global_skill_roots(("auto",), home_dir=fake_home)
    assert fallback_roots == [fake_home / ".gemini" / "config" / "skills"]

    # Create ~/.gemini/config and ~/.claude -> auto detects both
    (fake_home / ".gemini" / "config").mkdir(parents=True)
    (fake_home / ".claude").mkdir(parents=True)
    auto_roots = resolve_global_skill_roots(("auto",), home_dir=fake_home)
    assert auto_roots == [
        fake_home / ".gemini" / "config" / "skills",
        fake_home / ".claude" / "skills",
    ]

    # Dry-run writes zero files
    dry_report = install_global_skills(
        ["spechatch-setup-wizard"],
        targets=("auto",),
        home_dir=fake_home,
        dry_run=True,
    )
    assert len(dry_report.items) == 2
    assert all(item.action == "create" for item in dry_report.items)
    assert not (fake_home / ".gemini" / "config" / "skills" / "spechatch-setup-wizard").exists()

    # --ide all installs into all 4 global IDE dirs
    all_report = install_global_skills(
        ["spechatch-setup-wizard"],
        targets=("all",),
        home_dir=fake_home,
    )
    assert len(all_report.items) == 4
    for expected in (
        fake_home / ".gemini" / "config" / "skills" / "spechatch-setup-wizard" / "SKILL.md",
        fake_home / ".claude" / "skills" / "spechatch-setup-wizard" / "SKILL.md",
        fake_home / ".cursor" / "skills" / "spechatch-setup-wizard" / "SKILL.md",
        fake_home / ".codex" / "skills" / "spechatch-setup-wizard" / "SKILL.md",
    ):
        assert expected.is_file()


def test_global_install_protects_unmanaged_files_unless_forced(tmp_path: Path) -> None:
    """AC-4: Unmanaged user SKILL.md is skipped unless --force is passed."""
    target_root = tmp_path / "global-skills"
    skill_md = target_root / "spechatch-setup-wizard" / "SKILL.md"
    skill_md.parent.mkdir(parents=True)
    skill_md.write_text("# My custom hand-written wizard\n", encoding="utf-8")

    # Without --force: skipped
    rep_skip = install_global_skills(
        ["spechatch-setup-wizard"],
        target_dir=target_root,
        force=False,
    )
    assert rep_skip.items[0].action == "skipped_unmanaged"
    assert skill_md.read_text(encoding="utf-8") == "# My custom hand-written wizard\n"

    # With --force: overwritten cleanly
    rep_force = install_global_skills(
        ["spechatch-setup-wizard"],
        target_dir=target_root,
        force=True,
    )
    assert rep_force.items[0].action == "update"
    assert MANAGED_MARKER in skill_md.read_text(encoding="utf-8")


def test_global_install_error_handling(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Unknown skills, invalid --ide, and rules add --global fail cleanly."""
    with pytest.raises(AgentSyncError, match="Unknown bundled skill"):
        install_global_skills(["does-not-exist"], target_dir=tmp_path)

    with pytest.raises(AgentSyncError, match="Unknown global IDE target"):
        resolve_global_skill_roots(("vscode-unknown",), home_dir=tmp_path)

    rc_rules = run_cli(["rules", "add", "spechatch-core", "--global"], cwd=tmp_path)
    assert rc_rules == 1
    assert "--global" in capsys.readouterr().err
