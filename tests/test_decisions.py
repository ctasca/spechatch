"""Tests for Specs 000070 & 000073 — First-class architectural decision registry & anti-rot checks."""

from __future__ import annotations

import json
from pathlib import Path

from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.doctor import run_doctor
from spechatch.mcp_server import SpechatchMCPToolset
from spechatch.specs import discover_specs
from spechatch.verify import verify_repository


def _bootstrap_repo(tmp_path: Path) -> Path:
    assert run_cli(["init", "--project", "demo-dec"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Auth Service"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Payments Engine"], cwd=tmp_path) == 0
    (tmp_path / "src" / "auth").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "payments").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "auth" / "oidc.py").write_text("# oidc\n", encoding="utf-8")
    (tmp_path / "src" / "payments" / "idempotency.py").write_text("# idem\n", encoding="utf-8")
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0
    return tmp_path


def test_parse_decisions_frontmatter_and_backward_compat(tmp_path: Path) -> None:
    """Typed DecisionRecord parsing, string->list normalization, and backward compatibility."""
    _bootstrap_repo(tmp_path)

    spec1 = tmp_path / "specs" / "000001-auth-service" / "specification.md"
    spec1.write_text(
        """---
id: '000001'
kind: spec
title: Auth Service
status: done
files:
  - src/auth/oidc.py
decisions:
  - id: DEC-0001
    status: active
    choice: Use SHA-256 for OIDC signatures
    rejected: RS512
    reason: Legacy identity partner only supports SHA-256
    scope: src/auth/**
  - id: DEC-0002
    status: deprecated
    choice: Store sessions in cookies
    reason: Replaced by stateless bearer tokens
---

# 000001 — Auth Service
""",
        encoding="utf-8",
    )

    config = load_project_config(tmp_path / "spechatch.project.yml")
    specs, parse_errors = discover_specs(config, tmp_path)
    assert parse_errors == []

    by_id = {s.id: s for s in specs}
    assert len(by_id["000001"].decisions) == 2
    d1 = by_id["000001"].decisions[0]
    assert d1.id == "DEC-0001"
    assert d1.status == "active"
    assert d1.rejected == ["RS512"]
    assert d1.scope == ["src/auth/**"]

    assert by_id["000002"].decisions == []

    spec2 = tmp_path / "specs" / "000002-payments-engine" / "specification.md"
    spec2.write_text(
        """---
id: '000002'
kind: spec
title: Payments Engine
status: draft
decisions:
  - id: DEC-BAD
    choice: Missing reason field
---

# 000002 — Payments Engine
""",
        encoding="utf-8",
    )
    _, errors = discover_specs(config, tmp_path)
    assert len(errors) == 1
    assert "decisions[1].reason" in errors[0]


def test_standalone_decisions_default_inline_show_deprecate_and_template(
    tmp_path: Path, capsys
) -> None:
    """000073 AC-1, AC-2, AC-3: Standalone default, custom template, --inline, show, deprecate."""
    _bootstrap_repo(tmp_path)

    # Custom project template override (.spechatch/templates/decision.md)
    tmpl_dir = tmp_path / ".spechatch" / "templates"
    tmpl_dir.mkdir(parents=True, exist_ok=True)
    (tmpl_dir / "decision.md").write_text(
        "# {{id}} CUSTOM — {{choice}}\n\nReason: {{reason}}\nSpecs: {{specs_md}}\n",
        encoding="utf-8",
    )

    # Standalone default with --specs and auto-allocated DEC-0001
    rc = run_cli(
        [
            "decisions",
            "add",
            "--choice",
            "In-memory idempotency store",
            "--rejected",
            "Redis",
            "--reason",
            "Zero external infra for local mode",
            "--scope",
            "src/payments/**",
            "--specs",
            "000001,000002",
            "--version",
            "0.68.0",
            "--author",
            "ctasca",
        ],
        cwd=tmp_path,
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Created decision DEC-0001" in out

    dec_files = list((tmp_path / "specs" / "decisions").glob("DEC-0001-*.md"))
    assert len(dec_files) == 1
    content = dec_files[0].read_text(encoding="utf-8")
    assert "# DEC-0001 CUSTOM — In-memory idempotency store" in content
    assert "version: 0.68.0" in content
    assert "ctasca" in content

    # Positional SPEC_ID without --inline creates standalone linked to that spec
    rc = run_cli(
        [
            "decisions",
            "add",
            "000001",
            "--choice",
            "SQLite-backed idempotency store",
            "--rejected",
            "In-memory store",
            "--reason",
            "Survive container restarts",
            "--scope",
            "src/payments/idempotency.py",
        ],
        cwd=tmp_path,
    )
    assert rc == 0
    assert "Created decision DEC-0002" in capsys.readouterr().out

    # --inline writes into spec frontmatter and allocates DEC-0003
    spec2_file = tmp_path / "specs" / "000002-payments-engine" / "specification.md"
    original_body = spec2_file.read_text(encoding="utf-8").split("---", 2)[2]
    rc = run_cli(
        [
            "decisions",
            "add",
            "000002",
            "--inline",
            "--choice",
            "Use Decimal for currency math",
            "--rejected",
            "float",
            "--reason",
            "Avoid floating-point rounding drift",
            "--scope",
            "src/payments/**",
        ],
        cwd=tmp_path,
    )
    assert rc == 0
    assert "Added decision DEC-0003 to spec 000002" in capsys.readouterr().out
    assert spec2_file.read_text(encoding="utf-8").endswith(original_body)

    # Duplicate explicit ID rejected with exit 1
    rc = run_cli(
        [
            "decisions",
            "add",
            "--id",
            "DEC-0001",
            "--choice",
            "Dup",
            "--reason",
            "Should fail",
        ],
        cwd=tmp_path,
    )
    assert rc == 1
    assert "already exists" in capsys.readouterr().err

    # show displays matched repo files
    rc = run_cli(["decisions", "show", "DEC-0001", "--json"], cwd=tmp_path)
    assert rc == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["id"] == "DEC-0001"
    assert shown["source"] == "standalone"
    assert shown["specs"] == ["000001", "000002"]
    assert "src/payments/idempotency.py" in shown["matched_files"]

    # Supersede DEC-0001 -> DEC-0002 across standalone files
    rc = run_cli(["decisions", "supersede", "DEC-0001", "--by", "DEC-0002"], cwd=tmp_path)
    assert rc == 0
    assert "Superseded decision DEC-0001 -> DEC-0002" in capsys.readouterr().out

    # Deprecate inline DEC-0003
    rc = run_cli(
        ["decisions", "deprecate", "DEC-0003", "--reason", "Moved to integer cents"],
        cwd=tmp_path,
    )
    assert rc == 0
    assert "Deprecated decision DEC-0003" in capsys.readouterr().out

    # Active list returns ONLY DEC-0002 (not superseded DEC-0001 or deprecated DEC-0003)
    rc = run_cli(["decisions", "list", "--json"], cwd=tmp_path)
    assert rc == 0
    active_list = json.loads(capsys.readouterr().out)
    assert [d["id"] for d in active_list] == ["DEC-0002"]

    # --status all returns all 3 unified (standalone + inline)
    rc = run_cli(["decisions", "list", "--status", "all", "--json"], cwd=tmp_path)
    assert rc == 0
    all_list = json.loads(capsys.readouterr().out)
    assert [d["id"] for d in all_list] == ["DEC-0001", "DEC-0002", "DEC-0003"]
    assert all_list[0]["status"] == "superseded"
    assert all_list[2]["status"] == "deprecated"


def test_mcp_context_surfaces_unified_active_decisions_with_scope_priority(tmp_path: Path) -> None:
    """spechatch_context surfaces unified standalone + inline active decisions with scope priority."""
    _bootstrap_repo(tmp_path)

    # Standalone repo-wide decision DEC-0001
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "Use pydantic-settings everywhere",
                "--rejected",
                "Direct os.getenv()",
                "--reason",
                "Central validation",
            ],
            cwd=tmp_path,
        )
        == 0
    )

    spec1 = tmp_path / "specs" / "000001-auth-service" / "specification.md"
    spec1.write_text(
        """---
id: '000001'
kind: spec
title: Auth Service
status: in_progress
files:
  - src/auth/oidc.py
decisions:
  - id: DEC-0002
    status: active
    choice: Use token bucket in payments
    reason: Smooth bursts
    scope:
      - src/payments/**
  - id: DEC-0003
    status: active
    choice: Pin OIDC to SHA-256
    rejected:
      - RS512
    reason: Legacy partner requirement
    scope:
      - src/auth/**
  - id: DEC-0004
    status: superseded
    choice: Old auth flow
    reason: Replaced
    superseded_by: DEC-0003
---

# 000001 — Auth Service
""",
        encoding="utf-8",
    )

    toolset = SpechatchMCPToolset(cwd=tmp_path)
    ctx_all = toolset.context(remote=False)
    active_ids = [d["id"] for d in ctx_all["active_decisions"]]
    assert active_ids == ["DEC-0001", "DEC-0002", "DEC-0003"]
    assert "DEC-0004" not in active_ids

    ctx_spec = toolset.context(spec_id="000001", remote=False)
    scoped = ctx_spec["active_decisions"]
    assert [d["id"] for d in scoped] == ["DEC-0001", "DEC-0003", "DEC-0002"]
    assert scoped[0]["matches_spec_scope"] is True
    assert scoped[1]["matches_spec_scope"] is True
    assert scoped[2]["matches_spec_scope"] is False


def test_verify_strict_format_integrity_and_stale_scope_warnings(tmp_path: Path) -> None:
    """000073 AC-4 & AC-5: Strict counter format, duplicate/unknown/cyclic errors, stale-scope warn."""
    _bootstrap_repo(tmp_path)

    # Active standalone decision with valid scope + one stale 0-match scope
    assert (
        run_cli(
            [
                "decisions",
                "add",
                "--choice",
                "Pin OIDC to SHA-256",
                "--rejected",
                "RS512",
                "--reason",
                "Legacy partner requirement",
                "--scope",
                "src/auth/**",
                "--scope",
                "src/nonexistent/**",
                "--specs",
                "000001",
            ],
            cwd=tmp_path,
        )
        == 0
    )

    config = load_project_config(tmp_path / "spechatch.project.yml")

    # Staged edit matching active standalone decision + 0-match stale scope -> non-blocking warnings
    report = verify_repository(
        config,
        tmp_path,
        changed_files=["src/auth/oidc.py"],
        check_roadmap=False,
    )
    assert report.passed is True
    codes = {f.code for f in report.findings if f.severity == "warning"}
    assert "active_decision_scope" in codes
    assert "stale_decision_scope" in codes

    # Doctor also reports stale scope warning
    doc_report = run_doctor(tmp_path, skip_remote=True)
    dec_check = next(c for c in doc_report.checks if c.name == "decisions")
    assert dec_check.status == "warn"
    assert "stale scope" in dec_check.summary

    # Legacy 3-digit DEC-001 + duplicate DEC-0001 + unknown spec + dangling supersedes -> errors!
    spec2 = tmp_path / "specs" / "000002-payments-engine" / "specification.md"
    spec2.write_text(
        """---
id: '000002'
kind: spec
title: Payments Engine
status: draft
decisions:
  - id: DEC-001
    status: active
    choice: Wrong 3-digit format
    reason: Must fail strict pad=4 check
  - id: DEC-0001
    status: active
    choice: Duplicate of standalone DEC-0001
    reason: Conflict
  - id: DEC-0009
    status: superseded
    choice: Old choice
    reason: Replaced
    specs:
      - '999999'
    superseded_by: DEC-9999
---

# 000002 — Payments Engine
""",
        encoding="utf-8",
    )
    bad_report = verify_repository(config, tmp_path, check_roadmap=False)
    assert bad_report.passed is False
    err_codes = {f.code for f in bad_report.findings if f.severity == "error"}
    assert "invalid_decision_id_format" in err_codes
    assert "duplicate_decision_id" in err_codes
    assert "unknown_decision_spec" in err_codes
    assert "dangling_decision_supersedes" in err_codes

    # `spechatch test` also fails on decision integrity errors
    assert run_cli(["test"], cwd=tmp_path) == 1
