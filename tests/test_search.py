"""Tests for Spec 000106: Local Spec and Decision Search (CLI + MCP spechatch_context query)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.config import load_project_config
from spechatch.mcp_server import create_mcp_server
from spechatch.search import SearchError, SearchResponse, format_search_text, search_repository


def _seed_repo(tmp_path: Path) -> Path:
    """Initialize a temp project with specs, an epic, a bugfix, and a DEC-* decision."""
    assert run_cli(["init", "--project", "searchdemo"], cwd=tmp_path) == 0

    # Create an epic E-0001
    assert run_cli(["new", "epic", "Webhook Delivery Platform"], cwd=tmp_path) == 0

    # Create spec 000001 under E-0001
    assert (
        run_cli(
            ["new", "spec", "Batched Webhook Digest Mode", "--epic", "E-0001"],
            cwd=tmp_path,
        )
        == 0
    )
    spec1_dir = next((tmp_path / "specs").glob("000001-*"))
    (spec1_dir / "specification.md").write_text(
        """---
id: '000001'
kind: spec
title: Batched Webhook Digest Mode
status: done
epic_id: E-0001
created: 2026-12-10 10:00
updated: 2026-12-10 10:00
tests:
  required: true
---

# 000001 — Batched Webhook Digest Mode

## 1. Intent & Problem
Aggregate multi-spec test regressions into a single batched webhook digest payload.

## 3. Acceptance Criteria
- [x] **AC-1:** **GIVEN** multiple failing specs, **WHEN** digest mode is enabled, **THEN** one consolidated webhook payload is emitted.
""",
        encoding="utf-8",
    )
    (spec1_dir / "plan.md").write_text(
        """# 000001 — Technical Plan

## 1. Architecture & Modules
Add digest batching window and exponential retry backoff in `webhook_worker.py`.
""",
        encoding="utf-8",
    )

    # Create spec 000002 (draft, no epic)
    assert run_cli(["new", "spec", "Sandbox Policy Compiler"], cwd=tmp_path) == 0
    spec2_dir = next((tmp_path / "specs").glob("000002-*"))
    (spec2_dir / "specification.md").write_text(
        """---
id: '000002'
kind: spec
title: Sandbox Policy Compiler
status: draft
created: 2026-12-11 10:00
updated: 2026-12-11 10:00
tests:
  required: true
---

# 000002 — Sandbox Policy Compiler

## 1. Intent & Problem
Compile canonical sandbox rules for Cursor, Claude, and Windsurf without leaking secrets.

## 3. Acceptance Criteria
- [ ] **AC-1:** **GIVEN** a sandbox policy, **WHEN** compiled, **THEN** IDE configs deny reading `.env`.
""",
        encoding="utf-8",
    )

    # Create bugfix BUG-0001
    assert run_cli(["new", "bugfix", "Fix webhook timeout handling"], cwd=tmp_path) == 0
    bug1_file = next((tmp_path / "specs" / "bugfixes").glob("BUG-0001-*.md"))
    bug1_file.write_text(
        """---
id: BUG-0001
kind: bugfix
title: Fix webhook timeout handling
status: done
created: 2026-12-12 10:00
updated: 2026-12-12 10:00
tests:
  required: true
---

# BUG-0001 — Fix webhook timeout handling

## 1. Symptoms
HTTP read timeouts during webhook dispatch caused unhandled exceptions.
""",
        encoding="utf-8",
    )

    # Create a standalone DEC-0001 architectural decision
    decisions_dir = tmp_path / "specs" / "decisions"
    decisions_dir.mkdir(parents=True, exist_ok=True)
    (decisions_dir / "DEC-0001-use-sqlite-for-local-state.md").write_text(
        """---
id: DEC-0001
status: active
choice: Use SQLite with read-only ping for local Incubator state
rejected:
  - Embedded DuckDB
  - Flat JSON file ledger
reason: SQLite ships in the Python standard library with zero native build dependencies.
scope:
  - src/spechatch/incubator/**
specs:
  - '000001'
created: 2026-12-10 09:00
updated: 2026-12-10 09:00
---

# DEC-0001 — Use SQLite with read-only ping for local Incubator state

## Notes
SQLite avoids heavyweight database daemons for single-developer setups.
""",
        encoding="utf-8",
    )
    return tmp_path


def test_search_ranks_exact_id_title_and_deduplicates_multifile_specs(tmp_path: Path) -> None:
    """AC-1: Exact ID / title boosts outrank body matches; multi-file specs deduplicate to one hit."""
    _seed_repo(tmp_path)
    config = load_project_config(tmp_path / "spechatch.project.yml")

    # Exact ID search puts 000001 first
    id_res = search_repository(config, tmp_path, "000001")
    assert id_res.total_matches >= 1
    assert id_res.results[0].id == "000001"
    assert id_res.results[0].kind == "spec"
    assert id_res.results[0].status == "done"

    # Multi-file spec (specification.md + plan.md) produces only one hit for 000001
    webhook_res = search_repository(config, tmp_path, "webhook digest")
    ids = [h.id for h in webhook_res.results]
    assert ids.count("000001") == 1
    assert ids[0] == "000001"
    assert webhook_res.results[0].path.startswith("specs/000001-")
    assert webhook_res.results[0].snippet

    # Matching content inside plan.md attributes hit to 000001 and points to plan.md
    plan_res = search_repository(config, tmp_path, "exponential retry backoff")
    assert len(plan_res.results) == 1
    assert plan_res.results[0].id == "000001"
    assert plan_res.results[0].path.endswith("/plan.md")
    assert plan_res.results[0].section == "1. Architecture & Modules"

    # Deterministic repeat runs
    repeat_res = search_repository(config, tmp_path, "webhook")
    assert [h.id for h in repeat_res.results] == [
        h.id for h in search_repository(config, tmp_path, "webhook").results
    ]


def test_search_indexes_decisions_rejected_alternatives_and_scope(tmp_path: Path) -> None:
    """AC-2: Searching DEC-* decisions finds rejected alternatives, rationale, and scope globs."""
    _seed_repo(tmp_path)
    config = load_project_config(tmp_path / "spechatch.project.yml")

    res = search_repository(config, tmp_path, "DuckDB", kinds="decision")
    assert res.total_matches == 1
    hit = res.results[0]
    assert hit.id == "DEC-0001"
    assert hit.kind == "decision"
    assert hit.status == "active"
    assert hit.section == "Rejected Alternatives"
    assert "DuckDB" in hit.snippet

    scope_res = search_repository(config, tmp_path, "src/spechatch/incubator")
    assert any(h.id == "DEC-0001" and h.kind == "decision" for h in scope_res.results)


def test_search_cli_filters_and_json_contract(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-3: CLI supports --kind, --status, --epic, --section, --limit, and --json."""
    _seed_repo(tmp_path)
    capsys.readouterr()

    rc = run_cli(
        [
            "search",
            "webhook",
            "--kind",
            "spec,bugfix",
            "--status",
            "done",
            "--epic",
            "E-0001",
            "--section",
            "Acceptance Criteria",
            "--limit",
            "5",
            "--json",
        ],
        cwd=tmp_path,
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    parsed = SearchResponse.model_validate(payload)
    assert parsed.total_matches == 1
    assert parsed.returned == 1
    assert parsed.results[0].id == "000001"
    assert parsed.results[0].section == "3. Acceptance Criteria"
    assert parsed.filters.kinds == ["spec", "bugfix"]
    assert parsed.filters.statuses == ["done"]
    assert parsed.filters.epic == "E-0001"
    assert parsed.filters.limit == 5

    # Human-readable text mode
    rc_text = run_cli(["search", "Sandbox Policy", "--limit", "1"], cwd=tmp_path)
    assert rc_text == 0
    out_text = capsys.readouterr().out
    assert "[000002]" in out_text
    assert "Sandbox Policy Compiler" in out_text


def test_search_validation_errors_and_empty_states(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-5 & AC-6: Invalid inputs fail cleanly with exit 1; zero matches exit 0."""
    _seed_repo(tmp_path)
    capsys.readouterr()

    # Empty / whitespace query
    rc_empty = run_cli(["search", "   "], cwd=tmp_path)
    assert rc_empty == 1
    assert "Query must not be empty" in capsys.readouterr().err

    # Invalid --limit
    rc_limit = run_cli(["search", "webhook", "--limit", "0"], cwd=tmp_path)
    assert rc_limit == 1
    assert "Limit must be between 1 and 50" in capsys.readouterr().err

    # Unrecognized --kind
    rc_kind = run_cli(["search", "webhook", "--kind", "invalid_kind"], cwd=tmp_path)
    assert rc_kind == 1
    assert "Unknown kind 'invalid_kind'" in capsys.readouterr().err

    # Zero matches -> exit 0 with clear empty state (text and JSON)
    rc_none = run_cli(["search", "nonexistent_zebra_token"], cwd=tmp_path)
    assert rc_none == 0
    assert "No matching specs or decisions found" in capsys.readouterr().out

    rc_none_json = run_cli(["search", "nonexistent_zebra_token", "--json"], cwd=tmp_path)
    assert rc_none_json == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total_matches"] == 0
    assert data["returned"] == 0
    assert data["results"] == []

    # Direct API SearchError on punctuation-only query
    config = load_project_config(tmp_path / "spechatch.project.yml")
    with pytest.raises(SearchError, match="searchable term"):
        search_repository(config, tmp_path, "!!!")

    # Formatter empty state
    empty_resp = search_repository(config, tmp_path, "unmatchedtermxyz")
    assert "No matching specs or decisions found" in format_search_text(empty_resp)


def test_mcp_spechatch_context_query_and_token_budget(tmp_path: Path) -> None:
    """AC-4 & AC-5: spechatch_context(query=...) searches locally without adding MCP tools."""
    pytest.importorskip("mcp")
    from spechatch.doctor import _measure_mcp_profile_chars

    _seed_repo(tmp_path)

    # Verify tool counts and 000094 schema token budget remain intact
    full_metrics = _measure_mcp_profile_chars(tmp_path, "full")
    core_metrics = _measure_mcp_profile_chars(tmp_path, "core")
    assert full_metrics is not None and core_metrics is not None
    assert full_metrics[0] == 11
    assert core_metrics[0] == 5
    assert full_metrics[1] <= 18_500
    assert core_metrics[1] <= 8_500

    def _call_context(arguments: dict[str, object]) -> dict[str, object]:
        server = create_mcp_server(tmp_path, profile="core")
        result = asyncio.run(server.call_tool("spechatch_context", arguments))
        if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
            return result[1]
        if isinstance(result, dict):
            return result
        content = getattr(result, "content", result)
        assert content
        first = content[0]
        raw_text = first.text if hasattr(first, "text") else str(first)
        parsed = json.loads(raw_text)
        assert isinstance(parsed, dict)
        return parsed

    # Search specs via query + kind/status
    spec_result = _call_context({"query": "webhook digest", "kind": "spec", "status": "done"})
    parsed_spec = SearchResponse.model_validate(spec_result)
    assert parsed_spec.total_matches == 1
    assert parsed_spec.results[0].id == "000001"

    # Search DEC-* decisions via query + kind="decision"
    dec_result = _call_context({"query": "DuckDB", "kind": "decision"})
    parsed_dec = SearchResponse.model_validate(dec_result)
    assert parsed_dec.total_matches == 1
    assert parsed_dec.results[0].id == "DEC-0001"

    # Whitespace-only query returns structured error payload instead of full context
    err_result = _call_context({"query": "   "})
    assert "error" in err_result
    assert "empty" in str(err_result["error"]).lower()
