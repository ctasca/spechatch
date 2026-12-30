"""Tests for spec 000155: structured expected/current drift output, commit SHAs, and live invariants."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from spechatch.cli import run_cli
from spechatch.config import ProjectConfig, load_project_config
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.roadmap import render_roadmap, sync_roadmap
from spechatch.specs import compute_content_hash, discover_specs, validate_spec_frontmatter
from spechatch.understand import render_understanding_report, understand_spec
from spechatch.verify import verify_repository


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_git_repo(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "dev@example.com")
    _git(tmp_path, "config", "user.name", "SpecHatch Dev")


def _write_minimal_project(
    tmp_path: Path,
    *,
    changelog_auto_sync: bool = False,
    live_spec_drift: bool = False,
) -> ProjectConfig:
    (tmp_path / "spechatch.project.yml").write_text(
        f"""schema_version: 1
project: demo
mode: strict
paths:
  specs_dir: specs
  roadmap_file: specs/ROADMAP.md
  constitution_file: specs/constitution.md
  changelog_file: CHANGELOG.md
changelog:
  auto_sync: {str(changelog_auto_sync).lower()}
verify:
  live_spec_drift: {str(live_spec_drift).lower()}
""",
        encoding="utf-8",
    )
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Constitution\n", encoding="utf-8")
    return load_project_config(tmp_path / "spechatch.project.yml")


def _write_spec(
    tmp_path: Path,
    spec_id: str,
    slug: str,
    *,
    status: str = "done",
    version: str | None = "1.0.0",
    invariant: bool = False,
    depends_on: list[str] | None = None,
    upstream_hashes: dict[str, str] | None = None,
    files: list[str] | None = None,
    scope: list[str] | None = None,
    body: str = "## 1. Intent & Problem\n\nKeep README concise.\n",
) -> Path:
    spec_dir = tmp_path / "specs" / f"{spec_id}-{slug}"
    spec_dir.mkdir(parents=True, exist_ok=True)
    fm_lines = [
        "---",
        f"id: '{spec_id}'",
        "kind: spec",
        f"title: Spec {spec_id} Title",
        f"status: {status}",
    ]
    if version:
        fm_lines.append(f"version: {version}")
    if invariant:
        fm_lines.append("invariant: true")
    if depends_on:
        fm_lines.append("depends_on:")
        for dep in depends_on:
            fm_lines.append(f"  - '{dep}'")
    if upstream_hashes:
        fm_lines.append("upstream_hashes:")
        for k, v in upstream_hashes.items():
            fm_lines.append(f"  '{k}': '{v}'")
    if files:
        fm_lines.append("files:")
        for f in files:
            fm_lines.append(f"  - {f}")
    if scope:
        fm_lines.append("scope:")
        for pat in scope:
            fm_lines.append(f"  - {pat}")
    fm_lines.extend(["tests:", "  required: false", "---", f"# {spec_id}", "", body])
    spec_file = spec_dir / "specification.md"
    spec_file.write_text("\n".join(fm_lines), encoding="utf-8")
    return spec_file


def test_ac1_roadmap_drift_structured_fields_cli_json_and_mcp(
    tmp_path: Path, capsys: object
) -> None:
    """AC-1: roadmap_drift populates expected/current hashes, report HEAD commit, and CLI/MCP output."""
    _init_git_repo(tmp_path)
    config = _write_minimal_project(tmp_path)
    _write_spec(tmp_path, "000001", "initial-feature")
    sync_roadmap(config, tmp_path)
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "initial")

    # Add a second spec and commit without running roadmap sync -> omission drift
    _write_spec(tmp_path, "000002", "second-feature")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "add second spec without roadmap sync")
    head_sha = _git(tmp_path, "rev-parse", "--short", "HEAD")

    report = verify_repository(config, tmp_path, check_roadmap=True)
    assert report.passed is False
    assert report.commit == head_sha

    roadmap_findings = [f for f in report.findings if f.code == "roadmap_drift"]
    assert len(roadmap_findings) == 1
    rf = roadmap_findings[0]
    assert rf.expected is not None and rf.expected.startswith("sha256:")
    assert rf.current is not None and rf.current.startswith("sha256:")
    assert "(diff:" in rf.current
    assert rf.expected != rf.current
    assert rf.commit is None  # omission drift uses report-level HEAD

    # CLI terminal output includes indented detail line and summary commit
    rc = run_cli(["verify"], cwd=tmp_path)
    assert rc == 1
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert f"expected={rf.expected} | current={rf.current}" in captured.out
    assert f"commit={head_sha}" in captured.out

    # CLI --json output exposes commit + expected/current
    rc_json = run_cli(["verify", "--json"], cwd=tmp_path)
    assert rc_json == 1
    captured_json = capsys.readouterr()  # type: ignore[attr-defined]
    payload = json.loads(captured_json.out)
    assert payload["commit"] == head_sha
    json_rf = next(f for f in payload["findings"] if f["code"] == "roadmap_drift")
    assert json_rf["expected"] == rf.expected
    assert json_rf["current"] == rf.current
    assert json_rf["commit"] is None

    # MCP spechatch_verify returns the same structured fields
    toolset = SpechatchMCPToolset(cwd=tmp_path)
    mcp_payload = toolset.verify(check_roadmap=True)
    assert mcp_payload["commit"] == head_sha
    mcp_rf = next(f for f in mcp_payload["findings"] if f["code"] == "roadmap_drift")
    assert mcp_rf["expected"] == rf.expected
    assert mcp_rf["current"] == rf.current
    assert mcp_rf["commit"] is None


def test_ac2_upstream_needs_revalidation_committed_and_uncommitted(tmp_path: Path) -> None:
    """AC-2: upstream_needs_revalidation populates expected/current hashes and offending commit SHA."""
    _init_git_repo(tmp_path)
    config = _write_minimal_project(tmp_path)
    up_file = _write_spec(tmp_path, "000001", "upstream-contract", body="## 1. Intent\n\nv1\n")
    up_hash_v1 = compute_content_hash(up_file.parent)
    _write_spec(
        tmp_path,
        "000002",
        "downstream-consumer",
        depends_on=["000001"],
        upstream_hashes={"000001": up_hash_v1},
    )
    sync_roadmap(config, tmp_path)
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "initial synced pair")

    # Modify upstream spec and commit -> finding.commit equals upstream's commit SHA
    _write_spec(tmp_path, "000001", "upstream-contract", body="## 1. Intent\n\nv2 changed\n")
    up_hash_v2 = compute_content_hash(up_file.parent)
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "change upstream contract")
    upstream_sha = _git(tmp_path, "rev-parse", "--short", "HEAD")

    report = verify_repository(config, tmp_path, check_roadmap=False)
    stale_findings = [f for f in report.findings if f.code == "upstream_needs_revalidation"]
    assert len(stale_findings) == 1
    sf = stale_findings[0]
    assert sf.expected == f"000001={up_hash_v1}"
    assert sf.current == f"000001={up_hash_v2}"
    assert sf.commit == upstream_sha

    # Modify upstream spec in working tree (uncommitted) -> finding.commit == "uncommitted"
    _write_spec(tmp_path, "000001", "upstream-contract", body="## 1. Intent\n\nv3 dirty\n")
    report_dirty = verify_repository(config, tmp_path, check_roadmap=False)
    sf_dirty = next(f for f in report_dirty.findings if f.code == "upstream_needs_revalidation")
    assert sf_dirty.commit == "uncommitted"


def test_ac3_spec_drift_and_living_spec_drift_structured_fields(tmp_path: Path) -> None:
    """AC-3: spec_drift and living_spec_drift populate expected/current with commit=None."""
    _init_git_repo(tmp_path)
    config = _write_minimal_project(tmp_path, live_spec_drift=True)
    _write_spec(
        tmp_path,
        "000001",
        "owned-file-spec",
        status="done",
        files=["src/owned.py"],
    )
    _write_spec(
        tmp_path,
        "000002",
        "scoped-spec",
        status="done",
        scope=["src/scoped/**"],
    )
    (tmp_path / "src" / "scoped").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "owned.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "src" / "scoped" / "mod.py").write_text("y = 1\n", encoding="utf-8")
    sync_roadmap(config, tmp_path)
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "baseline")
    head_sha = _git(tmp_path, "rev-parse", "--short", "HEAD")

    report = verify_repository(
        config,
        tmp_path,
        check_roadmap=False,
        changed_files=["src/owned.py", "src/scoped/mod.py"],
    )
    assert report.commit == head_sha
    by_code = {f.code: f for f in report.findings}
    assert "spec_drift" in by_code
    assert by_code["spec_drift"].expected == "spec revision or new spec in diff"
    assert by_code["spec_drift"].current == "changed 'src/owned.py' without spec update"
    assert by_code["spec_drift"].commit is None

    assert "living_spec_drift" in by_code
    assert by_code["living_spec_drift"].expected == "spec revision or new spec in diff"
    assert by_code["living_spec_drift"].current == "changed 'src/scoped/mod.py' without spec update"
    assert by_code["living_spec_drift"].commit is None


def test_ac4_non_git_directory_fails_open(tmp_path: Path) -> None:
    """AC-4: Non-Git directory succeeds cleanly with commit=None."""
    config = _write_minimal_project(tmp_path)
    _write_spec(tmp_path, "000001", "no-git-spec")
    # Leave ROADMAP.md missing so we also exercise current == "missing"
    report = verify_repository(config, tmp_path, check_roadmap=True)
    assert report.commit is None
    rf = next(f for f in report.findings if f.code == "roadmap_drift")
    assert rf.expected is not None and rf.expected.startswith("sha256:")
    assert rf.current is not None and rf.current.startswith("missing")
    assert rf.commit is None


def test_ac5_invariant_frontmatter_validation_and_discovery(tmp_path: Path) -> None:
    """AC-5: SpecFrontmatter parses invariant: true, defaults omitted to False, rejects non-bools."""
    config = _write_minimal_project(tmp_path)
    _write_spec(tmp_path, "000112", "readme-invariant", version="0.101.1", invariant=True)
    _write_spec(tmp_path, "000113", "historical-spec", version="0.102.0", invariant=False)

    specs, errors = discover_specs(config, tmp_path)
    assert errors == []
    by_id = {s.id: s for s in specs}
    assert by_id["000112"].invariant is True
    assert by_id["000112"].version == "0.101.1"
    assert by_id["000113"].invariant is False

    # Strict validation rejects non-boolean invariant values
    model, fm_errors = validate_spec_frontmatter(
        {
            "id": "000999",
            "kind": "spec",
            "title": "Bad Invariant",
            "status": "draft",
            "invariant": "yes",
        }
    )
    assert model is None
    assert any("invariant" in err and "boolean" in err for err in fm_errors)


def test_ac6_roadmap_and_understand_surface_live_invariant_vs_historical_version(
    tmp_path: Path,
) -> None:
    """AC-6: ROADMAP.md and spechatch understand distinguish shipped version from live invariant."""
    config = _write_minimal_project(tmp_path)
    _write_spec(tmp_path, "000112", "readme-invariant", version="0.101.1", invariant=True)
    _write_spec(tmp_path, "000113", "normal-spec", version="0.102.0", invariant=False)

    specs, errors = discover_specs(config, tmp_path)
    assert errors == []
    roadmap_md = render_roadmap(config, specs, tmp_path)
    assert "historical release" in roadmap_md
    assert "000112" in roadmap_md
    for line in roadmap_md.splitlines():
        if "`000112`" in line:
            assert "live invariant" in line
        if "`000113`" in line:
            assert "live invariant" not in line

    report = understand_spec(config, tmp_path, "000112", include_git=False)
    assert report.invariant is True
    assert report.version == "0.101.1"

    tech_text = render_understanding_report(report, audience="technical", fmt="text")
    assert "shipped_in=v0.101.1" in tech_text
    assert "scope=live_invariant" in tech_text

    non_tech_md = render_understanding_report(report, audience="non-technical", fmt="markdown")
    assert "shipped in v0.101.1 · Live Invariant" in non_tech_md

    json_out = json.loads(render_understanding_report(report, audience="technical", fmt="json"))
    assert json_out["invariant"] is True
    assert json_out["version"] == "0.101.1"
