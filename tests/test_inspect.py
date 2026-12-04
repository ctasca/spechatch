"""Tests for `spechatch inspect` template conformance inspector and `spechatch_inspect` MCP tool."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.mcp_server import SpechatchMCPToolset


def test_inspect_detects_missing_section_and_missing_artifact(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run_cli(["init", "--project", "inspdemo"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Order Checkout"], cwd=tmp_path) == 0
    spec_dir = tmp_path / "specs" / "000001-order-checkout"
    # Remove sibling plan.md and drop a required section from specification.md
    (spec_dir / "plan.md").unlink()
    (spec_dir / "specification.md").write_text(
        """---
id: '000001'
kind: spec
title: Order Checkout
status: draft
created: '2026-12-04 10:00'
updated: '2026-12-04 10:00'
---

# 000001 — Order Checkout

## 1. Context & Problem

Checkout must support Apple Pay.
""",
        encoding="utf-8",
    )
    capsys.readouterr()

    rc = run_cli(["inspect", "000001", "--json"], cwd=tmp_path)
    payload = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert payload["passed"] is False
    assert payload["non_conforming_count"] == 1
    codes = {f["code"] for f in payload["results"][0]["findings"]}
    assert "missing_artifact" in codes
    assert "missing_section" in codes


def test_inspect_respects_custom_template_override_and_heading_normalization(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run_cli(["init", "--project", "inspdemo"], cwd=tmp_path) == 0
    tmpl_dir = tmp_path / ".spechatch" / "templates"
    tmpl_dir.mkdir(parents=True, exist_ok=True)
    (tmpl_dir / "bugfix.md").write_text(
        """---
id: '{id}'
kind: {kind}
title: {title}
status: {status}
created: '{created}'
updated: '{updated}'
---

# {id} — {title}

## 1. Symptoms

Describe observed bug symptoms.

## 2. Rollback Plan (Ops)

Describe rollback steps.
""",
        encoding="utf-8",
    )
    assert run_cli(["new", "bugfix", "Fix Cache Stampede"], cwd=tmp_path) == 0
    bug_file = tmp_path / "specs" / "bugfixes" / "BUG-0001-fix-cache-stampede.md"

    # Replace placeholders and omit numbering in H2 headings ("## Symptoms" matches "## 1. Symptoms")
    bug_file.write_text(
        """---
id: BUG-0001
kind: bugfix
title: Fix Cache Stampede
status: in_progress
created: '2026-12-04 10:00'
updated: '2026-12-04 10:00'
---

# BUG-0001 — Fix Cache Stampede

## Symptoms

Cache misses spike under concurrent load.

## Rollback Plan

Revert commit and flush Redis namespace.
""",
        encoding="utf-8",
    )
    capsys.readouterr()

    rc_ok = run_cli(["inspect", "BUG-0001"], cwd=tmp_path)
    out_ok = capsys.readouterr().out
    assert rc_ok == 0
    assert "[PASS]" in out_ok
    assert "All inspected specs conform" in out_ok

    # Drop custom "## Rollback Plan" -> fails inspection
    bug_file.write_text(
        bug_file.read_text(encoding="utf-8").replace("## Rollback Plan", "## Notes"),
        encoding="utf-8",
    )
    rc_fail = run_cli(["inspect", "BUG-0001", "--json"], cwd=tmp_path)
    payload = json.loads(capsys.readouterr().out)
    assert rc_fail == 1
    assert any(
        f["code"] == "missing_section" and "Rollback Plan" in (f["expected"] or "")
        for f in payload["results"][0]["findings"]
    )


def test_inspect_active_only_and_strict_placeholder_warnings_and_mcp(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run_cli(["init", "--project", "inspdemo"], cwd=tmp_path) == 0
    # 1. Historical 'done' bugfix that does NOT conform to template
    assert run_cli(["new", "bugfix", "Legacy Fix"], cwd=tmp_path) == 0
    legacy = tmp_path / "specs" / "bugfixes" / "BUG-0001-legacy-fix.md"
    legacy.write_text(
        """---
id: BUG-0001
kind: bugfix
title: Legacy Fix
status: done
created: '2025-01-01 00:00'
updated: '2025-01-01 00:00'
---

# BUG-0001 — Legacy Fix

## Old Heading Only
""",
        encoding="utf-8",
    )

    # 2. Freshly scaffolded active bugfix (has all headings, but still has unfilled template placeholders)
    assert run_cli(["new", "bugfix", "Active Fix"], cwd=tmp_path) == 0
    capsys.readouterr()

    # --active-only skips BUG-0001; non-strict passes with warnings on BUG-0002
    rc_active = run_cli(["inspect", "--active-only", "--json"], cwd=tmp_path)
    payload_active = json.loads(capsys.readouterr().out)
    assert rc_active == 0
    assert payload_active["specs_inspected"] == 1
    assert payload_active["results"][0]["spec_id"] == "BUG-0002"
    assert any(
        f["code"] == "unfilled_placeholder" for f in payload_active["results"][0]["findings"]
    )

    # --active-only --strict fails because of unfilled_placeholder warnings
    rc_strict = run_cli(["inspect", "--active-only", "--strict", "--json"], cwd=tmp_path)
    payload_strict = json.loads(capsys.readouterr().out)
    assert rc_strict == 1
    assert payload_strict["passed"] is False

    # Unknown spec ID returns error cleanly
    rc_unknown = run_cli(["inspect", "999999"], cwd=tmp_path)
    assert rc_unknown == 1
    assert "not found" in capsys.readouterr().err

    # MCP tool spechatch_inspect mirrors CLI
    toolset = SpechatchMCPToolset(tmp_path)
    mcp_res = toolset.inspect(active_only=True, strict=True)
    assert mcp_res["passed"] is False
    assert mcp_res["specs_inspected"] == 1
