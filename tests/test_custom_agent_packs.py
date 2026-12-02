from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.agents import (
    MANAGED_MARKER,
    discover_custom_packs,
    list_catalog,
    render_rule_pack,
    render_skill,
)
from spechatch.cli import run_cli
from spechatch.config import (
    default_project_config,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.secrets import local_secrets_path, put_secret


def _write_custom_skill(pack_dir: Path, name: str, body: str) -> Path:
    skill_md = pack_dir / "skills" / name / "SKILL.md"
    skill_md.parent.mkdir(parents=True, exist_ok=True)
    skill_md.write_text(body, encoding="utf-8")
    return skill_md


def test_repo_local_custom_skill_and_single_and_multi_file_rule_packs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = default_project_config("acme")
    cfg.agents.targets = ["antigravity", "cursor", "claude", "codex"]
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )

    pack_dir = tmp_path / ".spechatch" / "packs"
    _write_custom_skill(
        pack_dir,
        "acme-deploy",
        "---\nname: acme-deploy\ndescription: Deploy {{project}} safely\n---\n# Deploy {{project}}\n",
    )

    # Single-file custom rule pack
    single_rule = pack_dir / "rules" / "fastapi-team.md"
    single_rule.parent.mkdir(parents=True, exist_ok=True)
    single_rule.write_text(
        "---\ntrigger: always_on\ndescription: FastAPI team conventions\n---\nUse Pydantic in {{project}}.\n",
        encoding="utf-8",
    )

    # Multi-file custom rule pack directory
    multi_dir = pack_dir / "rules" / "react-stack"
    multi_dir.mkdir(parents=True, exist_ok=True)
    (multi_dir / "redux-only.md").write_text(
        "---\ntrigger: always_on\ndescription: React Redux rules\n---\nNever use useState in {{project}}.\n",
        encoding="utf-8",
    )
    (multi_dir / "tanstack-query.md").write_text(
        "---\ntrigger: always_on\n---\nUse TanStack Query in {{project}}.\n",
        encoding="utf-8",
    )

    # Catalog --tier custom shows all 3 custom items
    assert run_cli(["agents", "catalog", "--tier", "custom"], cwd=tmp_path) == 0
    cat_out = capsys.readouterr().out
    assert "acme-deploy" in cat_out
    assert "fastapi-team" in cat_out
    assert "react-stack" in cat_out
    assert "spechatch-core" not in cat_out

    # Add & sync all 3 across all 4 targets
    assert (
        run_cli(
            ["agents", "add", "acme-deploy", "fastapi-team", "react-stack", "--sync"],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()

    antigravity_skill = (tmp_path / ".agents" / "skills" / "acme-deploy" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert MANAGED_MARKER in antigravity_skill
    assert "# Deploy acme" in antigravity_skill
    assert (tmp_path / ".claude" / "skills" / "acme-deploy" / "SKILL.md").is_file()

    assert (tmp_path / ".agents" / "rules" / "fastapi-team.md").is_file()
    assert (tmp_path / ".cursor" / "rules" / "fastapi-team.mdc").is_file()
    assert (tmp_path / ".agents" / "rules" / "redux-only.md").is_file()
    assert (tmp_path / ".agents" / "rules" / "tanstack-query.md").is_file()
    claude_md = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    agents_md = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "Never use useState in acme." in claude_md
    assert "Use TanStack Query in acme." in agents_md

    # List reports synced
    assert run_cli(["agents", "list"], cwd=tmp_path) == 0
    list_out = capsys.readouterr().out
    assert "acme-deploy" in list_out
    assert "fastapi-team.md" in list_out
    assert "drifted" not in list_out

    # Remove custom pack
    assert run_cli(["agents", "remove", "fastapi-team"], cwd=tmp_path) == 0
    reloaded = load_project_config(tmp_path / "spechatch.project.yml")
    assert "fastapi-team" not in reloaded.agents.rule_packs


def test_external_shared_pack_dir_and_builtin_override(tmp_path: Path) -> None:
    repo = tmp_path / "app"
    shared = tmp_path / "company-packs"
    repo.mkdir()
    shared.mkdir()

    # Custom pack overrides built-in `python-uv` rule pack
    override_rule = shared / "rules" / "python-uv.md"
    override_rule.parent.mkdir(parents=True, exist_ok=True)
    override_rule.write_text(
        "---\ntrigger: always_on\ndescription: Company Python override\n---\nCompany custom uv rule for {{project}}.\n",
        encoding="utf-8",
    )

    cfg = default_project_config("billing")
    cfg.agents.pack_dirs = [".spechatch/packs", str(shared)]

    skills, packs = discover_custom_packs(cfg, repo)
    assert skills == {}
    assert "python-uv" in packs

    rendered = render_rule_pack("python-uv", cfg, cwd=repo)
    assert "python-uv.md" in rendered
    assert "Company custom uv rule for billing." in rendered["python-uv.md"]

    # Catalog replaces built-in python-uv entry with custom override
    entries = [
        e
        for e in list_catalog(kind_filter="rule_pack", config=cfg, cwd=repo)
        if e.name == "python-uv"
    ]
    assert len(entries) == 1
    assert entries[0].tier == "custom"
    assert entries[0].summary == "Company Python override"

    # Built-in fallback still works when cwd is None
    builtin = render_skill("spechatch-code-review", cfg)
    assert "Code Review Skill" in builtin


def test_local_spechatch_gitignore_unignores_packs_and_upgrades_old_auto_file(
    tmp_path: Path,
) -> None:
    local_env = local_secrets_path(tmp_path)
    put_secret("API_KEY", "shk_test_1234", path=local_env)

    gitignore = (tmp_path / ".spechatch" / ".gitignore").read_text(encoding="utf-8")
    assert "!templates/" in gitignore
    assert "!packs/" in gitignore
    assert "!packs/**" in gitignore
    assert "\n*\n" in gitignore

    # Simulate an older auto-generated .spechatch/.gitignore without !packs/
    (tmp_path / ".spechatch" / ".gitignore").write_text(
        "# Created by spechatch automatically.\n*\n!templates/\n!templates/**\n",
        encoding="utf-8",
    )
    put_secret("AUTHOR", "alice", path=local_env)
    upgraded = (tmp_path / ".spechatch" / ".gitignore").read_text(encoding="utf-8")
    assert "!packs/" in upgraded
    assert "!packs/**" in upgraded
