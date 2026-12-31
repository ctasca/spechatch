"""Regression tests for BUG-0022: reject duplicate YAML frontmatter keys & atomic version on transition."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.specs import discover_specs, parse_frontmatter, transition_spec_status
from spechatch.verify import verify_repository


def _setup_repo(tmp_path: Path) -> Path:
    empty_env = tmp_path / "empty.env"
    repo = tmp_path / "repo"
    repo.mkdir()
    assert run_cli(["init", "--project", "demo"], cwd=repo, global_env=empty_env) == 0
    assert run_cli(["constitute"], cwd=repo, global_env=empty_env) == 0
    assert run_cli(["roadmap", "sync", "--local"], cwd=repo, global_env=empty_env) == 0
    return repo


def test_ac1_duplicate_frontmatter_keys_rejected_by_parser_and_verify(tmp_path: Path) -> None:
    """AC-1: Duplicate YAML frontmatter keys fail parse_frontmatter, discover_specs, and verify."""
    bad_md = """---
id: HF-0035
kind: hotfix
title: Duplicate Version Key
status: done
version: 0.139.2
version: 0.139.2
tests:
  required: false
---
# HF-0035
"""
    with pytest.raises(yaml.YAMLError, match="Duplicate frontmatter key 'version'"):
        parse_frontmatter(bad_md)

    repo = _setup_repo(tmp_path)
    config = load_project_config(repo / "spechatch.project.yml")
    hf_dir = repo / "specs" / "hotfixes"
    hf_dir.mkdir(parents=True, exist_ok=True)
    (hf_dir / "HF-0001-dup-key.md").write_text(bad_md, encoding="utf-8")

    specs, errors = discover_specs(config, repo)
    assert specs == []
    assert any("Duplicate frontmatter key 'version'" in err for err in errors)

    report = verify_repository(config, repo, check_roadmap=False)
    assert report.passed is False
    assert any("Duplicate frontmatter key 'version'" in f.message for f in report.findings)


def test_ac2_atomic_version_on_transition_api_and_cli(tmp_path: Path) -> None:
    """AC-2: transition_spec_status and `spechatch transition --version` write a single version atomically."""
    repo = _setup_repo(tmp_path)
    empty_env = tmp_path / "empty.env"
    config = load_project_config(repo / "spechatch.project.yml")

    # Create a hotfix in in_review without version:
    hf_dir = repo / "specs" / "hotfixes"
    hf_dir.mkdir(parents=True, exist_ok=True)
    hf_file = hf_dir / "HF-0001-sample.md"
    hf_file.write_text(
        """---
id: HF-0001
kind: hotfix
title: Sample Hotfix
status: in_review
created: 2026-12-31 10:00
updated: 2026-12-31 10:00
tests:
  required: false
---
# HF-0001
""",
        encoding="utf-8",
    )

    result = transition_spec_status(config, repo, "HF-0001", "done", version="0.139.2")
    assert result.status == "done"
    assert result.spec.version == "0.139.2"
    raw = hf_file.read_text(encoding="utf-8")
    assert raw.count("version:") == 1
    assert "version: 0.139.2" in raw

    # Updating version via CLI `spechatch transition --version` replaces without duplicating
    rc = run_cli(
        ["transition", "HF-0001", "done", "--version", "0.139.3", "--local"],
        cwd=repo,
        global_env=empty_env,
    )
    assert rc == 0
    raw2 = hf_file.read_text(encoding="utf-8")
    assert raw2.count("version:") == 1
    assert "version: 0.139.3" in raw2
    fm, _ = parse_frontmatter(raw2)
    assert fm is not None and fm["version"] == "0.139.3"


def test_ac3_mcp_lifecycle_transition_supports_atomic_version(tmp_path: Path) -> None:
    """AC-3: spechatch_spec_lifecycle(action='transition', version=...) writes version atomically."""
    repo = _setup_repo(tmp_path)
    empty_env = tmp_path / "empty.env"
    hf_dir = repo / "specs" / "hotfixes"
    hf_dir.mkdir(parents=True, exist_ok=True)
    hf_file = hf_dir / "HF-0002-mcp.md"
    hf_file.write_text(
        """---
id: HF-0002
kind: hotfix
title: MCP Atomic Transition
status: in_review
created: 2026-12-31 10:00
updated: 2026-12-31 10:00
tests:
  required: false
---
# HF-0002
""",
        encoding="utf-8",
    )

    toolset = SpechatchMCPToolset(cwd=repo, global_env=empty_env)
    res = toolset.transition(spec_id="HF-0002", status="done", version="0.140.0", remote=False)
    assert "error" not in res
    assert res["status"] == "done"
    assert res["version"] == "0.140.0"

    raw = hf_file.read_text(encoding="utf-8")
    assert raw.count("version:") == 1
    assert "version: 0.140.0" in raw
    roadmap = (repo / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "`0.140.0`" in roadmap
