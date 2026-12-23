"""Tests for Claude Code (.claude/skills/, CLAUDE.md) and Codex (AGENTS.md) agent targets."""

from __future__ import annotations

from pathlib import Path

from spechatch.agents import MANAGED_MARKER, list_rules, list_skills, sync_rules, sync_skills
from spechatch.config import default_project_config


def test_sync_and_list_claude_and_codex_targets(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    cfg.agents.targets = ["antigravity", "claude", "codex"]

    # Initially missing
    skill_statuses = list_skills(cfg, tmp_path)
    claude_skills = [s for s in skill_statuses if ".claude/skills/" in s.path.as_posix()]
    assert len(claude_skills) == len(cfg.agents.skills)
    assert all(s.status == "missing" for s in claude_skills)

    rule_statuses = list_rules(cfg, tmp_path)
    by_name = {r.name: r for r in rule_statuses}
    assert by_name["CLAUDE.md"].status == "missing"
    assert by_name["AGENTS.md"].status == "missing"

    # Dry-run creates nothing on disk
    dry_skills = sync_skills(cfg, tmp_path, dry_run=True)
    dry_rules = sync_rules(cfg, tmp_path, dry_run=True, show_diff=True)
    assert any(item.action == "create" for item in dry_skills.items)
    assert any(item.path.name == "CLAUDE.md" and item.diff for item in dry_rules.items)
    assert not (tmp_path / "CLAUDE.md").exists()
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / ".claude").exists()

    # Real sync creates .claude/skills/*/SKILL.md, CLAUDE.md, and AGENTS.md
    sync_skills(cfg, tmp_path)
    sync_rules(cfg, tmp_path)

    for skill in cfg.agents.skills:
        p = tmp_path / ".claude" / "skills" / skill / "SKILL.md"
        assert p.is_file()
        assert MANAGED_MARKER in p.read_text(encoding="utf-8")

    claude_text = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    agents_text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert MANAGED_MARKER in claude_text
    assert MANAGED_MARKER in agents_text
    assert "## Spec-Driven Development Layout" in claude_text
    assert "## Rule: Spechatch Spec First" in claude_text
    assert "## Rule: Spechatch Spec First" in agents_text
    assert "trigger: always_on" not in claude_text
    assert "trigger: always_on" not in agents_text

    # Now all statuses are synced
    assert all(s.status == "synced" for s in list_skills(cfg, tmp_path))
    assert all(r.status == "synced" for r in list_rules(cfg, tmp_path))


def test_unmanaged_claude_and_agents_md_require_force(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    cfg.agents.targets = ["claude", "codex"]

    (tmp_path / "CLAUDE.md").write_text("# Hand-authored CLAUDE.md\n", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("# Hand-authored AGENTS.md\n", encoding="utf-8")

    statuses = {r.name: r.status for r in list_rules(cfg, tmp_path)}
    assert statuses["CLAUDE.md"] == "unmanaged"
    assert statuses["AGENTS.md"] == "unmanaged"

    report = sync_rules(cfg, tmp_path)
    actions = {item.path.name: item.action for item in report.items}
    assert actions["CLAUDE.md"] == "skipped_unmanaged"
    assert actions["AGENTS.md"] == "skipped_unmanaged"
    assert "Hand-authored" in (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")

    # --force overwrites cleanly
    forced = sync_rules(cfg, tmp_path, force=True)
    forced_actions = {item.path.name: item.action for item in forced.items}
    assert forced_actions["CLAUDE.md"] == "update"
    assert forced_actions["AGENTS.md"] == "update"
    claude_md = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    agents_md = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert MANAGED_MARKER in claude_md
    assert MANAGED_MARKER in agents_md
    assert "**Decisions Directory:**" in claude_md
    assert "**Decisions Directory:**" in agents_md
