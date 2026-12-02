from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from spechatch.config import default_project_config
from spechatch.specs import SpecError, create_spec, discover_specs


def test_create_multi_artifact_and_single_file_specs(tmp_path: Path) -> None:
    cfg = default_project_config("demo")

    spec1 = create_spec(
        cfg,
        tmp_path,
        kind="spec",
        title="Auth Middleware",
        version="0.1.0",
        authors=["alice"],
        now=datetime(2026, 11, 27, 14, 30),
    )
    assert spec1.id == "000001"
    assert spec1.version == "0.1.0"
    assert spec1.created == "2026-11-27 14:30"
    assert spec1.updated == "2026-11-27 14:30"
    assert spec1.path == tmp_path / "specs" / "000001-auth-middleware"
    assert (spec1.path / "specification.md").is_file()
    assert (spec1.path / "plan.md").is_file()
    assert (spec1.path / "tasks.md").is_file()
    assert spec1.tasks_done == 0
    assert spec1.tasks_total == 2
    assert len(spec1.content_hash) == 16

    # Second spec advances global counter
    spec2 = create_spec(cfg, tmp_path, kind="spec", title="Rate Limiting")
    assert spec2.id == "000002"

    # Dedicated per-kind counters for epic, bugfix, hotfix
    epic = create_spec(cfg, tmp_path, kind="epic", title="Auth v2")
    assert epic.id == "E-0001"
    assert (epic.path / "EPIC.md").is_file()

    bug = create_spec(cfg, tmp_path, kind="bugfix", title="Fix Token Expiry")
    assert bug.id == "BUG-0001"
    assert bug.path == tmp_path / "specs" / "bugfixes" / "BUG-0001-fix-token-expiry.md"
    assert bug.path.is_file()

    hotfix = create_spec(cfg, tmp_path, kind="hotfix", title="Patch Crash")
    assert hotfix.id == "HF-0001"
    assert hotfix.path == tmp_path / "specs" / "hotfixes" / "HF-0001-patch-crash.md"

    discovered, errors = discover_specs(cfg, tmp_path)
    assert errors == []
    assert {s.id for s in discovered} == {"000001", "000002", "E-0001", "BUG-0001", "HF-0001"}


def test_offline_draft_id_and_deduplication(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    dt = datetime(2026, 11, 27, 15, 0)

    first = create_spec(cfg, tmp_path, kind="bugfix", title="Login Race", offline=True, now=dt)
    second = create_spec(cfg, tmp_path, kind="bugfix", title="Login Race", offline=True, now=dt)
    assert first.id == "DRAFT-20261127-login-race"
    assert second.id == "DRAFT-20261127-login-race-2"


def test_custom_template_override(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    override_dir = tmp_path / ".spechatch" / "templates"
    override_dir.mkdir(parents=True)
    (override_dir / "bugfix.md").write_text(
        '---\nid: "{id}"\nkind: {kind}\ntitle: {title}\nstatus: {status}\n---\n# Custom Bug {id}\n',
        encoding="utf-8",
    )

    bug = create_spec(cfg, tmp_path, kind="bugfix", title="Custom Override")
    content = bug.primary_file.read_text(encoding="utf-8")
    assert "# Custom Bug BUG-0001" in content


def test_unknown_kind_raises_spec_error(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    with pytest.raises(SpecError, match="Unknown spec kind"):
        create_spec(cfg, tmp_path, kind="unknown", title="Nope")


def test_override_template_safe_double_braces_with_json_code_block(tmp_path: Path) -> None:
    cfg = default_project_config("demo")
    tpl_dir = tmp_path / ".spechatch" / "templates"
    tpl_dir.mkdir(parents=True)
    (tpl_dir / "bugfix.md").write_text(
        "---\nid: {{id}}\nkind: {{kind}}\ntitle: {{title}}\nstatus: {{status}}\n---\n\n"
        "# Safe Bug {{id}} — {{title}}\n\n"
        '```json\n{"example": "braces", "nested": {"ok": true}}\n```\n',
        encoding="utf-8",
    )

    rec = create_spec(cfg, tmp_path, kind="bugfix", title="JSON Safe")
    content = rec.primary_file.read_text(encoding="utf-8")
    assert "# Safe Bug BUG-0001 — JSON Safe" in content
    assert '{"example": "braces", "nested": {"ok": true}}' in content
