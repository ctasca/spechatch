from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from spechatch.agents import sync_rules, sync_skills
from spechatch.cli import run_cli
from spechatch.config import (
    ProjectConfig,
    default_project_config,
    render_project_config_yaml,
)
from spechatch.mcp_server import create_mcp_server
from spechatch.specs import SpecError, create_spec, transition_spec_status


def _init_workspace(tmp_path: Path, cfg: ProjectConfig | None = None) -> ProjectConfig:
    project_cfg = cfg or default_project_config("demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(project_cfg), encoding="utf-8"
    )
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    return project_cfg


def test_transition_spec_status_happy_path_and_idempotency(tmp_path: Path) -> None:
    """000124 (AC-1): transition_spec_status updates frontmatter, ROADMAP.md, and is idempotent."""
    cfg = _init_workspace(tmp_path)
    created = create_spec(cfg, tmp_path, kind="spec", title="Sample Feature")
    assert created.status == "draft"

    res = transition_spec_status(cfg, tmp_path, created.id, "in_progress")
    assert res.previous_status == "draft"
    assert res.status == "in_progress"
    assert res.changed is True
    assert res.requires_human_approval is False
    assert res.roadmap_updated is True

    roadmap_text = (tmp_path / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "`in_progress`" in roadmap_text

    # Idempotent transition to same status
    again = transition_spec_status(cfg, tmp_path, created.id, "in_progress")
    assert again.changed is False
    assert again.previous_status == "in_progress"
    assert again.status == "in_progress"


def test_transition_spec_status_validation_guards(tmp_path: Path) -> None:
    """000124 (AC-2): Enforces definitions, by_kind, transitions, and requires_no_ambiguity."""
    cfg = default_project_config("demo")
    cfg.statuses.transitions = {"draft": ["clarified"], "clarified": ["approved", "in_progress"]}
    cfg.statuses.by_kind = {"brainstorm": ["draft", "done"]}
    _init_workspace(tmp_path, cfg)

    spec = create_spec(cfg, tmp_path, kind="spec", title="Guarded Feature")
    bs = create_spec(cfg, tmp_path, kind="brainstorm", title="Idea")

    # Unknown status
    with pytest.raises(SpecError, match="Unknown status"):
        transition_spec_status(cfg, tmp_path, spec.id, "nonexistent")

    # Unknown spec ID
    with pytest.raises(SpecError, match="not found"):
        transition_spec_status(cfg, tmp_path, "999999", "in_progress")

    # Disallowed by kind
    with pytest.raises(SpecError, match="not allowed for kind"):
        transition_spec_status(cfg, tmp_path, bs.id, "in_progress")

    # Disallowed transition edge without force
    with pytest.raises(SpecError, match="not allowed by statuses.transitions"):
        transition_spec_status(cfg, tmp_path, spec.id, "in_progress")

    # Ambiguity guard for clarified
    spec.primary_file.write_text(
        spec.primary_file.read_text(encoding="utf-8") + "\n- [NEEDS CLARIFICATION: timeout?]\n",
        encoding="utf-8",
    )
    with pytest.raises(SpecError, match="NEEDS CLARIFICATION"):
        transition_spec_status(cfg, tmp_path, spec.id, "clarified")

    # Force overrides transition & ambiguity guards
    forced = transition_spec_status(cfg, tmp_path, spec.id, "in_progress", force=True)
    assert forced.status == "in_progress"
    assert forced.changed is True


def test_cli_transition_offline_json_and_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000124 (AC-1, AC-2): `spechatch transition` CLI works offline with --json and validates."""
    cfg = _init_workspace(tmp_path)
    spec = create_spec(cfg, tmp_path, kind="spec", title="CLI Transition")

    rc = run_cli(
        ["transition", spec.id, "approved", "--no-remote", "--json"],
        cwd=tmp_path,
        global_env=tmp_path / "missing.env",
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["spec_id"] == spec.id
    assert payload["previous_status"] == "draft"
    assert payload["status"] == "approved"
    assert payload["changed"] is True
    assert payload["requires_human_approval"] is True
    assert payload["synced_remote"] is False

    bad_rc = run_cli(
        ["transition", spec.id, "bogus", "--no-remote"],
        cwd=tmp_path,
        global_env=tmp_path / "missing.env",
    )
    assert bad_rc == 1
    assert "Unknown status" in capsys.readouterr().err


def test_mcp_spec_lifecycle_transition_and_skill_sync(tmp_path: Path) -> None:
    """000124 (AC-1, AC-3, AC-4): MCP action='transition' works and bundled skills/rules include it."""
    cfg = _init_workspace(tmp_path)
    spec = create_spec(cfg, tmp_path, kind="spec", title="MCP Transition")

    server = create_mcp_server(tmp_path, profile="full")

    def _call(name: str, args: dict[str, Any]) -> dict[str, Any]:
        result = asyncio.run(server.call_tool(name, args))
        if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
            return result[1]
        if isinstance(result, dict):
            return result
        content = getattr(result, "content", result)
        first = content[0]
        parsed = json.loads(getattr(first, "text", str(first)))
        assert isinstance(parsed, dict)
        return parsed

    res = _call(
        "spechatch_spec_lifecycle",
        {"action": "transition", "spec_id": spec.id, "status": "in_progress", "remote": False},
    )
    assert res["spec_id"] == spec.id
    assert res["previous_status"] == "draft"
    assert res["status"] == "in_progress"
    assert res["changed"] is True
    assert res["synced_remote"] is False

    with pytest.raises(Exception) as exc_info:
        _call(
            "spechatch_spec_lifecycle",
            {"action": "transition", "spec_id": spec.id, "remote": False},
        )
    err_detail = str(exc_info.value.__cause__ or exc_info.value)
    assert "Parameter 'status' is required" in err_detail

    # Verify bundled skill & lifecycle rule contain transition guidance (AC-4)
    sync_skills(cfg, tmp_path)
    sync_rules(cfg, tmp_path)
    sdd_skill = (tmp_path / ".agents/skills/spechatch-driven-development/SKILL.md").read_text(
        encoding="utf-8"
    )
    lifecycle_rule = (tmp_path / ".agents/rules/spechatch-incubator-lifecycle.md").read_text(
        encoding="utf-8"
    )
    assert 'action="transition"' in sdd_skill
    assert "spechatch transition" in sdd_skill
    assert 'action="transition"' in lifecycle_rule
    assert "spechatch transition" in lifecycle_rule
