"""Tests for spechatch roadmap summarize (Spec 000069)."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from spechatch.cli import run_cli


def _seed_sample_repo(tmp_path: Path) -> Path:
    assert run_cli(["init", "--project", "sumdemo"], cwd=tmp_path) == 0
    assert run_cli(["constitute"], cwd=tmp_path) == 0

    # Epic E-0001 (done, 2026-12-01)
    epic_dir = tmp_path / "specs" / "epics" / "E-0001-payments-core"
    epic_dir.mkdir(parents=True)
    (epic_dir / "EPIC.md").write_text(
        """---
id: E-0001
kind: epic
title: Payments Core Platform
status: done
version: 0.2.0
authors:
  - alice
created: '2026-11-20 09:00'
updated: '2026-12-01 12:00'
---

# E-0001 — Payments Core Platform

## Summary

Delivers unified checkout and webhook settlement across Stripe and Adyen.
""",
        encoding="utf-8",
    )

    # Spec 000001 (done, 2026-12-03, child of E-0001)
    spec_dir = tmp_path / "specs" / "000001-stripe-checkout"
    spec_dir.mkdir(parents=True)
    (spec_dir / "specification.md").write_text(
        """---
id: '000001'
kind: spec
title: Stripe Checkout & <script>safe</script>
status: done
version: 0.2.1
epic_id: E-0001
authors:
  - alice
  - bob
created: '2026-12-01 10:00'
updated: '2026-12-03 15:30'
files:
  - src/payments/stripe.py
  - src/payments/routes.py
tests:
  required: true
  files:
    - tests/test_stripe.py
---

# 000001 — Stripe Checkout

## Problem Statement

Customers need **one-click** checkout powered by `Stripe` with instant receipts.
""",
        encoding="utf-8",
    )
    (spec_dir / "tasks.md").write_text(
        "- [x] T-1 Implement adapter\n- [x] T-2 Add tests\n",
        encoding="utf-8",
    )

    # Hotfix HF-0001 (done, 2026-12-05)
    hf_dir = tmp_path / "specs" / "hotfixes"
    hf_dir.mkdir(parents=True)
    (hf_dir / "HF-0001-fix-timeout.md").write_text(
        """---
id: HF-0001
kind: hotfix
title: Fix Webhook Retry Timeout
status: done
version: 0.2.2
authors:
  - carol
created: '2026-12-05 08:00'
updated: '2026-12-05 09:00'
files:
  - src/payments/webhooks.py
---

# HF-0001 — Fix Webhook Retry Timeout

## Incident Summary

Prevents dropped webhook deliveries under transient gateway spikes.
""",
        encoding="utf-8",
    )

    # Active spec 000002 (in_progress, 2026-12-08)
    spec2_dir = tmp_path / "specs" / "000002-refunds-api"
    spec2_dir.mkdir(parents=True)
    (spec2_dir / "specification.md").write_text(
        """---
id: '000002'
kind: spec
title: Automated Refunds API
status: in_progress
epic_id: E-0001
authors:
  - bob
created: '2026-12-07 10:00'
updated: '2026-12-08 11:00'
---

# 000002 — Automated Refunds API

## Problem Statement

Enables support agents to trigger partial or full refunds safely.
""",
        encoding="utf-8",
    )
    (spec2_dir / "tasks.md").write_text(
        "- [x] T-1 Draft API\n- [ ] T-2 Wire provider\n",
        encoding="utf-8",
    )
    return tmp_path


def test_roadmap_summarize_engineering_vs_stakeholders_markdown(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-1: engineering includes IDs/tasks/file counts; stakeholders shows executive prose."""
    repo = _seed_sample_repo(tmp_path)
    capsys.readouterr()

    assert run_cli(["roadmap", "summarize", "--audience", "engineering"], cwd=repo) == 0
    eng_md = capsys.readouterr().out
    assert "# sumdemo — Engineering Summary" in eng_md
    assert "`000001`" in eng_md
    assert "2f / 1t" in eng_md
    assert "2/2" in eng_md
    assert "alice, bob" in eng_md
    assert "`000002`" in eng_md

    assert run_cli(["roadmap", "summarize", "--audience", "stakeholders"], cwd=repo) == 0
    stk_md = capsys.readouterr().out
    assert "# sumdemo — Stakeholder Summary" in stk_md
    assert "## What Shipped" in stk_md
    assert "### Epics & Major Initiatives" in stk_md
    assert "### New Capabilities" in stk_md
    assert "### Reliability & Fixes" in stk_md
    assert "Customers need one-click checkout powered by Stripe" in stk_md
    assert "2f / 1t" not in stk_md
    assert "src/payments/stripe.py" not in stk_md


def test_roadmap_summarize_all_five_formats_and_html_escaping(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-2: markdown, html (XSS-escaped), json, text, and csv all render validly."""
    repo = _seed_sample_repo(tmp_path)
    capsys.readouterr()

    # JSON
    assert run_cli(["roadmap", "summarize", "--format", "json"], cwd=repo) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project"] == "sumdemo"
    assert payload["metrics"]["shipped"] == 3
    assert payload["metrics"]["in_progress"] == 1
    assert payload["metrics"]["total"] == 4

    # HTML (verifies XSS escaping of <script>safe</script> in spec title)
    assert (
        run_cli(
            ["roadmap", "summarize", "--audience", "stakeholders", "--format", "html"], cwd=repo
        )
        == 0
    )
    html_out = capsys.readouterr().out
    assert "<!DOCTYPE html>" in html_out
    assert "<script>safe</script>" not in html_out
    assert "&lt;script&gt;safe&lt;/script&gt;" in html_out

    # TEXT
    assert run_cli(["roadmap", "summarize", "--format", "text"], cwd=repo) == 0
    txt_out = capsys.readouterr().out
    assert "SHIPPED SPECIFICATIONS" in txt_out
    assert "000001" in txt_out

    # CSV
    assert run_cli(["roadmap", "summarize", "--format", "csv"], cwd=repo) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(rows) == 4
    assert {r["id"] for r in rows} == {"E-0001", "000001", "HF-0001", "000002"}


def test_roadmap_summarize_date_filters_and_validation(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-3: --from and --to filter inclusively; invalid dates or inverted ranges exit 1."""
    repo = _seed_sample_repo(tmp_path)
    capsys.readouterr()

    assert (
        run_cli(
            [
                "roadmap",
                "summarize",
                "--from",
                "2026-12-03",
                "--to",
                "2026-12-05",
                "--format",
                "json",
            ],
            cwd=repo,
        )
        == 0
    )
    res = json.loads(capsys.readouterr().out)
    ids = [i["id"] for i in res["shipped"]]
    assert ids == ["000001", "HF-0001"]
    assert res["active"] == []

    # Invalid date format
    assert run_cli(["roadmap", "summarize", "--from", "12-03-2026"], cwd=repo) == 1
    assert "Expected YYYY-MM-DD" in capsys.readouterr().err

    # Inverted range (--from > --to)
    assert (
        run_cli(
            ["roadmap", "summarize", "--from", "2026-12-10", "--to", "2026-12-01"],
            cwd=repo,
        )
        == 1
    )
    assert "Invalid date range" in capsys.readouterr().err


def test_roadmap_summarize_status_epic_output_and_empty_state(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-4 & AC-5: --status, --epic, -o/--output, and empty result handling."""
    repo = _seed_sample_repo(tmp_path)
    capsys.readouterr()

    out_file = tmp_path / "reports" / "epic-summary.html"
    assert (
        run_cli(
            [
                "roadmap",
                "summarize",
                "--epic",
                "E-0001",
                "--status",
                "done",
                "--audience",
                "stakeholders",
                "--format",
                "html",
                "-o",
                str(out_file),
            ],
            cwd=repo,
        )
        == 0
    )
    msg = capsys.readouterr().out
    assert "Wrote stakeholders roadmap summary (html)" in msg
    assert out_file.is_file()
    html_text = out_file.read_text(encoding="utf-8")
    assert "Payments Core Platform" in html_text
    assert "Fix Webhook Retry Timeout" not in html_text
    assert "Automated Refunds API" not in html_text

    # Empty state (date window with 0 specs) exits 0 cleanly across all formats
    for fmt in ("markdown", "html", "json", "text", "csv"):
        assert (
            run_cli(
                ["roadmap", "summarize", "--from", "2099-01-01", "--format", fmt],
                cwd=repo,
            )
            == 0
        )
        out = capsys.readouterr().out
        if fmt == "json":
            assert json.loads(out)["metrics"]["total"] == 0
        elif fmt == "csv":
            assert len(list(csv.DictReader(io.StringIO(out)))) == 0
        else:
            assert "No specifications matched" in out


def test_roadmap_summarize_since_window_and_validation(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000104 (AC-1): --since resolves relative windows and rejects invalid or conflicting flags."""
    from datetime import date

    from spechatch.roadmap_summary import RoadmapSummaryError, parse_since_window

    ref = date(2026, 12, 18)
    assert parse_since_window("7d", today=ref) == date(2026, 12, 11)
    assert parse_since_window("2w", today=ref) == date(2026, 12, 4)
    assert parse_since_window("1m", today=ref) == date(2026, 11, 18)

    for bad in ("0d", "-5d", "abc", "7y", ""):
        with pytest.raises(RoadmapSummaryError):
            parse_since_window(bad, today=ref)

    repo = _seed_sample_repo(tmp_path)
    capsys.readouterr()

    # --since works cleanly via CLI
    assert run_cli(["roadmap", "summarize", "--since", "30d", "--format", "json"], cwd=repo) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["date_from"] is not None

    # --sort newest vs --sort oldest reorders shipped items deterministically
    assert run_cli(["roadmap", "summarize", "--sort", "newest", "--format", "json"], cwd=repo) == 0
    newest_ids = [i["id"] for i in json.loads(capsys.readouterr().out)["shipped"]]
    assert run_cli(["roadmap", "summarize", "--sort", "oldest", "--format", "json"], cwd=repo) == 0
    oldest_ids = [i["id"] for i in json.loads(capsys.readouterr().out)["shipped"]]
    assert newest_ids == list(reversed(oldest_ids))

    # --since + --from rejected
    assert run_cli(["roadmap", "summarize", "--since", "7d", "--from", "2026-12-01"], cwd=repo) == 1
    assert "cannot be used together" in capsys.readouterr().err

    # Invalid --since rejected
    assert run_cli(["roadmap", "summarize", "--since", "0d"], cwd=repo) == 1
    assert "Invalid --since" in capsys.readouterr().err


def test_roadmap_summary_webhook_payload_formatting_and_cap(tmp_path: Path) -> None:
    """000104 (AC-2): Summary payloads format cleanly across teams/slack/discord/json and cap highlights."""
    from spechatch.roadmap_notify import (
        MAX_WEBHOOK_HIGHLIGHTS,
        build_summary_event_data,
        format_direct_summary_payload,
    )
    from spechatch.roadmap_summary import RoadmapSummaryReport, SummaryItem, SummaryMetrics

    shipped = [
        SummaryItem(
            id="E-0001",
            kind="epic",
            title="Core Platform Epic",
            status="done",
            category="complete",
            version="1.0.0",
        )
    ] + [
        SummaryItem(
            id=f"{i:06d}",
            kind="spec",
            title=f"Feature {i}",
            status="done",
            category="complete",
            version=f"1.0.{i}",
        )
        for i in range(1, 15)
    ]
    report = RoadmapSummaryReport(
        project="demo",
        audience="stakeholders",
        date_from="2026-12-01",
        date_to="2026-12-18",
        metrics=SummaryMetrics(
            total=15,
            shipped=15,
            epics_shipped=1,
            features_shipped=14,
            tasks_done=30,
            tasks_total=30,
            versions=["1.0.0", "1.0.14"],
        ),
        shipped=shipped,
    )

    data = build_summary_event_data(report)
    assert data["mode"] == "chronological"
    assert len(data["highlights"]) == MAX_WEBHOOK_HIGHLIGHTS
    assert data["overflow_count"] == 5

    data_grouped = build_summary_event_data(report, mode="grouped")
    assert data_grouped["mode"] == "grouped"
    assert data_grouped["highlights"][0]["id"] == "E-0001"  # Epics grouped first
    assert data_grouped["highlights"][1]["id"] == "000014"  # Newest non-epic next

    data_oldest = build_summary_event_data(report, sort_order="oldest", mode="grouped")
    assert data_oldest["highlights"][0]["id"] == "E-0001"
    assert data_oldest["highlights"][1]["id"] == "000001"  # Oldest non-epic first when requested

    teams_grouped = json.loads(
        format_direct_summary_payload(report, payload_format="teams", mode="grouped").decode(
            "utf-8"
        )
    )
    grouped_card_str = json.dumps(teams_grouped["attachments"][0]["content"])
    assert "Shipped Epics" in grouped_card_str
    assert "Recent Highlights" in grouped_card_str

    teams = json.loads(
        format_direct_summary_payload(report, payload_format="teams").decode("utf-8")
    )
    assert teams["type"] == "message"
    card = teams["attachments"][0]["content"]
    assert card["type"] == "AdaptiveCard"
    assert "+5 more shipped item(s)" in json.dumps(card)

    slack = json.loads(
        format_direct_summary_payload(report, payload_format="slack").decode("utf-8")
    )
    assert "Roadmap Summary" in slack["text"]
    assert "+5 more shipped item(s)" in slack["text"]

    discord = json.loads(
        format_direct_summary_payload(report, payload_format="discord").decode("utf-8")
    )
    assert "Roadmap Summary" in discord["content"]

    raw_json = json.loads(
        format_direct_summary_payload(report, payload_format="json").decode("utf-8")
    )
    assert raw_json["event"] == "roadmap.summarized"
    assert raw_json["data"]["metrics"]["shipped"] == 15


def test_roadmap_summarize_direct_webhook_and_flag_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """000104 (AC-5, AC-6, AC-7): Standalone --webhook-url, HMAC signing, SSRF guard & flag checks."""
    import urllib.request

    repo = _seed_sample_repo(tmp_path)
    capsys.readouterr()

    # Conflicting / invalid flags fail without network calls
    assert run_cli(["roadmap", "summarize", "--webhook", "wh-1"], cwd=repo) == 1
    assert "--webhook requires --notify" in capsys.readouterr().err

    assert (
        run_cli(
            [
                "roadmap",
                "summarize",
                "--notify",
                "--webhook-url",
                "https://hooks.example.test/teams",
            ],
            cwd=repo,
        )
        == 1
    )
    assert "cannot be used together" in capsys.readouterr().err

    # SSRF metadata endpoint blocked
    assert (
        run_cli(
            [
                "roadmap",
                "summarize",
                "--webhook-url",
                "http://169.254.169.254/latest/meta-data/",
            ],
            cwd=repo,
        )
        == 1
    )
    assert "blocked for security" in capsys.readouterr().err

    # Standalone direct Teams delivery + HMAC signature
    captured: list[tuple[str, dict[str, str], bytes]] = []

    class _FakeResp:
        status = 200

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeResp:
        hdrs = {k.lower(): v for k, v in req.header_items()}
        captured.append((req.full_url, hdrs, req.data or b""))
        return _FakeResp()

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    rc = run_cli(
        [
            "roadmap",
            "summarize",
            "--audience",
            "stakeholders",
            "--webhook-url",
            "https://hooks.example.test/teams",
            "--webhook-format",
            "teams",
            "--webhook-secret",
            "top-secret-key",
        ],
        cwd=repo,
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Delivered roadmap summary (teams)" in out
    assert "top-secret-key" not in out
    assert len(captured) == 1
    url, hdrs, body = captured[0]
    assert url == "https://hooks.example.test/teams"
    assert hdrs["x-spechatch-event"] == "roadmap.summarized"
    assert hdrs["x-spechatch-signature-256"].startswith("sha256=")
    parsed = json.loads(body.decode("utf-8"))
    assert parsed["attachments"][0]["content"]["type"] == "AdaptiveCard"


def test_bundled_roadmap_summarize_skill_documents_since_and_webhook_flags_all_locales() -> None:
    """000104 (AC-8): Core spechatch-roadmap-summarize skill documents new flags in all 5 locales."""
    from spechatch.agents import render_skill
    from spechatch.config import ProjectConfig
    from spechatch.i18n import SUPPORTED_LOCALES

    cfg = ProjectConfig(project="demo")
    for locale in SUPPORTED_LOCALES:
        rendered = render_skill("spechatch-roadmap-summarize", cfg, locale=locale)
        assert "--since" in rendered
        assert "--notify" in rendered
        assert "--webhook" in rendered
        assert "--webhook-url" in rendered
