from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.agents import (
    MANAGED_MARKER,
    AgentSyncError,
    list_rules,
    list_skills,
    render_command_entrypoints_rule,
    render_rule_pack,
    render_skill,
    sync_rules,
    sync_skills,
)
from spechatch.config import (
    CommandEntrypointConfig,
    CommandsConfig,
    CommandTargetConfig,
    default_project_config,
)


def _sample_config() -> object:
    cfg = default_project_config("demo-app")
    cfg.commands = CommandsConfig(
        strict=True,
        entrypoints=[
            CommandEntrypointConfig(
                name="make",
                file="Makefile",
                invoke="make {target}",
                forbid_raw=["pytest", "ruff"],
                targets={
                    "check": CommandTargetConfig(
                        description="Full gate",
                        require_confirmation=True,
                    ),
                    "test": CommandTargetConfig(description="Run tests"),
                },
            )
        ],
    )
    return cfg


def test_render_skills_and_unknown_error() -> None:
    cfg = default_project_config("demo-app")
    sdd = render_skill("spechatch-driven-development", cfg)
    assert MANAGED_MARKER in sdd
    assert "demo-app" in sdd
    assert "specs/constitution.md" in sdd

    ctx = render_skill("spechatch-context", cfg)
    assert MANAGED_MARKER in ctx
    assert "specs/ROADMAP.md" in ctx

    cur = render_skill("spechatch-sync-cursor", cfg)
    assert "spechatch rules sync" in cur

    with pytest.raises(AgentSyncError, match="Unknown bundled skill"):
        render_skill("does-not-exist", cfg)


def test_render_rule_packs_and_entrypoints() -> None:
    cfg = default_project_config("demo-app")
    cfg.commands = CommandsConfig(
        strict=True,
        entrypoints=[
            CommandEntrypointConfig(
                name="make",
                file="Makefile",
                invoke="make {target}",
                forbid_raw=["pytest"],
                targets={
                    "check": CommandTargetConfig(description="Gate", require_confirmation=True),
                    "bump-version": CommandTargetConfig(description="Bump"),
                },
            )
        ],
    )

    core = render_rule_pack("spechatch-core", cfg)
    assert set(core.keys()) == {
        "spechatch-spec-first.md",
        "spechatch-roadmap.md",
        "spechatch-incubator-lifecycle.md",
    }
    assert all(MANAGED_MARKER in content for content in core.values())

    assert "spechatch-gitflow.md" in render_rule_pack("gitflow", cfg)
    qg = render_rule_pack("quality-gate", cfg)["spechatch-quality-gate.md"]
    assert "`make check`" in qg
    assert "confirmation" in qg

    rel = render_rule_pack("release", cfg)["spechatch-release.md"]
    assert "`make bump-version`" in rel

    ep_rule = render_command_entrypoints_rule(cfg)
    assert ep_rule is not None
    assert "trigger: always_on" in ep_rule
    assert "Do not run raw:** `pytest`" in ep_rule
    assert "`make check`" in ep_rule

    with pytest.raises(AgentSyncError, match="Unknown rule pack"):
        render_rule_pack("unknown-pack", cfg)


def test_sync_skills_non_destructive_and_dry_run(tmp_path: Path) -> None:
    cfg = default_project_config("demo-app")

    # Dry run writes nothing
    dry_report = sync_skills(cfg, tmp_path, dry_run=True, show_diff=True)
    assert len(dry_report.items) == 3
    assert all(item.action == "create" for item in dry_report.items)
    assert all(item.diff for item in dry_report.items)
    assert not (tmp_path / ".agents").exists()

    # Pre-create an unmanaged custom skill file
    custom_path = tmp_path / ".agents" / "skills" / "spechatch-context" / "SKILL.md"
    custom_path.parent.mkdir(parents=True)
    custom_path.write_text("# My custom context skill\n", encoding="utf-8")

    report = sync_skills(cfg, tmp_path)
    actions = {item.path.parent.name: item.action for item in report.items}
    assert actions["spechatch-driven-development"] == "create"
    assert actions["spechatch-sync-cursor"] == "create"
    assert actions["spechatch-context"] == "skipped_unmanaged"
    assert custom_path.read_text(encoding="utf-8") == "# My custom context skill\n"

    # Idempotent re-run
    report2 = sync_skills(cfg, tmp_path)
    actions2 = {item.path.parent.name: item.action for item in report2.items}
    assert actions2["spechatch-driven-development"] == "unchanged"
    assert actions2["spechatch-context"] == "skipped_unmanaged"

    # --force overwrites unmanaged file
    report3 = sync_skills(cfg, tmp_path, force=True)
    actions3 = {item.path.parent.name: item.action for item in report3.items}
    assert actions3["spechatch-context"] == "update"
    assert MANAGED_MARKER in custom_path.read_text(encoding="utf-8")


def test_sync_rules_mirrors_custom_and_prunes_deleted_cursor_rules(tmp_path: Path) -> None:
    cfg = default_project_config("demo-app")

    # Add a project-owned custom rule in .agents/rules/
    rules_dir = tmp_path / ".agents" / "rules"
    rules_dir.mkdir(parents=True)
    custom_rule = rules_dir / "custom-project-rule.md"
    custom_rule.write_text("---\ntrigger: always_on\n---\nKeep it clean.\n", encoding="utf-8")

    # Add an orphaned Cursor rule that should be pruned
    cursor_dir = tmp_path / ".cursor" / "rules"
    cursor_dir.mkdir(parents=True)
    orphan_mdc = cursor_dir / "deleted-old-rule.mdc"
    orphan_mdc.write_text("stale\n", encoding="utf-8")

    report = sync_rules(cfg, tmp_path)
    assert any(item.path == orphan_mdc and item.action == "delete" for item in report.items)
    assert not orphan_mdc.exists()

    # Custom rule untouched and mirrored to Cursor
    assert (
        custom_rule.read_text(encoding="utf-8") == "---\ntrigger: always_on\n---\nKeep it clean.\n"
    )
    mirrored_custom = cursor_dir / "custom-project-rule.mdc"
    assert mirrored_custom.is_file()
    assert mirrored_custom.read_text(encoding="utf-8") == custom_rule.read_text(encoding="utf-8")

    # Managed core rules created and mirrored
    for stem in ("spechatch-spec-first", "spechatch-roadmap", "spechatch-incubator-lifecycle"):
        assert (rules_dir / f"{stem}.md").is_file()
        assert (cursor_dir / f"{stem}.mdc").is_file()


def test_list_skills_and_rules_statuses(tmp_path: Path) -> None:
    cfg = default_project_config("demo-app")
    assert all(s.status == "missing" for s in list_skills(cfg, tmp_path))
    assert all(r.status == "missing" for r in list_rules(cfg, tmp_path))

    sync_skills(cfg, tmp_path)
    sync_rules(cfg, tmp_path)
    assert all(s.status == "synced" for s in list_skills(cfg, tmp_path))
    assert all(r.status == "synced" for r in list_rules(cfg, tmp_path))

    # Edit a managed file to trigger drifted status
    skill_file = tmp_path / ".agents" / "skills" / "spechatch-context" / "SKILL.md"
    skill_file.write_text(skill_file.read_text(encoding="utf-8") + "\n# extra\n", encoding="utf-8")
    statuses = {s.name: s.status for s in list_skills(cfg, tmp_path)}
    assert statuses["spechatch-context"] == "drifted"
