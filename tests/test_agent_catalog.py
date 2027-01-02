from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.agents import (
    AVAILABLE_RULE_PACKS,
    AVAILABLE_SKILLS,
    MANAGED_MARKER,
    RULE_PACK_CATALOG,
    SKILL_CATALOG,
    AgentSyncError,
    add_agent_packs,
    list_catalog,
    remove_agent_packs,
    render_rule_pack,
    render_skill,
    sync_rules,
    sync_skills,
)
from spechatch.cli import run_cli
from spechatch.config import (
    default_project_config,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.i18n import SUPPORTED_LOCALES


def test_catalog_contains_all_core_methodology_and_tooling_entries() -> None:
    assert len(SKILL_CATALOG) == 34
    assert len(RULE_PACK_CATALOG) == 20
    assert len(list_catalog(kind_filter="all")) == 54
    assert "spechatch-setup-wizard" in AVAILABLE_SKILLS
    assert "spechatch-workspace" in AVAILABLE_SKILLS
    assert "spechatch-spec-ops" in AVAILABLE_SKILLS
    assert "spechatch-incubator-ops" in AVAILABLE_SKILLS
    assert "spechatch-checkpoint" in AVAILABLE_SKILLS
    assert "spechatch-retro" in AVAILABLE_SKILLS
    assert "spechatch-pull-request" in AVAILABLE_SKILLS
    assert "spechatch-planning-poker" in AVAILABLE_SKILLS
    assert "spechatch-understand" in AVAILABLE_SKILLS
    assert "spechatch-roadmap-summarize" in AVAILABLE_SKILLS
    assert "spechatch-decisions" in AVAILABLE_SKILLS
    assert "spechatch-lessons" in AVAILABLE_SKILLS
    assert "spechatch-ask" in AVAILABLE_SKILLS
    assert "spechatch-search" in AVAILABLE_SKILLS
    assert "spechatch-link-spec" in AVAILABLE_SKILLS
    assert "spechatch-release" in AVAILABLE_SKILLS
    assert "spechatch-review" in AVAILABLE_SKILLS
    assert "spechatch-security" in AVAILABLE_SKILLS
    assert "spechatch-triage" in AVAILABLE_SKILLS
    assert "spechatch-onboard" in AVAILABLE_SKILLS
    assert "spechatch-hatch" in AVAILABLE_SKILLS
    assert "spechatch-blueprint" in AVAILABLE_SKILLS
    assert "spechatch-semver" in AVAILABLE_SKILLS
    assert "spechatch-architecture-design" in AVAILABLE_SKILLS
    assert "spechatch-accessibility-audit" in AVAILABLE_SKILLS
    assert "spechatch-bdd-testing" in AVAILABLE_SKILLS
    assert "spechatch-domain-driven-design" in AVAILABLE_SKILLS
    assert "always-bump-semver" in AVAILABLE_RULE_PACKS
    assert "acceptance-criteria" in AVAILABLE_RULE_PACKS
    assert "clean-code" in AVAILABLE_RULE_PACKS
    assert "design-patterns" in AVAILABLE_RULE_PACKS
    assert "accessibility" in AVAILABLE_RULE_PACKS
    assert "domain-driven-design" in AVAILABLE_RULE_PACKS
    assert "typed-config" in AVAILABLE_RULE_PACKS
    assert len(list_catalog(tier_filter="tooling")) == 4
    assert {e.name for e in list_catalog(tier_filter="tooling")} == {
        "python-uv",
        "typescript-strict",
        "go-standard",
        "rust-cargo",
    }


@pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
def test_all_optional_skills_and_rule_packs_render_in_every_locale(locale: str) -> None:
    cfg = default_project_config("acme", locale=locale)
    for skill in AVAILABLE_SKILLS:
        rendered = render_skill(skill, cfg, locale=locale)
        assert MANAGED_MARKER in rendered
        assert f"name: {skill}" in rendered
        assert "acme" in rendered

    for pack in AVAILABLE_RULE_PACKS:
        files = render_rule_pack(pack, cfg, locale=locale)
        assert files
        for content in files.values():
            assert MANAGED_MARKER in content
            assert "trigger: " in content
            if pack != "spechatch-core":
                assert "acme" in content


def test_localized_optional_pack_uses_target_language() -> None:
    cfg_it = default_project_config("acme", locale="it-IT")
    skill_it = render_skill("spechatch-code-review", cfg_it)
    assert "Skill di Code Review" in skill_it

    rule_de = render_rule_pack("python-uv", default_project_config("acme", locale="de-DE"))
    assert "Verwende `uv`" in rule_de["spechatch-python-uv.md"]

    semver_en = render_skill("spechatch-semver", default_project_config("acme", locale="en-US"))
    assert "make bump-version" in semver_en
    assert "make check" in semver_en
    assert "PATCH" in semver_en and "MINOR" in semver_en and "MAJOR" in semver_en

    bump_rule = render_rule_pack(
        "always-bump-semver", default_project_config("acme", locale="en-US")
    )
    assert "spechatch-always-bump-semver-version.md" in bump_rule
    assert "spechatch-semver" in bump_rule["spechatch-always-bump-semver-version.md"]
    assert "make bump-version" in bump_rule["spechatch-always-bump-semver-version.md"]

    ac_rule = render_rule_pack(
        "acceptance-criteria", default_project_config("acme", locale="en-US")
    )
    assert "spechatch-acceptance-criteria.md" in ac_rule
    ac_body = ac_rule["spechatch-acceptance-criteria.md"]
    assert "GIVEN / WHEN / THEN" in ac_body
    assert "brainstorm" in ac_body and "nice-to-have" in ac_body


def test_add_and_remove_agent_packs_idempotent_and_validated(tmp_path: Path) -> None:
    cfg_path = tmp_path / "spechatch.project.yml"
    cfg_path.write_text(
        render_project_config_yaml(default_project_config("demo")), encoding="utf-8"
    )

    cfg, added, already = add_agent_packs(
        cfg_path, ["spechatch-code-review", "python-uv", "tdd-first"]
    )
    assert added == ["spechatch-code-review", "python-uv", "tdd-first"]
    assert already == []
    assert "spechatch-code-review" in cfg.agents.skills
    assert "python-uv" in cfg.agents.rule_packs
    assert "tdd-first" in cfg.agents.rule_packs

    # Idempotent second add
    _, added2, already2 = add_agent_packs(cfg_path, ["python-uv"])
    assert added2 == []
    assert already2 == ["python-uv"]

    # Unknown name raises
    with pytest.raises(AgentSyncError, match="Unknown"):
        add_agent_packs(cfg_path, ["nonexistent-pack"])

    # Remove works and persists
    cfg_after, removed, not_enabled = remove_agent_packs(cfg_path, ["python-uv", "rust-cargo"])
    assert removed == ["python-uv"]
    assert not_enabled == ["rust-cargo"]
    assert "python-uv" not in cfg_after.agents.rule_packs


def test_cli_agents_catalog_add_sync_and_remove(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = default_project_config("demo")
    cfg.agents.targets = ["antigravity", "cursor", "claude", "codex"]
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )

    assert run_cli(["agents", "catalog", "--tier", "tooling"], cwd=tmp_path) == 0
    cat_out = capsys.readouterr().out
    assert "python-uv" in cat_out
    assert "rust-cargo" in cat_out
    assert "spechatch-core" not in cat_out

    assert (
        run_cli(["agents", "add", "spechatch-bug-triage", "tdd-first", "--sync"], cwd=tmp_path) == 0
    )
    add_out = capsys.readouterr().out
    assert "Added to spechatch.project.yml" in add_out
    assert (tmp_path / ".agents" / "skills" / "spechatch-bug-triage" / "SKILL.md").is_file()
    assert (tmp_path / ".claude" / "skills" / "spechatch-bug-triage" / "SKILL.md").is_file()
    assert (tmp_path / ".agents" / "rules" / "spechatch-tdd-first.md").is_file()
    assert (tmp_path / ".cursor" / "rules" / "spechatch-tdd-first.mdc").is_file()

    assert run_cli(["agents", "remove", "tdd-first"], cwd=tmp_path) == 0
    reloaded = load_project_config(tmp_path / "spechatch.project.yml")
    assert "tdd-first" not in reloaded.agents.rule_packs


def test_init_scan_suggests_by_default_and_enables_with_auto_packs_and_packs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Simulate a Python + uv + Rust repo
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "polyglot"\n', encoding="utf-8")
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    (tmp_path / "Cargo.toml").write_text('[package]\nname = "polyglot"\n', encoding="utf-8")

    # 1. Default --scan suggests without auto-enabling
    assert run_cli(["init", "--scan"], cwd=tmp_path) == 0
    out = capsys.readouterr().out
    assert "Suggested stack rule pack(s): python-uv, rust-cargo" in out
    cfg_default = load_project_config(tmp_path / "spechatch.project.yml")
    assert cfg_default.agents.rule_packs == ["spechatch-core"]

    # 2. --scan --auto-packs enables detected Tier 2 packs automatically
    assert run_cli(["init", "--scan", "--auto-packs", "--force"], cwd=tmp_path) == 0
    capsys.readouterr()
    cfg_auto = load_project_config(tmp_path / "spechatch.project.yml")
    assert "python-uv" in cfg_auto.agents.rule_packs
    assert "rust-cargo" in cfg_auto.agents.rule_packs

    # 3. --packs enables explicit picks
    assert (
        run_cli(
            ["init", "--packs", "spechatch-code-review,security-hygiene", "--force"],
            cwd=tmp_path,
        )
        == 0
    )
    cfg_explicit = load_project_config(tmp_path / "spechatch.project.yml")
    assert "spechatch-code-review" in cfg_explicit.agents.skills
    assert "security-hygiene" in cfg_explicit.agents.rule_packs

    # Verify sync works cleanly with new packs
    assert sync_skills(cfg_explicit, tmp_path).items
    assert sync_rules(cfg_explicit, tmp_path).items


def test_clean_code_design_patterns_and_architecture_design_across_locales(
    tmp_path: Path,
) -> None:
    from spechatch.i18n import SUPPORTED_LOCALES

    for locale in SUPPORTED_LOCALES:
        ws = tmp_path / locale
        ws.mkdir()
        assert (
            run_cli(
                [
                    "--lang",
                    locale,
                    "init",
                    "--project",
                    "craft",
                    "--packs",
                    "spechatch-architecture-design,spechatch-accessibility-audit,spechatch-bdd-testing,spechatch-domain-driven-design,clean-code,design-patterns,accessibility,domain-driven-design",
                ],
                cwd=ws,
            )
            == 0
        )
        assert run_cli(["agents", "sync"], cwd=ws) == 0

        skill_md = (
            ws / ".agents" / "skills" / "spechatch-architecture-design" / "SKILL.md"
        ).read_text(encoding="utf-8")
        a11y_skill_md = (
            ws / ".agents" / "skills" / "spechatch-accessibility-audit" / "SKILL.md"
        ).read_text(encoding="utf-8")
        bdd_skill_md = (ws / ".agents" / "skills" / "spechatch-bdd-testing" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        ddd_skill_md = (
            ws / ".agents" / "skills" / "spechatch-domain-driven-design" / "SKILL.md"
        ).read_text(encoding="utf-8")
        clean_md = (ws / ".agents" / "rules" / "spechatch-clean-code.md").read_text(
            encoding="utf-8"
        )
        patterns_md = (ws / ".agents" / "rules" / "spechatch-design-patterns.md").read_text(
            encoding="utf-8"
        )
        a11y_rule_md = (ws / ".agents" / "rules" / "spechatch-accessibility.md").read_text(
            encoding="utf-8"
        )
        ddd_rule_md = (ws / ".agents" / "rules" / "spechatch-domain-driven-design.md").read_text(
            encoding="utf-8"
        )
        assert "craft" in skill_md and "skill.spechatch-architecture-design.body" not in skill_md
        assert (
            "craft" in a11y_skill_md
            and "skill.spechatch-accessibility-audit.body" not in a11y_skill_md
        )
        assert "craft" in bdd_skill_md and "skill.spechatch-bdd-testing.body" not in bdd_skill_md
        assert (
            "craft" in ddd_skill_md
            and "Event Storming" in ddd_skill_md
            and "Bounded Contexts" in ddd_skill_md
            and "skill.spechatch-domain-driven-design.body" not in ddd_skill_md
        )
        assert "craft" in clean_md and "rule.clean-code.body" not in clean_md
        assert "craft" in patterns_md and "rule.design-patterns.body" not in patterns_md
        assert "craft" in a11y_rule_md and "rule.accessibility.body" not in a11y_rule_md
        assert "craft" in ddd_rule_md and "rule.domain-driven-design.body" not in ddd_rule_md
        assert (ws / ".cursor" / "rules" / "spechatch-clean-code.mdc").is_file()
        assert (ws / ".cursor" / "rules" / "spechatch-design-patterns.mdc").is_file()
        assert (ws / ".cursor" / "rules" / "spechatch-accessibility.mdc").is_file()
        assert (ws / ".cursor" / "rules" / "spechatch-domain-driven-design.mdc").is_file()


def test_modernized_methodology_skills_across_all_locales() -> None:
    from spechatch.i18n import SUPPORTED_LOCALES

    cfg = default_project_config("demo")
    expected_tokens: dict[str, tuple[str, ...]] = {
        "spechatch-architecture-design": ("spechatch decisions add", "DEC-XXXX"),
        "spechatch-security-review": (
            "spechatch security audit",
            'spechatch_security(mode="audit")',
            "spechatch security scan",
            'spechatch_security(mode="scan")',
        ),
        "spechatch-code-review": (
            "spechatch_context(touched_files=...)",
            "spechatch verify",
            "spechatch inspect",
            "spechatch new code-review",
        ),
        "spechatch-bug-triage": (
            "spechatch new bugfix",
            "spechatch new hotfix",
            "tests.paths",
            "spechatch test run",
            "spechatch_test_run",
        ),
        "spechatch-semver": ('spechatch_version(action="bump")', "Cargo.toml"),
    }

    for locale in SUPPORTED_LOCALES:
        for skill_name, tokens in expected_tokens.items():
            rendered = render_skill(skill_name, cfg, locale=locale)
            for token in tokens:
                assert token in rendered, f"Missing '{token}' in {skill_name} ({locale})"


def test_core_roadmap_summarize_and_decisions_skills_all_locales_and_sync(
    tmp_path: Path,
) -> None:
    """000100 (AC-1..AC-4): spechatch-roadmap-summarize & spechatch-decisions are core, default, localized, and sync cleanly."""
    from spechatch.config import AgentsConfig

    for skill_name, expected_cmd in (
        ("spechatch-roadmap-summarize", "spechatch roadmap summarize --format json"),
        ("spechatch-decisions", "spechatch decisions list --json"),
    ):
        entry = next((e for e in SKILL_CATALOG if e.name == skill_name), None)
        assert entry is not None
        assert entry.kind == "skill"
        assert entry.tier == "core"
        assert skill_name in AgentsConfig().skills

        cfg = default_project_config("demoapp")
        for loc in SUPPORTED_LOCALES:
            rendered = render_skill(skill_name, cfg, locale=loc)
            assert f"name: {skill_name}" in rendered
            assert MANAGED_MARKER in rendered
            assert "demoapp" in rendered
            assert expected_cmd in rendered
            if skill_name == "spechatch-roadmap-summarize":
                # BUG-0016 & 000104: Exact real CLI flags only (no --version/--include-decisions)
                for valid_flag in (
                    "--from YYYY-MM-DD",
                    "--since",
                    "--to YYYY-MM-DD",
                    "--status",
                    "--epic",
                    "--audience engineering|stakeholders",
                    "--notify",
                    "--webhook",
                    "--webhook-url",
                ):
                    assert valid_flag in rendered, f"Missing '{valid_flag}' in {loc}"
                for invalid_flag in (
                    "--version",
                    "--include-decisions",
                    "--audience executive",
                ):
                    assert invalid_flag not in rendered, f"Invalid '{invalid_flag}' in {loc}"

    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "coreskills"], cwd=tmp_path, global_env=empty_env) == 0
    assert run_cli(["agents", "sync"], cwd=tmp_path, global_env=empty_env) == 0
    for skill_name in ("spechatch-roadmap-summarize", "spechatch-decisions"):
        skill_md = tmp_path / ".agents" / "skills" / skill_name / "SKILL.md"
        assert skill_md.is_file()
        assert MANAGED_MARKER in skill_md.read_text(encoding="utf-8")


def test_optional_hatch_skill_all_locales_and_add_sync(tmp_path: Path) -> None:
    """000101 (AC-1..AC-3): spechatch-hatch is optional methodology, localized, and installs via agents add + sync."""
    from spechatch.config import AgentsConfig

    entry = next((e for e in SKILL_CATALOG if e.name == "spechatch-hatch"), None)
    assert entry is not None
    assert entry.kind == "skill"
    assert entry.tier == "methodology"
    assert "spechatch-hatch" not in AgentsConfig().skills

    cfg = default_project_config("brownfieldapp")
    for loc in SUPPORTED_LOCALES:
        rendered = render_skill("spechatch-hatch", cfg, locale=loc)
        assert "name: spechatch-hatch" in rendered
        assert MANAGED_MARKER in rendered
        assert "brownfieldapp" in rendered
        for token in (
            "spechatch hatch --dry-run --json",
            "--write",
            "--lang-filter",
            "--epic",
            "spechatch clarify",
            "--mark-clarified",
        ):
            assert token in rendered, f"Missing '{token}' in spechatch-hatch ({loc})"

    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "hatchskill"], cwd=tmp_path, global_env=empty_env) == 0
    assert run_cli(["agents", "add", "spechatch-hatch"], cwd=tmp_path, global_env=empty_env) == 0
    loaded = load_project_config(tmp_path / "spechatch.project.yml")
    assert "spechatch-hatch" in loaded.agents.skills

    assert run_cli(["agents", "sync"], cwd=tmp_path, global_env=empty_env) == 0
    skill_md = tmp_path / ".agents" / "skills" / "spechatch-hatch" / "SKILL.md"
    assert skill_md.is_file()
    content = skill_md.read_text(encoding="utf-8")
    assert MANAGED_MARKER in content
    assert "hatchskill" in content


def test_optional_blueprint_skill_all_locales_and_add_sync(tmp_path: Path) -> None:
    """000130 (AC-1..AC-3): spechatch-blueprint is optional methodology, localized, and installs via agents add + sync."""
    from spechatch.config import AgentsConfig

    entry = next((e for e in SKILL_CATALOG if e.name == "spechatch-blueprint"), None)
    assert entry is not None
    assert entry.kind == "skill"
    assert entry.tier == "methodology"
    assert "spechatch-blueprint" not in AgentsConfig().skills

    cfg = default_project_config("greenfieldapp")
    for loc in SUPPORTED_LOCALES:
        rendered = render_skill("spechatch-blueprint", cfg, locale=loc)
        assert "name: spechatch-blueprint" in rendered
        assert MANAGED_MARKER in rendered
        assert "greenfieldapp" in rendered
        for token in (
            "spechatch create blueprint",
            "spechatch decisions add",
            "spechatch new epic",
            "spechatch new spec",
            "spechatch_roadmap_sync",
        ):
            assert token in rendered, f"Missing '{token}' in spechatch-blueprint ({loc})"

    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "bpskill"], cwd=tmp_path, global_env=empty_env) == 0
    assert (
        run_cli(["agents", "add", "spechatch-blueprint"], cwd=tmp_path, global_env=empty_env) == 0
    )
    loaded = load_project_config(tmp_path / "spechatch.project.yml")
    assert "spechatch-blueprint" in loaded.agents.skills

    assert run_cli(["agents", "sync"], cwd=tmp_path, global_env=empty_env) == 0
    skill_md = tmp_path / ".agents" / "skills" / "spechatch-blueprint" / "SKILL.md"
    assert skill_md.is_file()
    content = skill_md.read_text(encoding="utf-8")
    assert MANAGED_MARKER in content
    assert "bpskill" in content


def test_core_ask_skill_all_locales_and_sync(tmp_path: Path) -> None:
    """000102 (AC-6): spechatch-ask is core, default, localized across all 5 locales, and syncs cleanly."""
    from spechatch.config import AgentsConfig

    entry = next((e for e in SKILL_CATALOG if e.name == "spechatch-ask"), None)
    assert entry is not None
    assert entry.kind == "skill"
    assert entry.tier == "core"
    assert "spechatch-ask" in AgentsConfig().skills

    cfg = default_project_config("askapp")
    for loc in SUPPORTED_LOCALES:
        rendered = render_skill("spechatch-ask", cfg, locale=loc)
        assert "name: spechatch-ask" in rendered
        assert MANAGED_MARKER in rendered
        assert "askapp" in rendered
        for token in ("spechatch ask", "--locale", "--json", "--offline", "spechatch.dev"):
            assert token in rendered, f"Missing '{token}' in spechatch-ask ({loc})"

    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "asksync"], cwd=tmp_path, global_env=empty_env) == 0
    assert run_cli(["agents", "sync"], cwd=tmp_path, global_env=empty_env) == 0
    skill_md = tmp_path / ".agents" / "skills" / "spechatch-ask" / "SKILL.md"
    assert skill_md.is_file()
    content = skill_md.read_text(encoding="utf-8")
    assert MANAGED_MARKER in content
    assert "asksync" in content


def test_core_search_skill_all_locales_and_sync(tmp_path: Path) -> None:
    """000110 (AC-1..AC-3): spechatch-search is core, default, localized across all 5 locales, and syncs cleanly."""
    from spechatch.config import AgentsConfig

    entry = next((e for e in SKILL_CATALOG if e.name == "spechatch-search"), None)
    assert entry is not None
    assert entry.kind == "skill"
    assert entry.tier == "core"
    assert "spechatch-search" in AVAILABLE_SKILLS
    assert "spechatch-search" in AgentsConfig().skills

    cfg = default_project_config("searchapp")
    for loc in SUPPORTED_LOCALES:
        rendered = render_skill("spechatch-search", cfg, locale=loc)
        assert "name: spechatch-search" in rendered
        assert MANAGED_MARKER in rendered
        assert "searchapp" in rendered
        for token in (
            "spechatch search",
            "--json",
            "--kind",
            "--status",
            "--epic",
            "--section",
            "--limit",
            "spechatch_context",
        ):
            assert token in rendered, f"Missing '{token}' in spechatch-search ({loc})"

    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "searchsync"], cwd=tmp_path, global_env=empty_env) == 0
    assert run_cli(["agents", "sync"], cwd=tmp_path, global_env=empty_env) == 0
    skill_md = tmp_path / ".agents" / "skills" / "spechatch-search" / "SKILL.md"
    assert skill_md.is_file()
    content = skill_md.read_text(encoding="utf-8")
    assert MANAGED_MARKER in content
    assert "searchsync" in content


def test_core_checkpoint_skill_all_locales_and_sync(tmp_path: Path) -> None:
    """000138 (AC-1..AC-3): spechatch-checkpoint is core, default, localized across all 5 locales, and syncs cleanly."""
    from spechatch.config import AgentsConfig

    entry = next((e for e in SKILL_CATALOG if e.name == "spechatch-checkpoint"), None)
    assert entry is not None
    assert entry.kind == "skill"
    assert entry.tier == "core"
    assert "spechatch-checkpoint" in AVAILABLE_SKILLS
    assert "spechatch-checkpoint" in AgentsConfig().skills

    cfg = default_project_config("checkpointapp")
    cfg.paths.constitution_file = "docs/CONSTITUTION.md"
    for loc in SUPPORTED_LOCALES:
        rendered = render_skill("spechatch-checkpoint", cfg, locale=loc)
        assert "name: spechatch-checkpoint" in rendered
        assert MANAGED_MARKER in rendered
        assert "checkpointapp" in rendered
        assert "docs/CONSTITUTION.md" in rendered
        assert "skill.spechatch-checkpoint.body" not in rendered
        for token in (
            "spechatch_context",
            "spechatch status",
            "spechatch board --local",
            "spechatch-driven-development",
            "spechatch_doctor",
            "spechatch doctor",
            "spechatch ping",
            "spechatch serve",
            "spechatch mcp",
            "git status",
            "git branch",
        ):
            assert token in rendered, f"Missing '{token}' in spechatch-checkpoint ({loc})"
        assert "`main`" not in rendered and "`develop`" not in rendered

    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "checkpointsync"], cwd=tmp_path, global_env=empty_env) == 0
    assert run_cli(["agents", "sync"], cwd=tmp_path, global_env=empty_env) == 0
    skill_md = tmp_path / ".agents" / "skills" / "spechatch-checkpoint" / "SKILL.md"
    assert skill_md.is_file()
    content = skill_md.read_text(encoding="utf-8")
    assert MANAGED_MARKER in content
    assert "checkpointsync" in content
    assert run_cli(["agents", "sync", "--dry-run"], cwd=tmp_path, global_env=empty_env) == 0


def test_core_retro_skill_all_locales_and_sync(tmp_path: Path) -> None:
    """000143 (AC-4): spechatch-retro is core, localized across all 5 locales, and syncs cleanly."""
    entry = next((e for e in SKILL_CATALOG if e.name == "spechatch-retro"), None)
    assert entry is not None
    assert entry.kind == "skill"
    assert entry.tier == "core"
    assert "spechatch-retro" in AVAILABLE_SKILLS

    cfg = default_project_config("retroapp")
    for loc in SUPPORTED_LOCALES:
        rendered = render_skill("spechatch-retro", cfg, locale=loc)
        assert "name: spechatch-retro" in rendered
        assert MANAGED_MARKER in rendered
        assert "retroapp" in rendered
        assert "spechatch retro --format json" in rendered
        assert "spechatch lessons add --source-spec" in rendered
        assert "skill.spechatch-retro.body" not in rendered

    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "retrosync"], cwd=tmp_path, global_env=empty_env) == 0
    assert run_cli(["agents", "add", "spechatch-retro"], cwd=tmp_path, global_env=empty_env) == 0
    assert run_cli(["agents", "sync"], cwd=tmp_path, global_env=empty_env) == 0
    skill_md = tmp_path / ".agents" / "skills" / "spechatch-retro" / "SKILL.md"
    assert skill_md.is_file()
    assert MANAGED_MARKER in skill_md.read_text(encoding="utf-8")


def test_all_bundled_skills_generalize_git_branches_and_custom_paths() -> None:
    """BUG-0019 (AC-1, AC-2): No bundled skill hardcodes main/develop or default specs/ paths across all 5 locales."""
    cfg = default_project_config("acme")
    cfg.paths.specs_dir = "custom_specs"
    cfg.paths.decisions_dir = "custom_specs/adrs"
    cfg.paths.lessons_dir = "custom_specs/retro_lessons"
    cfg.paths.constitution_file = "docs/CONSTITUTION.md"
    cfg.paths.roadmap_file = "docs/ROADMAP.md"

    for loc in SUPPORTED_LOCALES:
        for skill_name in AVAILABLE_SKILLS:
            rendered = render_skill(skill_name, cfg, locale=loc)
            assert "`main`" not in rendered and "`develop`" not in rendered, (
                f"Hardcoded GitFlow branch in {skill_name} ({loc})"
            )
            assert "specs/ROADMAP.md" not in rendered, (
                f"Hardcoded specs/ROADMAP.md in {skill_name} ({loc})"
            )
            assert "specs/constitution.md" not in rendered, (
                f"Hardcoded specs/constitution.md in {skill_name} ({loc})"
            )


def test_all_rendered_skills_and_rules_have_valid_yaml_frontmatter(tmp_path: Path) -> None:
    """HF-0014 (AC-1..AC-3): Every rendered skill & rule pack parses cleanly with yaml.safe_load()."""
    import yaml

    def _parse_fm(content: str) -> dict[str, object]:
        assert content.startswith("---\n")
        parts = content.split("---\n", 2)
        assert len(parts) == 3
        parsed = yaml.safe_load(parts[1])
        assert isinstance(parsed, dict)
        return parsed

    for loc in SUPPORTED_LOCALES:
        cfg = default_project_config("yamlcheck", locale=loc)
        for skill in AVAILABLE_SKILLS:
            fm = _parse_fm(render_skill(skill, cfg, locale=loc))
            assert fm.get("name") == skill
            assert isinstance(fm.get("description"), str) and fm["description"]

        for pack in AVAILABLE_RULE_PACKS:
            for filename, content in render_rule_pack(pack, cfg, locale=loc).items():
                fm = _parse_fm(content)
                assert isinstance(fm.get("trigger"), str), f"Missing trigger in {pack}/{filename}"

    # End-to-end sync + dry-run with colon-containing skill summaries (BDD, DDD, hatch)
    empty_env = tmp_path / "empty.env"
    assert run_cli(["init", "--project", "yamlapp"], cwd=tmp_path, global_env=empty_env) == 0
    assert (
        run_cli(
            [
                "agents",
                "add",
                "spechatch-bdd-testing",
                "spechatch-domain-driven-design",
                "spechatch-hatch",
            ],
            cwd=tmp_path,
            global_env=empty_env,
        )
        == 0
    )
    assert run_cli(["agents", "sync"], cwd=tmp_path, global_env=empty_env) == 0
    assert run_cli(["agents", "sync", "--dry-run"], cwd=tmp_path, global_env=empty_env) == 0


def test_v0143_refreshed_skills_rules_constitution_and_blueprint() -> None:
    """000160 (AC-2): Refreshed v0.143.0 capabilities render cleanly across all 5 locales."""
    from spechatch.blueprint import render_builtin_blueprint
    from spechatch.constitution import render_constitution_markdown

    for loc in SUPPORTED_LOCALES:
        cfg = default_project_config("refreshapp", locale=loc)

        sdd = render_skill("spechatch-driven-development", cfg, locale=loc)
        assert "/spechatch-planning-poker" in sdd
        assert "spechatch ci pr-comment" in sdd
        assert "--coverage" in sdd
        assert "changelog=True" in sdd

        review = render_skill("spechatch-review", cfg, locale=loc)
        assert "--coverage" in review
        assert "spechatch lessons list" in review
        assert "spechatch ci pr-comment" in review

        release = render_skill("spechatch-release", cfg, locale=loc)
        assert "--coverage" in release
        assert "changelog=True" in release

        onboard = render_skill("spechatch-onboard", cfg, locale=loc)
        assert "Reports Hub" in onboard
        assert "/spechatch-planning-poker" in onboard
        assert "/spechatch-setup-wizard" in onboard

        triage = render_skill("spechatch-triage", cfg, locale=loc)
        assert "spechatch lessons list" in triage
        assert "error_signature" in triage
        assert "spechatch_spec_lifecycle" in triage

        pr_skill = render_skill("spechatch-pull-request", cfg, locale=loc)
        assert "--coverage" in pr_skill
        assert "spechatch ci pr-comment" in pr_skill

        wizard = render_skill("spechatch-setup-wizard", cfg, locale=loc)
        assert "spechatch-hatch" in wizard
        assert "spechatch-retro" in wizard

        core_rules = render_rule_pack("spechatch-core", cfg, locale=loc)
        lifecycle_rule = core_rules["spechatch-incubator-lifecycle.md"]
        assert "changelog=True" in lifecycle_rule
        assert "lazy-loaded" in lifecycle_rule

        const_md = render_constitution_markdown(cfg)
        assert "LL-*" in const_md
        assert "/spechatch-planning-poker" in const_md
        assert "--coverage" in const_md
        assert "spechatch ci pr-comment" in const_md

        bp_md = render_builtin_blueprint(locale=loc)
        assert "lessons/" in bp_md
        assert "--coverage" in bp_md
        assert "spechatch ci pr-comment" in bp_md


def test_typed_config_and_enhanced_rule_packs_across_locales() -> None:
    """000161 (AC-1): typed-config and enhanced rule packs render cleanly across all 5 locales."""
    for loc in SUPPORTED_LOCALES:
        cfg = default_project_config("cfgapp", locale=loc)

        typed = render_rule_pack("typed-config", cfg, locale=loc)
        assert "spechatch-typed-config.md" in typed
        typed_body = typed["spechatch-typed-config.md"]
        assert "cfgapp" in typed_body
        assert "os.environ" in typed_body and "process.env" in typed_body
        assert ".env.example" in typed_body
        assert "rule.typed-config.body" not in typed_body

        uv_body = render_rule_pack("python-uv", cfg, locale=loc)["spechatch-python-uv.md"]
        assert "uv add" in uv_body and "pyproject.toml" in uv_body

        semver_body = render_rule_pack("always-bump-semver", cfg, locale=loc)[
            "spechatch-always-bump-semver-version.md"
        ]
        assert "changelog=True" in semver_body
        assert "spechatch verify" in semver_body

        tdd_body = render_rule_pack("tdd-first", cfg, locale=loc)["spechatch-tdd-first.md"]
        assert "gitignored" in tdd_body

        rel_body = render_rule_pack("release", cfg, locale=loc)["spechatch-release.md"]
        assert "changelog=True" in rel_body
        assert "spechatch verify" in rel_body

        spec_first = render_rule_pack("spechatch-core", cfg, locale=loc)["spechatch-spec-first.md"]
        assert "spechatch lessons list" in spec_first


def test_zero_cli_workspace_and_spec_ops_skills_all_locales() -> None:
    """000162 (AC-1..AC-3): spechatch-workspace, spechatch-spec-ops & core reflexes render across all 5 locales."""
    for loc in SUPPORTED_LOCALES:
        cfg = default_project_config("zerocli", locale=loc)

        ws = render_skill("spechatch-workspace", cfg, locale=loc)
        assert "name: spechatch-workspace" in ws
        assert "zerocli" in ws
        assert "spechatch config" in ws
        assert "spechatch agents" in ws
        assert "spechatch board" in ws
        assert "spechatch install-hooks" in ws
        assert "spechatch create makefile" in ws
        assert "spechatch setup self-update" in ws
        assert "skill.spechatch-workspace.body" not in ws

        ops = render_skill("spechatch-spec-ops", cfg, locale=loc)
        assert "name: spechatch-spec-ops" in ops
        assert "zerocli" in ops
        assert "spechatch promote" in ops
        assert "spechatch revise" in ops
        assert "spechatch revalidate" in ops
        assert "spechatch resolve" in ops
        assert "spechatch sync" in ops
        assert "spechatch bootstrap" in ops
        assert "skill.spechatch-spec-ops.body" not in ops

        lifecycle = render_rule_pack("spechatch-core", cfg, locale=loc)[
            "spechatch-incubator-lifecycle.md"
        ]
        assert "spechatch resolve" in lifecycle
        assert "spechatch revalidate" in lifecycle


def test_incubator_ops_skill_and_security_hygiene_secret_guardrail_all_locales() -> None:
    """000163 (AC-1..AC-3): Opt-in spechatch-incubator-ops & secret-hygiene guardrail across all 5 locales."""
    from spechatch.config import AgentsConfig

    assert "spechatch-incubator-ops" not in AgentsConfig().skills
    for loc in SUPPORTED_LOCALES:
        cfg = default_project_config("teamapp", locale=loc)

        ops = render_skill("spechatch-incubator-ops", cfg, locale=loc)
        assert "name: spechatch-incubator-ops" in ops
        assert "teamapp" in ops
        assert "spechatch incubator" in ops
        assert "spechatch admin" in ops
        assert "spechatch webhook" in ops
        assert "spechatch healthcheck" in ops
        assert "spechatch secret list" in ops
        assert "spechatch secret put" in ops
        assert "skill.spechatch-incubator-ops.body" not in ops

        sec = render_rule_pack("security-hygiene", cfg, locale=loc)["spechatch-security-hygiene.md"]
        assert "spechatch secret list" in sec
        assert "spechatch secret put" in sec


def test_zero_cli_default_skills_refresh() -> None:
    """000164 (AC-1): AgentsConfig().skills includes Zero-CLI core skills and demotes sync-cursor."""
    from spechatch.config import AgentsConfig

    defaults = AgentsConfig().skills
    for skill in (
        "spechatch-workspace",
        "spechatch-spec-ops",
        "spechatch-pull-request",
        "spechatch-lessons",
    ):
        assert skill in defaults
    assert "spechatch-sync-cursor" not in defaults
    assert "spechatch-sync-cursor" in AVAILABLE_SKILLS
