from __future__ import annotations

from pathlib import Path

from spechatch.agents import (
    AVAILABLE_TARGETS,
    MANAGED_MARKER,
    list_rules,
    list_skills,
    sync_rules,
    sync_skills,
)
from spechatch.config import default_project_config


def test_copilot_target_syncs_skills_consolidated_and_per_rule_instructions(
    tmp_path: Path,
) -> None:
    assert "copilot" in AVAILABLE_TARGETS

    cfg = default_project_config("demo")
    cfg.agents.targets = ["antigravity", "copilot"]

    # Add a Tier 3 custom rule pack too
    custom_rule = tmp_path / ".spechatch" / "packs" / "rules" / "team-style.md"
    custom_rule.parent.mkdir(parents=True, exist_ok=True)
    custom_rule.write_text(
        "---\ntrigger: always_on\n---\nFollow team style in {{project}}.\n",
        encoding="utf-8",
    )
    cfg.agents.rule_packs.append("team-style")

    skill_report = sync_skills(cfg, tmp_path)
    assert skill_report.items
    copilot_skill = tmp_path / ".github" / "skills" / "spechatch-driven-development" / "SKILL.md"
    assert copilot_skill.is_file()
    assert MANAGED_MARKER in copilot_skill.read_text(encoding="utf-8")

    rule_report = sync_rules(cfg, tmp_path)
    assert rule_report.items

    consolidated = tmp_path / ".github" / "copilot-instructions.md"
    assert consolidated.is_file()
    cons_text = consolidated.read_text(encoding="utf-8")
    assert MANAGED_MARKER in cons_text
    assert "# GitHub Copilot Instructions — `demo`" in cons_text
    assert "Follow team style in demo." in cons_text

    per_rule = tmp_path / ".github" / "instructions" / "team-style.instructions.md"
    assert per_rule.is_file()
    per_rule_text = per_rule.read_text(encoding="utf-8")
    assert per_rule_text.startswith('---\napplyTo: "**"\n---\n')
    assert MANAGED_MARKER in per_rule_text
    assert "Follow team style in demo." in per_rule_text

    # list_skills and list_rules report everything synced
    assert all(s.status == "synced" for s in list_skills(cfg, tmp_path))
    assert all(r.status == "synced" for r in list_rules(cfg, tmp_path))


def test_copilot_target_prunes_stale_managed_mirrors_and_preserves_unmanaged(
    tmp_path: Path,
) -> None:
    cfg = default_project_config("demo")
    cfg.agents.targets = ["antigravity", "copilot"]
    sync_rules(cfg, tmp_path)

    instr_dir = tmp_path / ".github" / "instructions"
    stale_managed = instr_dir / "old-rule.instructions.md"
    stale_managed.write_text(f'---\napplyTo: "**"\n---\n{MANAGED_MARKER}\nOld.\n', encoding="utf-8")

    unmanaged = instr_dir / "handwritten.instructions.md"
    unmanaged.write_text('---\napplyTo: "*.py"\n---\nHandwritten user rule.\n', encoding="utf-8")

    report = sync_rules(cfg, tmp_path)
    deleted_paths = {item.path for item in report.items if item.action == "delete"}
    assert stale_managed in deleted_paths
    assert not stale_managed.exists()
    assert unmanaged.exists()
