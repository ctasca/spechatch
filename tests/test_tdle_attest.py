"""Tests for Release Truth Bundle attestation & verification (Spec 000114)."""

from __future__ import annotations

import json
from pathlib import Path

from spechatch.attest import build_truth_bundle, verify_truth_bundle
from spechatch.cli import run_cli
from spechatch.config import load_project_config


def _setup_repo(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "attest-demo"], cwd=tmp_path) == 0
    (tmp_path / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "specs" / "constitution.md").write_text("# Demo Constitution\n", encoding="utf-8")
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests" / "test_demo.py").write_text(
        "def test_ok():\n    assert 1 + 1 == 2\n",
        encoding="utf-8",
    )
    spec_dir = tmp_path / "specs" / "000001-auth"
    spec_dir.mkdir(parents=True, exist_ok=True)
    (spec_dir / "specification.md").write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Auth Flow\n"
        "status: done\n"
        "version: '0.1.0'\n"
        "tests:\n"
        "  required: true\n"
        "  paths:\n"
        "    - tests/test_demo.py\n"
        "---\n\n"
        "# 000001 — Auth Flow\n\n"
        "- [x] **AC-1:** **GIVEN** user, **WHEN** login, **THEN** ok.\n"
        "- [ ] **AC-2:** **GIVEN** bad pass, **WHEN** login, **THEN** 401.\n",
        encoding="utf-8",
    )
    (spec_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (spec_dir / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    assert run_cli(["roadmap", "sync", "--local"], cwd=tmp_path) == 0


def test_truth_bundle_deterministic_hash_and_junit_sarif(tmp_path: Path) -> None:
    _setup_repo(tmp_path)
    junit_path = tmp_path / "junit.xml"
    junit_path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<testsuites><testsuite name="pytest" tests="3" failures="1" errors="0" skipped="1">'
        '<testcase classname="t" name="a"/>'
        '<testcase classname="t" name="b"><failure message="boom"/></testcase>'
        '<testcase classname="t" name="c"><skipped/></testcase>'
        "</testsuite></testsuites>\n",
        encoding="utf-8",
    )
    sarif_path = tmp_path / "scan.sarif"
    sarif_path.write_text(
        json.dumps(
            {
                "version": "2.1.0",
                "runs": [
                    {
                        "results": [
                            {"level": "error", "message": {"text": "secret"}},
                            {"level": "warning", "message": {"text": "warn"}},
                            {"level": "note", "message": {"text": "info"}},
                        ]
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    b1 = build_truth_bundle(
        cfg,
        tmp_path,
        junit_paths=[junit_path],
        sarif_paths=[sarif_path],
        lint_tests=True,
        version_override="1.2.3",
    )
    b2 = build_truth_bundle(
        cfg,
        tmp_path,
        junit_paths=[junit_path],
        sarif_paths=[sarif_path],
        lint_tests=True,
        version_override="1.2.3",
    )

    assert b1.schema_version == 1
    assert b1.version == "1.2.3"
    assert b1.bundle_sha256 == b2.bundle_sha256
    assert len(b1.bundle_sha256) == 64
    assert b1.constitution.exists is True
    assert b1.constitution.sha256 is not None
    assert b1.specs.total == 1
    assert b1.specs.records[0].ac_checked == 1
    assert b1.specs.records[0].ac_total == 2
    assert b1.verification.passed is True
    assert b1.verification.lint_tests_enabled is True
    assert b1.junit is not None
    assert (b1.junit.cases, b1.junit.passed, b1.junit.failures, b1.junit.skipped) == (3, 1, 1, 1)
    assert b1.sarif is not None
    assert (b1.sarif.runs, b1.sarif.findings_total, b1.sarif.errors, b1.sarif.warnings) == (
        1,
        3,
        1,
        1,
    )


def test_attest_cli_generate_verify_tamper_and_drift(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    _setup_repo(tmp_path)
    bundle_file = tmp_path / "dist" / "truth-bundle.json"
    capsys.readouterr()

    assert run_cli(["attest", "-o", str(bundle_file), "--lint-tests"], cwd=tmp_path) == 0
    assert bundle_file.is_file()
    capsys.readouterr()

    # Verify passes on unchanged repo
    assert run_cli(["attest", "--verify", str(bundle_file), "--json"], cwd=tmp_path) == 0
    res_ok = json.loads(capsys.readouterr().out)
    assert res_ok["passed"] is True
    assert res_ok["integrity_ok"] is True
    assert res_ok["drift_ok"] is True

    # Tamper with bundle JSON -> integrity fails
    tampered = json.loads(bundle_file.read_text(encoding="utf-8"))
    tampered["project"] = "evil-project"
    tampered_file = tmp_path / "dist" / "tampered.json"
    tampered_file.write_text(json.dumps(tampered, indent=2), encoding="utf-8")
    assert run_cli(["attest", "--verify", str(tampered_file), "--json"], cwd=tmp_path) == 1
    res_tampered = json.loads(capsys.readouterr().out)
    assert res_tampered["passed"] is False
    assert res_tampered["integrity_ok"] is False

    # Drift constitution -> drift fails on original intact bundle
    (tmp_path / "specs" / "constitution.md").write_text(
        "# Changed Constitution\n", encoding="utf-8"
    )
    cfg = load_project_config(tmp_path / "spechatch.project.yml")
    res_drift = verify_truth_bundle(bundle_file, cfg, tmp_path)
    assert res_drift.passed is False
    assert res_drift.integrity_ok is True
    assert res_drift.drift_ok is False
    assert any("Constitution hash drift" in m for m in res_drift.mismatches)


def test_attest_cli_invalid_inputs_exit_nonzero(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    _setup_repo(tmp_path)
    capsys.readouterr()
    assert run_cli(["attest", "--junit", "missing.xml"], cwd=tmp_path) == 1
    assert "not found" in capsys.readouterr().err

    bad_sarif = tmp_path / "bad.sarif"
    bad_sarif.write_text("{not json", encoding="utf-8")
    assert run_cli(["attest", "--sarif", str(bad_sarif)], cwd=tmp_path) == 1
    assert "Invalid SARIF" in capsys.readouterr().err
