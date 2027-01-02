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
    assert len(dry_report.items) == 18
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
    assert actions["spechatch-workspace"] == "create"
    assert actions["spechatch-spec-ops"] == "create"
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


def test_modernized_core_skills_and_roadmap_rule() -> None:
    cfg = default_project_config("demo-app")

    # AC-1: spechatch-context default config
    ctx = render_skill("spechatch-context", cfg)
    assert "name: spechatch-context" in ctx
    assert MANAGED_MARKER in ctx
    for token in (
        "spechatch_context",
        "spechatch status",
        "specs/constitution.md",
        "specs/decisions",
        "active_decisions",
        "rejected alternatives",
        "specs/ROADMAP.md",
        "spechatch verify",
        "spechatch doctor",
        "`.agents/rules/`",
    ):
        assert token in ctx, f"Expected '{token}' in spechatch-context"

    # AC-1: compiler-aware rules path + custom decisions_dir
    cfg.paths.decisions_dir = "docs/adrs"
    cfg.agents.compiler.enabled = True
    cfg.agents.compiler.source_dir = ".custom/agents"
    ctx_compiler = render_skill("spechatch-context", cfg)
    assert "docs/adrs" in ctx_compiler
    assert "`.custom/agents/rules/`" in ctx_compiler
    assert "`.agents/rules/`" not in ctx_compiler

    # AC-2: spechatch-driven-development
    sdd = render_skill("spechatch-driven-development", cfg)
    assert "name: spechatch-driven-development" in sdd
    assert MANAGED_MARKER in sdd
    for token in (
        "**Decisions Directory:** `docs/adrs`",
        "spechatch_context",
        "spechatch new",
        "spechatch hatch --dry-run",
        "spechatch clarify",
        "spechatch inspect",
        "spechatch verify --staged",
        "spechatch test run",
        "spechatch_test_run",
        "spechatch roadmap sync",
    ):
        assert token in sdd, f"Expected '{token}' in spechatch-driven-development"

    # AC-3: spechatch-roadmap rule (including empty tests.required edge case)
    cfg.tests.required = []
    roadmap_rule = render_rule_pack("spechatch-core", cfg)["spechatch-roadmap.md"]
    assert "trigger: model_decision" in roadmap_rule
    assert MANAGED_MARKER in roadmap_rule
    for token in (
        "spechatch roadmap sync",
        "spechatch_roadmap_sync",
        "## Architectural Decisions",
        "spechatch test run",
        "spechatch_test_run",
        "(none)",
    ):
        assert token in roadmap_rule, f"Expected '{token}' in spechatch-roadmap.md"


def test_upgrade_safety_managed_vs_unmanaged_and_doctor_hint(tmp_path: Path) -> None:
    from spechatch.doctor import _check_agents

    cfg = default_project_config("demo-app")

    # Simulate an older managed spechatch-context installed in a prior version
    old_ctx = tmp_path / ".agents" / "skills" / "spechatch-context" / "SKILL.md"
    old_ctx.parent.mkdir(parents=True, exist_ok=True)
    old_ctx.write_text(
        f"---\nname: spechatch-context\n---\n{MANAGED_MARKER}\n# Old v0.3 context\n",
        encoding="utf-8",
    )

    # Simulate a user-customized spechatch-roadmap rule with MANAGED_MARKER removed
    custom_roadmap = tmp_path / ".agents" / "rules" / "spechatch-roadmap.md"
    custom_roadmap.parent.mkdir(parents=True, exist_ok=True)
    custom_body = "---\ntrigger: model_decision\n---\n# Custom team roadmap rule\n"
    custom_roadmap.write_text(custom_body, encoding="utf-8")

    # Before sync: drifted status + doctor surfaces spechatch agents sync hint
    skill_statuses = {s.name: s.status for s in list_skills(cfg, tmp_path)}
    assert skill_statuses["spechatch-context"] == "drifted"
    doctor_check = _check_agents(cfg, tmp_path)
    assert doctor_check.status == "warn"
    assert "spechatch agents sync" in doctor_check.hint

    # Sync updates managed file in place while preserving unmanaged custom rule
    skills_report = sync_skills(cfg, tmp_path)
    skill_actions = {item.path.parent.name: item.action for item in skills_report.items}
    assert skill_actions["spechatch-context"] == "update"
    assert "spechatch_context" in old_ctx.read_text(encoding="utf-8")

    rules_report = sync_rules(cfg, tmp_path)
    rule_actions = {item.path.name: item.action for item in rules_report.items}
    assert rule_actions["spechatch-roadmap.md"] == "skipped_unmanaged"
    assert custom_roadmap.read_text(encoding="utf-8") == custom_body

    # Explicit force=True overrides unmanaged file when requested
    forced_report = sync_rules(cfg, tmp_path, force=True)
    forced_actions = {item.path.name: item.action for item in forced_report.items}
    assert forced_actions["spechatch-roadmap.md"] == "update"
    assert "spechatch roadmap sync" in custom_roadmap.read_text(encoding="utf-8")


def test_modernized_sync_cursor_release_and_spec_first() -> None:
    cfg = default_project_config("polyglot-app")

    # AC-1: spechatch-sync-cursor without compiler enabled
    sync_cursor = render_skill("spechatch-sync-cursor", cfg)
    assert "spechatch rules sync" in sync_cursor
    assert "uv run spechatch rules sync" not in sync_cursor
    assert "Universal Agent Compiler Mode (Active)" not in sync_cursor
    assert ".cursor/rules/<name>.mdc" in sync_cursor

    # AC-2: spechatch-sync-cursor with Universal Agent Compiler enabled
    cfg.agents.compiler.enabled = True
    cfg.agents.compiler.source_dir = ".spechatch/agents"
    sync_cursor_compiled = render_skill("spechatch-sync-cursor", cfg)
    assert "Universal Agent Compiler Mode (Active)" in sync_cursor_compiled
    assert "spechatch agents compile" in sync_cursor_compiled
    assert ".spechatch/agents/rules/" in sync_cursor_compiled

    # AC-3: release rule is language-agnostic and references spechatch_version MCP tool
    release_rule = render_rule_pack("release", cfg)["spechatch-release.md"]
    assert 'spechatch_version(action="bump", changelog=True)' in release_rule
    assert "package.json" in release_rule
    assert "Cargo.toml" in release_rule
    assert "lockfiles" in release_rule

    # AC-4: spechatch-spec-first normalizes specs/. -> specs/ and references decisions
    cfg.paths.decisions_dir = "specs/decisions"
    spec_first = render_rule_pack("spechatch-core", cfg)["spechatch-spec-first.md"]
    assert "`spec` → `specs/`" in spec_first
    assert "specs/." not in spec_first
    assert "specs/decisions" in spec_first
    assert "spechatch decisions list" in spec_first


def test_core_release_and_review_skills_all_locales_and_sync(tmp_path: Path) -> None:
    """000119 (AC-1, AC-2, AC-3): spechatch-release & spechatch-review core skills across 5 locales."""
    from spechatch.agents import SKILL_CATALOG
    from spechatch.config import AgentsConfig
    from spechatch.i18n import SUPPORTED_LOCALES

    catalog_by_name = {entry.name: entry for entry in SKILL_CATALOG}
    assert catalog_by_name["spechatch-release"].tier == "core"
    assert catalog_by_name["spechatch-review"].tier == "core"
    assert catalog_by_name["spechatch-code-review"].tier == "methodology"

    defaults = AgentsConfig().skills
    assert "spechatch-release" in defaults
    assert "spechatch-review" in defaults

    cfg = default_project_config("demo-app")
    for loc in SUPPORTED_LOCALES:
        rel_md = render_skill("spechatch-release", cfg, locale=loc)
        assert "name: spechatch-release" in rel_md
        assert MANAGED_MARKER in rel_md
        assert "spechatch verify --lint-tests" in rel_md
        assert "spechatch attest" in rel_md
        assert "spechatch attest --verify" in rel_md
        assert "spechatch security audit" in rel_md
        assert "git tag" in rel_md

        rev_md = render_skill("spechatch-review", cfg, locale=loc)
        assert "name: spechatch-review" in rev_md
        assert MANAGED_MARKER in rev_md
        assert "spechatch verify --diff" in rev_md
        assert "--lint-tests" in rev_md
        assert "spechatch_context" in rev_md
        assert "spechatch security audit" in rev_md
        assert "spechatch ci summary" in rev_md

    report = sync_skills(cfg, tmp_path)
    synced_names = {item.path.parent.name for item in report.items}
    assert "spechatch-release" in synced_names
    assert "spechatch-review" in synced_names
    assert (tmp_path / ".agents" / "skills" / "spechatch-release" / "SKILL.md").is_file()
    assert (tmp_path / ".agents" / "skills" / "spechatch-review" / "SKILL.md").is_file()


def test_core_security_triage_and_onboard_skills_all_locales_and_sync(tmp_path: Path) -> None:
    """000120 (AC-1, AC-2, AC-3): spechatch-security, triage & onboard core skills across 5 locales."""
    from spechatch.agents import SKILL_CATALOG
    from spechatch.config import AgentsConfig
    from spechatch.i18n import SUPPORTED_LOCALES

    catalog_by_name = {entry.name: entry for entry in SKILL_CATALOG}
    for name in ("spechatch-security", "spechatch-triage", "spechatch-onboard"):
        assert catalog_by_name[name].tier == "core"
    assert catalog_by_name["spechatch-security-review"].tier == "methodology"
    assert catalog_by_name["spechatch-bug-triage"].tier == "methodology"

    defaults = AgentsConfig().skills
    assert len(defaults) == 18
    for name in ("spechatch-security", "spechatch-triage", "spechatch-onboard"):
        assert name in defaults

    cfg = default_project_config("demo-app")
    for loc in SUPPORTED_LOCALES:
        sec_md = render_skill("spechatch-security", cfg, locale=loc)
        assert "name: spechatch-security" in sec_md
        assert MANAGED_MARKER in sec_md
        assert "spechatch security audit" in sec_md
        assert "spechatch security scan" in sec_md
        assert "spechatch sandbox compile --dry-run" in sec_md
        assert "spechatch doctor --tokens" in sec_md

        tri_md = render_skill("spechatch-triage", cfg, locale=loc)
        assert "name: spechatch-triage" in tri_md
        assert MANAGED_MARKER in tri_md
        assert "spechatch search" in tri_md
        assert "spechatch link list" in tri_md
        assert "spechatch verify --staged --lint-tests" in tri_md
        assert "spechatch test run" in tri_md

        onb_md = render_skill("spechatch-onboard", cfg, locale=loc)
        assert "name: spechatch-onboard" in onb_md
        assert MANAGED_MARKER in onb_md
        assert "spechatch setup summarize" in onb_md
        assert "spechatch status --board" in onb_md
        assert "spechatch doctor" in onb_md
        assert "spechatch hatch --dry-run" in onb_md

    report = sync_skills(cfg, tmp_path)
    synced_names = {item.path.parent.name for item in report.items}
    for name in ("spechatch-security", "spechatch-triage", "spechatch-onboard"):
        assert name in synced_names
        assert (tmp_path / ".agents" / "skills" / name / "SKILL.md").is_file()
