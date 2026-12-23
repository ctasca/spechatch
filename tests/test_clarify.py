"""Tests for `spechatch clarify` ambiguity audit, Q&A resolution, and MCP tool."""

from __future__ import annotations

import builtins
import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli
from spechatch.mcp_server import SpechatchMCPToolset


def _init_project_with_spec(tmp_path: Path, spec_body: str, plan_body: str | None = None) -> Path:
    assert run_cli(["init", "--project", "clarifydemo"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Payment Retry Policy"], cwd=tmp_path) == 0
    spec_dir = tmp_path / "specs" / "000001-payment-retry-policy"
    spec_file = spec_dir / "specification.md"
    spec_file.write_text(spec_body, encoding="utf-8", newline="\n")
    if plan_body is not None:
        (spec_dir / "plan.md").write_text(plan_body, encoding="utf-8", newline="\n")
    return spec_dir


def test_clarify_audit_detects_markers_tbd_vague_ac_and_missing_out_of_scope(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    spec_body = """---
id: '000001'
kind: spec
title: Payment Retry Policy
status: draft
version: 0.1.0
created: '2026-12-03 10:00'
updated: '2026-12-03 10:00'
---

# 000001 — Payment Retry Policy

Retries use [NEEDS CLARIFICATION: exponential backoff or fixed delay?].
Jitter window is TBD.
Inline code examples like `[NEEDS CLARIFICATION: ignored]` and `TBD` are ignored.

```markdown
[NEEDS CLARIFICATION: ignored inside fenced code block]
```

## Acceptance Criteria

- [ ] **AC-1:** The system should retry fast when a payment fails.
"""
    plan_body = """# 000001 — Plan

Store retry state in [NEEDS CLARIFICATION: PostgreSQL or Redis?].
"""
    _init_project_with_spec(tmp_path, spec_body, plan_body=plan_body)
    capsys.readouterr()

    # JSON output mode
    rc = run_cli(["clarify", "000001", "--json"], cwd=tmp_path)
    captured = capsys.readouterr()
    assert rc == 1
    payload = json.loads(captured.out)
    assert payload["spec_id"] == "000001"
    assert payload["ready_for_clarified"] is False
    assert len(payload["markers"]) == 2
    assert payload["markers"][0]["index"] == 1
    assert "exponential backoff" in payload["markers"][0]["question"]
    assert payload["markers"][1]["index"] == 2
    assert payload["markers"][1]["file"].endswith("plan.md")

    codes = {f["code"] for f in payload["findings"]}
    assert "needs_clarification" in codes
    assert "tbd_or_todo" in codes
    assert "ac_missing_bdd_clauses" in codes
    assert "ac_vague_language" in codes
    assert "missing_out_of_scope" in codes

    # Human-readable text mode
    rc_text = run_cli(["clarify", "000001"], cwd=tmp_path)
    text_out = capsys.readouterr().out
    assert rc_text == 1
    assert "Open Clarification Markers:" in text_out
    assert "[NEEDS CLARIFICATION]" in text_out


def test_clarify_refuses_mark_clarified_when_blockers_remain(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    spec_body = """---
id: '000001'
kind: spec
title: Payment Retry Policy
status: draft
version: 0.1.0
created: '2026-12-03 10:00'
updated: '2026-12-03 10:00'
---

# 000001 — Payment Retry Policy

Timeout is [NEEDS CLARIFICATION: 5s or 30s?].

## Out of Scope

- Refunds

## Acceptance Criteria

- [ ] **AC-1:** **GIVEN** a failed charge, **WHEN** retried, **THEN** it completes within 30s.
"""
    spec_dir = _init_project_with_spec(tmp_path, spec_body)

    rc = run_cli(["clarify", "000001", "--mark-clarified"], cwd=tmp_path)
    err = capsys.readouterr().err
    assert rc == 1
    assert "unresolved clarification" in err
    assert "status: draft" in (spec_dir / "specification.md").read_text(encoding="utf-8")


def test_clarify_resolves_markers_logs_qa_and_marks_clarified(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    spec_body = """---
id: '000001'
kind: spec
title: Payment Retry Policy
status: draft
version: 0.1.0
created: '2026-12-03 10:00'
updated: '2026-12-03 10:00'
---

# 000001 — Payment Retry Policy

Timeout is [NEEDS CLARIFICATION: 5s or 30s?].

## Out of Scope

- Refunds

## Acceptance Criteria

- [ ] **AC-1:** **GIVEN** a failed charge, **WHEN** retried, **THEN** it completes within 30s.
"""
    plan_body = """# 000001 — Plan

State backend: [NEEDS CLARIFICATION: PostgreSQL or Redis?].
"""
    spec_dir = _init_project_with_spec(tmp_path, spec_body, plan_body=plan_body)
    capsys.readouterr()

    rc = run_cli(
        [
            "clarify",
            "000001",
            "--answer",
            "1=30 seconds",
            "--answer",
            "2=PostgreSQL",
            "--mark-clarified",
            "--json",
        ],
        cwd=tmp_path,
    )
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["ready_for_clarified"] is True
    assert payload["resolved_count"] == 2
    assert payload["transitioned_to_clarified"] is True
    assert payload["status"] == "clarified"
    assert payload["markers"] == []

    spec_text = (spec_dir / "specification.md").read_text(encoding="utf-8")
    plan_text = (spec_dir / "plan.md").read_text(encoding="utf-8")
    assert "Timeout is 30 seconds." in spec_text
    assert "State backend: PostgreSQL." in plan_text
    assert "## Clarifications" in spec_text
    assert "**Q:** 5s or 30s?" in spec_text
    assert "30 seconds" in spec_text
    assert "status: clarified" in spec_text

    roadmap = (tmp_path / "specs" / "ROADMAP.md").read_text(encoding="utf-8")
    assert "clarified" in roadmap


def test_clarify_interactive_mode_resolves_markers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    spec_body = """---
id: '000001'
kind: spec
title: Payment Retry Policy
status: draft
version: 0.1.0
created: '2026-12-03 10:00'
updated: '2026-12-03 10:00'
---

# 000001 — Payment Retry Policy

Max attempts: [NEEDS CLARIFICATION: 3 or 5?].

## Out of Scope

- Chargebacks

## Acceptance Criteria

- [ ] **AC-1:** **GIVEN** a transient gateway error, **WHEN** retried, **THEN** at most 3 attempts occur.
"""
    spec_dir = _init_project_with_spec(tmp_path, spec_body)
    answers = iter(["3 attempts"])
    monkeypatch.setattr(builtins, "input", lambda _prompt="": next(answers))

    rc = run_cli(["clarify", "000001", "--interactive", "--mark-clarified"], cwd=tmp_path)
    out = capsys.readouterr().out
    assert rc == 0
    assert "Transitioned 000001 to status: clarified" in out
    assert "Max attempts: 3 attempts." in (spec_dir / "specification.md").read_text(
        encoding="utf-8"
    )


def test_clarify_missing_acceptance_criteria_blocks_clarified(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    spec_body = """---
id: '000001'
kind: spec
title: Payment Retry Policy
status: draft
version: 0.1.0
created: '2026-12-03 10:00'
updated: '2026-12-03 10:00'
---

# 000001 — Payment Retry Policy

## Out of Scope

- Refunds
"""
    _init_project_with_spec(tmp_path, spec_body)
    capsys.readouterr()
    rc = run_cli(["clarify", "000001", "--json"], cwd=tmp_path)
    payload = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert payload["ready_for_clarified"] is False
    assert any(f["code"] == "missing_acceptance_criteria" for f in payload["findings"])


def test_clarify_error_handling_for_bad_args_and_unknown_spec(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run_cli(["init", "--project", "clarifydemo"], cwd=tmp_path) == 0

    rc_missing = run_cli(["clarify", "999999"], cwd=tmp_path)
    assert rc_missing == 1
    assert "not found" in capsys.readouterr().err

    rc_bad = run_cli(["clarify", "000001", "--answer", "not-valid"], cwd=tmp_path)
    assert rc_bad == 1
    assert "Invalid --answer" in capsys.readouterr().err


def test_mcp_toolset_clarify_audit_and_resolve(tmp_path: Path) -> None:
    spec_body = """---
id: '000001'
kind: spec
title: Payment Retry Policy
status: draft
version: 0.1.0
created: '2026-12-03 10:00'
updated: '2026-12-03 10:00'
---

# 000001 — Payment Retry Policy

Backoff strategy: [NEEDS CLARIFICATION: exponential with jitter?].

## Out of Scope

- Manual overrides

## Acceptance Criteria

- [ ] **AC-1:** **GIVEN** a 503 response, **WHEN** retried, **THEN** delay doubles each attempt.
"""
    _init_project_with_spec(tmp_path, spec_body)
    toolset = SpechatchMCPToolset(tmp_path)

    audit = toolset.clarify(spec_id="000001")
    assert audit["ready_for_clarified"] is False
    assert len(audit["markers"]) == 1

    resolved = toolset.clarify(
        spec_id="000001",
        answers={"1": "exponential backoff with full jitter"},
        mark_clarified=True,
    )
    assert resolved["ready_for_clarified"] is True
    assert resolved["resolved_count"] == 1
    assert resolved["transitioned_to_clarified"] is True
    assert resolved["status"] == "clarified"


@pytest.mark.parametrize("locale", ["en-US", "de-DE", "es-ES", "fr-FR", "it-IT"])
def test_newly_scaffolded_templates_pass_clarify_with_zero_findings(
    locale: str,
    tmp_path: Path,
) -> None:
    """000129 (AC-2, AC-3): Fresh spec/epic/bugfix/hotfix/code-review templates pass clarify in all 5 locales."""
    assert run_cli(["init", "--project", "bddcheck", "--lang", locale], cwd=tmp_path) == 0
    for kind, title in (
        ("spec", "User Profile"),
        ("epic", "Billing Epic"),
        ("bugfix", "Fix Cache Key"),
        ("hotfix", "Fix Prod Crash"),
        ("code-review", "Review Auth PR"),
    ):
        assert run_cli(["new", kind, title], cwd=tmp_path) == 0

    toolset = SpechatchMCPToolset(tmp_path)
    for sid in ("000001", "E-0001", "BUG-0001", "HF-0001", "CR-0001"):
        res = toolset.clarify(spec_id=sid)
        assert res["ready_for_clarified"] is True, f"{locale} {sid} blocked: {res}"
        assert res["findings"] == [], f"{locale} {sid} unexpected findings: {res['findings']}"


def test_clarify_accepts_legacy_iac_prefix_for_epics(tmp_path: Path) -> None:
    """000129 (AC-3): Legacy **IAC-1:** epic checklists remain accepted without blocking."""
    assert run_cli(["init", "--project", "legacydemo"], cwd=tmp_path) == 0
    epic_dir = tmp_path / "specs" / "epics" / "E-0001-legacy"
    epic_dir.mkdir(parents=True)
    (epic_dir / "EPIC.md").write_text(
        "---\nid: E-0001\nkind: epic\ntitle: Legacy Epic\nstatus: draft\n---\n\n"
        "# E-0001 — Legacy Epic\n\n## Out of Scope\n- None\n\n## Integration ACs\n"
        "- [ ] **IAC-1:** **GIVEN** all children done, **WHEN** verified, **THEN** passes.\n",
        encoding="utf-8",
    )
    toolset = SpechatchMCPToolset(tmp_path)
    res = toolset.clarify(spec_id="E-0001")
    assert res["ready_for_clarified"] is True
    assert res["findings"] == []
