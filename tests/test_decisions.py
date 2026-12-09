"""Tests for Spec 000070 — First-class architectural decision memory."""

from __future__ import annotations

import json
from pathlib import Path

from spechatch.cli import run_cli
from spechatch.config import load_project_config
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
    """AC-1: Typed DecisionRecord parsing, string->list normalization, and backward compatibility."""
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
  - id: DEC-001
    status: active
    choice: Use SHA-256 for OIDC signatures
    rejected: RS512
    reason: Legacy identity partner only supports SHA-256
    scope: src/auth/**
  - id: DEC-002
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
    assert d1.id == "DEC-001"
    assert d1.status == "active"
    assert d1.rejected == ["RS512"]
    assert d1.scope == ["src/auth/**"]

    # Existing spec without decisions defaults cleanly to []
    assert by_id["000002"].decisions == []

    # Malformed decision entry surfaces cleanly in parse_errors without crashing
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


def test_cli_decisions_add_supersede_and_list(tmp_path: Path, capsys) -> None:
    """AC-2, AC-3, AC-4: CLI add, duplicate rejection, supersede, and filtered list/JSON."""
    _bootstrap_repo(tmp_path)
    spec2_file = tmp_path / "specs" / "000002-payments-engine" / "specification.md"
    original_body = spec2_file.read_text(encoding="utf-8").split("---", 2)[2]

    # AC-2: Auto-allocate DEC-001 and DEC-002, preserve body verbatim
    rc = run_cli(
        [
            "decisions",
            "add",
            "000002",
            "--choice",
            "In-memory idempotency store",
            "--rejected",
            "Redis",
            "--rejected",
            "Memcached",
            "--reason",
            "Zero external infra for local mode",
            "--scope",
            "src/payments/**",
        ],
        cwd=tmp_path,
    )
    assert rc == 0
    assert "Added decision DEC-001" in capsys.readouterr().out
    assert spec2_file.read_text(encoding="utf-8").endswith(original_body)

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
    assert "Added decision DEC-002" in capsys.readouterr().out

    # Duplicate explicit ID rejected with exit 1
    rc = run_cli(
        [
            "decisions",
            "add",
            "000001",
            "--id",
            "DEC-001",
            "--choice",
            "Dup",
            "--reason",
            "Should fail",
        ],
        cwd=tmp_path,
    )
    assert rc == 1
    assert "already exists" in capsys.readouterr().err

    # AC-3: Supersede DEC-001 -> DEC-002
    rc = run_cli(["decisions", "supersede", "DEC-001", "--by", "DEC-002"], cwd=tmp_path)
    assert rc == 0
    assert "Superseded decision DEC-001 -> DEC-002" in capsys.readouterr().out

    # Unknown or self-supersede fails with exit 1
    assert run_cli(["decisions", "supersede", "DEC-999", "--by", "DEC-002"], cwd=tmp_path) == 1
    capsys.readouterr()
    assert run_cli(["decisions", "supersede", "DEC-002", "--by", "DEC-002"], cwd=tmp_path) == 1
    capsys.readouterr()

    # AC-4: Default list returns ONLY active decisions (DEC-002, not DEC-001)
    rc = run_cli(["decisions", "list", "--json"], cwd=tmp_path)
    assert rc == 0
    active_list = json.loads(capsys.readouterr().out)
    assert [d["id"] for d in active_list] == ["DEC-002"]

    # --status all returns both
    rc = run_cli(["decisions", "list", "--status", "all", "--json"], cwd=tmp_path)
    assert rc == 0
    all_list = json.loads(capsys.readouterr().out)
    assert [d["id"] for d in all_list] == ["DEC-001", "DEC-002"]
    assert all_list[0]["status"] == "superseded"
    assert all_list[0]["superseded_by"] == "DEC-002"

    # --file filters by scope glob
    rc = run_cli(
        ["decisions", "list", "--file", "src/payments/idempotency.py", "--json"],
        cwd=tmp_path,
    )
    assert rc == 0
    file_list = json.loads(capsys.readouterr().out)
    assert [d["id"] for d in file_list] == ["DEC-002"]

    rc = run_cli(
        ["decisions", "list", "--file", "src/auth/oidc.py", "--json"],
        cwd=tmp_path,
    )
    assert rc == 0
    assert json.loads(capsys.readouterr().out) == []


def test_mcp_context_surfaces_active_decisions_with_scope_priority(tmp_path: Path) -> None:
    """AC-5: spechatch_context surfaces only active decisions and prioritizes matching spec scope."""
    _bootstrap_repo(tmp_path)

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
  - id: DEC-001
    status: active
    choice: Use pydantic-settings everywhere
    rejected:
      - Direct os.getenv()
    reason: Central validation
  - id: DEC-002
    status: active
    choice: Use token bucket in payments
    reason: Smooth bursts
    scope:
      - src/payments/**
  - id: DEC-003
    status: active
    choice: Pin OIDC to SHA-256
    rejected:
      - RS512
    reason: Legacy partner requirement
    scope:
      - src/auth/**
  - id: DEC-004
    status: superseded
    choice: Old auth flow
    reason: Replaced
    superseded_by: DEC-003
---

# 000001 — Auth Service
""",
        encoding="utf-8",
    )

    toolset = SpechatchMCPToolset(cwd=tmp_path)
    ctx_all = toolset.context(remote=False)
    active_ids = [d["id"] for d in ctx_all["active_decisions"]]
    assert active_ids == ["DEC-001", "DEC-002", "DEC-003"]
    assert "DEC-004" not in active_ids

    ctx_spec = toolset.context(spec_id="000001", remote=False)
    scoped = ctx_spec["active_decisions"]
    # DEC-001 (project-wide) and DEC-003 (src/auth/**) match 000001; DEC-002 (src/payments/**) does not
    assert [d["id"] for d in scoped] == ["DEC-001", "DEC-003", "DEC-002"]
    assert scoped[0]["matches_spec_scope"] is True
    assert scoped[1]["matches_spec_scope"] is True
    assert scoped[2]["matches_spec_scope"] is False


def test_verify_decision_integrity_and_staged_scope_warnings(tmp_path: Path) -> None:
    """AC-6: verify fails on duplicate/dangling decisions and warns (non-blocking) on staged scope match."""
    _bootstrap_repo(tmp_path)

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
  - id: DEC-001
    status: active
    choice: Pin OIDC to SHA-256
    rejected:
      - RS512
    reason: Legacy partner requirement
    scope:
      - src/auth/**
---

# 000001 — Auth Service
""",
        encoding="utf-8",
    )
    assert run_cli(["roadmap", "sync"], cwd=tmp_path) == 0

    config = load_project_config(tmp_path / "spechatch.project.yml")

    # Staged edit matching active decision scope -> non-blocking warning (passed=True)
    report = verify_repository(
        config,
        tmp_path,
        changed_files=["src/auth/oidc.py"],
        check_roadmap=False,
    )
    assert report.passed is True
    scope_warnings = [f for f in report.findings if f.code == "active_decision_scope"]
    assert len(scope_warnings) == 1
    assert scope_warnings[0].severity == "warning"
    assert "DEC-001" in scope_warnings[0].message
    assert "RS512" in scope_warnings[0].message

    # Duplicate decision ID + dangling superseded_by -> errors (passed=False)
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
    choice: Duplicate ID
    reason: Conflict
  - id: DEC-009
    status: superseded
    choice: Old choice
    reason: Replaced
    superseded_by: DEC-999
---

# 000002 — Payments Engine
""",
        encoding="utf-8",
    )
    bad_report = verify_repository(config, tmp_path, check_roadmap=False)
    assert bad_report.passed is False
    codes = {f.code for f in bad_report.findings if f.severity == "error"}
    assert "duplicate_decision_id" in codes
    assert "dangling_decision_supersedes" in codes
