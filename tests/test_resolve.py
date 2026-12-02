from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import default_project_config, render_project_config_yaml
from spechatch.specs import create_spec, discover_specs
from spechatch.verify import verify_repository


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    cfg = default_project_config("demo")
    (repo / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8", newline="\n"
    )
    assert run_cli(["constitute"], cwd=repo) == 0
    return repo


def test_resolve_clean_repo_is_noop(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _init_repo(tmp_path)
    assert run_cli(["new", "spec", "Auth"], cwd=repo) == 0
    assert run_cli(["roadmap", "sync"], cwd=repo) == 0
    capsys.readouterr()

    assert run_cli(["resolve"], cwd=repo) == 0
    out = capsys.readouterr().out
    assert "No duplicate spec IDs or roadmap conflicts found." in out


def test_resolve_regenerates_conflicted_roadmap(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _init_repo(tmp_path)
    assert run_cli(["new", "spec", "Auth"], cwd=repo) == 0
    assert run_cli(["roadmap", "sync"], cwd=repo) == 0

    roadmap = repo / "specs" / "ROADMAP.md"
    roadmap.write_text(
        "# Roadmap\n<<<<<<< HEAD\n| `000001` | A |\n=======\n| `000001` | B |\n>>>>>>> feat\n",
        encoding="utf-8",
        newline="\n",
    )
    capsys.readouterr()

    assert run_cli(["resolve"], cwd=repo) == 0
    out = capsys.readouterr().out
    assert "conflict markers cleared" in out
    assert "<<<<<<<" not in roadmap.read_text(encoding="utf-8")

    cfg = default_project_config("demo")
    report = verify_repository(cfg, repo)
    assert report.passed, f"Unexpected verify findings: {report.findings}"


def test_resolve_renumbers_duplicate_spec_ids_and_honors_keep_and_dry_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _init_repo(tmp_path)
    cfg = default_project_config("demo")

    # Create two specs colliding on 000001 (simulating two offline branches merged together)
    s1 = create_spec(
        cfg, repo, kind="spec", title="Auth", explicit_id="000001", now=datetime(2026, 12, 1, 9, 0)
    )
    # Manually create second directory with duplicate ID 000001 and later created timestamp
    dup_dir = repo / "specs" / "000001-search"
    dup_dir.mkdir(parents=True)
    (dup_dir / "specification.md").write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Search\n"
        "status: draft\n"
        "created: '2026-12-01 10:30'\n"
        "updated: '2026-12-01 10:30'\n"
        "---\n\n# 000001 — Search\n",
        encoding="utf-8",
        newline="\n",
    )
    (dup_dir / "plan.md").write_text("# 000001 — Plan\n", encoding="utf-8", newline="\n")
    (dup_dir / "tasks.md").write_text(
        "# 000001 — Tasks\n- [ ] Task\n", encoding="utf-8", newline="\n"
    )

    # Dry-run with --keep on the later spec (000001-search) previews without modifying disk
    capsys.readouterr()
    assert (
        run_cli(["resolve", "--dry-run", "--keep", "specs/000001-search", "--json"], cwd=repo) == 0
    )
    dry_data = json.loads(capsys.readouterr().out)
    assert dry_data["dry_run"] is True
    assert len(dry_data["renumbered"]) == 1
    assert dry_data["renumbered"][0]["old_path"] == "specs/000001-auth"
    assert dry_data["renumbered"][0]["new_id"] == "000002"
    assert s1.path.is_dir() and dup_dir.is_dir()  # untouched by --dry-run

    # Real resolve without --keep keeps earliest (000001-auth) and renumbers 000001-search -> 000002
    assert run_cli(["resolve"], cwd=repo) == 0
    out = capsys.readouterr().out
    assert "Renumbered duplicate 000001 -> 000002" in out
    assert not dup_dir.exists()
    assert (repo / "specs" / "000002-search" / "specification.md").is_file()

    specs, errors = discover_specs(cfg, repo)
    assert errors == []
    assert [s.id for s in specs] == ["000001", "000002"]
    assert verify_repository(cfg, repo).passed


def test_resolve_leaves_prose_conflicts_untouched_and_exits_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _init_repo(tmp_path)
    assert run_cli(["new", "spec", "Billing"], cwd=repo) == 0
    spec_file = repo / "specs" / "000001-billing" / "specification.md"
    original = spec_file.read_text(encoding="utf-8")
    conflicted = original + "\n<<<<<<< HEAD\nOption A\n=======\nOption B\n>>>>>>> branch\n"
    spec_file.write_text(conflicted, encoding="utf-8", newline="\n")
    capsys.readouterr()

    rc = run_cli(["resolve"], cwd=repo)
    assert rc == 1
    err = capsys.readouterr().err
    assert "specs/000001-billing/specification.md" in err
    assert spec_file.read_text(encoding="utf-8") == conflicted
