from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.specs import SpecError, create_spec, parse_frontmatter, promote_spec
from spechatch.verify import verify_repository


def _setup_repo(tmp_path: Path) -> Path:
    cfg = default_project_config("demo")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    (tmp_path / "specs").mkdir(exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    return tmp_path


def test_promote_brainstorm_to_spec(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    cfg = default_project_config("demo")
    bs = create_spec(cfg, repo, kind="brainstorm", title="Plugin Marketplace", authors=["alice"])
    assert bs.id == "BS-0001"

    updated_src, target = promote_spec(cfg, repo, "BS-0001", version="0.2.0")
    assert updated_src.id == "BS-0001"
    assert updated_src.status == "done"
    assert target.id == "000001"
    assert target.kind == "spec"
    assert target.title == "Plugin Marketplace"
    assert target.version == "0.2.0"
    assert target.authors == ["alice"]

    src_fm, src_body = parse_frontmatter(updated_src.primary_file.read_text(encoding="utf-8"))
    assert src_fm is not None
    assert src_fm["promoted_to"] == "000001"
    assert "Promoted to `000001`" in src_body

    tgt_fm, tgt_body = parse_frontmatter(target.primary_file.read_text(encoding="utf-8"))
    assert tgt_fm is not None
    assert tgt_fm["promoted_from"] == "BS-0001"
    assert "## Origin" in tgt_body
    assert "BS-0001" in tgt_body


def test_promote_nice_to_have_to_epic(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    cfg = default_project_config("demo")
    nth = create_spec(cfg, repo, kind="nice-to-have", title="Dark Mode Theme")
    assert nth.id == "NTH-0001"

    updated_src, target = promote_spec(
        cfg, repo, "NTH-0001", to_kind="epic", title="Full Theme System"
    )
    assert updated_src.status == "done"
    assert target.id == "E-0001"
    assert target.kind == "epic"
    assert target.title == "Full Theme System"


def test_promote_guards_non_promotable_and_double_promote(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    cfg = default_project_config("demo")
    spec = create_spec(cfg, repo, kind="spec", title="Regular Feature")
    with pytest.raises(SpecError, match="cannot be promoted"):
        promote_spec(cfg, repo, spec.id)

    bs = create_spec(cfg, repo, kind="brainstorm", title="Caching Ideas")
    promote_spec(cfg, repo, bs.id)

    with pytest.raises(SpecError, match="already promoted"):
        promote_spec(cfg, repo, bs.id)

    # --force allows promoting again
    _, second = promote_spec(cfg, repo, bs.id, force=True, title="Caching Phase 2")
    assert second.id == "000003"


def test_cli_promote_syncs_roadmap_and_passes_verify(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _setup_repo(tmp_path)
    assert run_cli(["new", "brainstorm", "CLI Ergonomics"], cwd=repo) == 0
    capsys.readouterr()

    rc = run_cli(["promote", "BS-0001", "--version", "0.3.0"], cwd=repo)
    assert rc == 0
    out = capsys.readouterr().out
    assert "Promoted brainstorm BS-0001 -> spec 000001" in out

    roadmap = (repo / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "BS-0001" in roadmap
    assert "000001" in roadmap

    cfg = default_project_config("demo")
    report = verify_repository(cfg, repo)
    assert report.passed, f"Unexpected verify findings: {report.findings}"


def test_mcp_toolset_promote(tmp_path: Path) -> None:
    repo = _setup_repo(tmp_path)
    assert run_cli(["new", "nice-to-have", "JSON Export"], cwd=repo) == 0

    toolset = SpechatchMCPToolset(repo, global_env=tmp_path / "missing.env")
    res = toolset.promote(spec_id="NTH-0001", version="0.4.0", remote=False)
    assert "error" not in res
    assert res["source_id"] == "NTH-0001"
    assert res["source_status"] == "done"
    assert res["id"] == "000001"
    assert res["kind"] == "spec"


def test_cli_promote_remote_passes_local_high_water_mark(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _setup_repo(tmp_path)
    assert run_cli(["new", "spec", "First Spec"], cwd=repo) == 0
    assert run_cli(["new", "spec", "Second Spec"], cwd=repo) == 0
    assert run_cli(["new", "brainstorm", "Remote Promote Idea"], cwd=repo) == 0

    captured: dict[str, object] = {}

    def fake_allocate_id(self: object, project_slug: str, **kwargs: object) -> dict[str, object]:
        captured["project_slug"] = project_slug
        captured.update(kwargs)
        start = int(kwargs["start"])  # type: ignore[call-overload]
        return {"id": f"{start:06d}", "counter_name": kwargs["counter_name"], "reused": False}

    def fake_upsert_roadmap(self: object, project_slug: str, **kwargs: object) -> dict[str, object]:
        return {"spec_id": kwargs.get("spec_id")}

    from spechatch.client import IncubatorClient

    monkeypatch.setattr(IncubatorClient, "allocate_id", fake_allocate_id)
    monkeypatch.setattr(IncubatorClient, "upsert_roadmap", fake_upsert_roadmap)

    rc = run_cli(
        ["promote", "BS-0001", "--to", "spec", "--remote"],
        cwd=repo,
        global_env=tmp_path / "missing.env",
    )
    assert rc == 0
    assert captured["start"] == 3
