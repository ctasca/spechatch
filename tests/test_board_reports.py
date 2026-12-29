"""Tests for Shared Board Reports Engine and Typed POST Board Reports API (000152)."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request as UrlRequest
from urllib.request import urlopen

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlmodel import Session, select

from spechatch.board_local import create_local_board_server
from spechatch.board_reports import BoardReportRequest
from spechatch.config import (
    default_project_config,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.incubator.app import create_app
from spechatch.incubator.crypto import new_id
from spechatch.incubator.database import clear_engine_cache, get_db_engine
from spechatch.incubator.models import (
    DecisionLedgerRow,
    LessonLedgerRow,
    Project,
    SpecLedgerRow,
    SpecLink,
)
from spechatch.settings import get_settings


def _post_json(
    url: str,
    body: bytes,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, object]]:
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = UrlRequest(url, data=body, headers=req_headers, method="POST")
    try:
        with urlopen(req, timeout=5) as resp:  # noqa: S310 - loopback 127.0.0.1 test server
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {"detail": raw}
        return exc.code, parsed


def _seed_local_workspace(tmp_path: Path) -> Path:
    cfg = default_project_config("demo-reports")
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg), encoding="utf-8"
    )
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)

    epic_dir = specs_dir / "epics" / "E-0001-reports"
    epic_dir.mkdir(parents=True, exist_ok=True)
    (epic_dir / "EPIC.md").write_text(
        "---\nid: E-0001\nkind: epic\ntitle: Reports Hub\nstatus: in_progress\n"
        "created: 2026-12-01 10:00\nupdated: 2026-12-20 10:00\n---\n\n# E-0001\n",
        encoding="utf-8",
    )

    spec_dir = specs_dir / "000001-shipped-feature"
    spec_dir.mkdir(parents=True, exist_ok=True)
    (spec_dir / "specification.md").write_text(
        "---\nid: '000001'\nkind: spec\ntitle: Shipped Feature\nstatus: done\n"
        "epic_id: E-0001\nversion: 0.2.0\nestimate: 5\n"
        "created: 2026-12-10 10:00\nupdated: 2026-12-15 10:00\n---\n\n# 000001\n",
        encoding="utf-8",
    )
    (spec_dir / "tasks.md").write_text("- [x] T1\n- [x] T2\n", encoding="utf-8")

    bug_dir = specs_dir / "bugfixes"
    bug_dir.mkdir(parents=True, exist_ok=True)
    (bug_dir / "BUG-0001-fix-crash.md").write_text(
        "---\nid: BUG-0001\nkind: bugfix\ntitle: Fix Crash\nstatus: done\n"
        "version: 0.2.1\nestimate: 2\n"
        "created: 2026-12-16 10:00\nupdated: 2026-12-18 10:00\n---\n\n# BUG-0001\n",
        encoding="utf-8",
    )

    wip_dir = specs_dir / "000002-active-work"
    wip_dir.mkdir(parents=True, exist_ok=True)
    (wip_dir / "specification.md").write_text(
        "---\nid: '000002'\nkind: spec\ntitle: Active Work\nstatus: in_progress\n"
        "epic_id: E-0001\nestimate: 3\n"
        "created: 2026-12-19 10:00\nupdated: 2026-12-20 10:00\n---\n\n# 000002\n",
        encoding="utf-8",
    )
    return tmp_path


def _setup_incubator_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TestClient, str, str, str]:
    db_url = f"sqlite:///{(tmp_path / 'board_reports.db').as_posix()}"
    admin_key = "shk_test_admin_reports_key_000152"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "AdminPassword123!")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", admin_key)
    get_settings.cache_clear()
    clear_engine_cache()

    client = TestClient(create_app(run_startup=True))
    client.__enter__()
    admin_hdr = {"Authorization": f"Bearer {admin_key}"}

    assert (
        client.post(
            "/api/spechatch/v1/projects",
            json={"slug": "alpha", "name": "Alpha App"},
            headers=admin_hdr,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/spechatch/v1/projects",
            json={"slug": "beta", "name": "Beta Empty"},
            headers=admin_hdr,
        ).status_code
        == 201
    )

    u_resp = client.post(
        "/api/spechatch/v1/users",
        json={
            "username": "alice_reports",
            "password": "AlicePassword123!",
            "full_name": "Alice Reports",
            "role": "member",
            "actor_type": "human",
        },
        headers=admin_hdr,
    )
    assert u_resp.status_code == 201
    alice_id = u_resp.json()["id"]
    assert (
        client.post(
            "/api/spechatch/v1/projects/alpha/members",
            json={"user_id": alice_id, "role": "viewer"},
            headers=admin_hdr,
        ).status_code
        == 201
    )
    k_resp = client.post(
        f"/api/spechatch/v1/users/{alice_id}/api-keys",
        json={"name": "alice-reports-key"},
        headers=admin_hdr,
    )
    assert k_resp.status_code == 201
    alice_key = k_resp.json()["api_key"]

    engine = get_db_engine()
    now = datetime.now(UTC)
    with Session(engine) as session:
        alpha = session.exec(select(Project).where(Project.slug == "alpha")).one()
        assert alpha.id is not None
        session.add_all(
            [
                SpecLedgerRow(
                    id=new_id("spc"),
                    project_id=alpha.id,
                    spec_id="E-0001",
                    kind="epic",
                    title="Reports Hub",
                    status="in_progress",
                    tasks_done=0,
                    tasks_total=0,
                    updated_at=now,
                ),
                SpecLedgerRow(
                    id=new_id("spc"),
                    project_id=alpha.id,
                    spec_id="000001",
                    kind="spec",
                    title="Shipped Feature",
                    status="done",
                    epic_id="E-0001",
                    version="0.2.0",
                    estimate=5,
                    tasks_done=2,
                    tasks_total=2,
                    updated_at=now,
                ),
                SpecLedgerRow(
                    id=new_id("spc"),
                    project_id=alpha.id,
                    spec_id="BUG-0001",
                    kind="bugfix",
                    title="Fix Crash",
                    status="done",
                    version="0.2.1",
                    estimate=2,
                    tasks_done=1,
                    tasks_total=1,
                    updated_at=now,
                ),
                DecisionLedgerRow(
                    id=new_id("dec"),
                    project_id=alpha.id,
                    decision_id="DEC-0001",
                    status="active",
                    choice="Use typed POST reports endpoint",
                    reason="Pydantic validation without query parameters",
                    specs_json=json.dumps(["000001"]),
                ),
                LessonLedgerRow(
                    id=new_id("les"),
                    project_id=alpha.id,
                    lesson_id="LL-0001",
                    title="Always validate report bounds",
                    status="active",
                    severity="medium",
                    source_spec="BUG-0001",
                ),
                SpecLink(
                    id=new_id("lnk"),
                    project_id=alpha.id,
                    spec_id="000001",
                    provider="github",
                    kind="pr",
                    ref="#42",
                    url="https://github.com/example/repo/pull/42",
                    relation="implements",
                ),
            ]
        )
        session.commit()

    return client, admin_key, alice_key, db_url


def test_board_report_request_strict_validation_ac1() -> None:
    """000152 (AC-1): BoardReportRequest enforces extra='forbid' and date range validation."""
    valid = BoardReportRequest(
        report_type="roadmap_summary",
        audience="stakeholders",
        date_from="2026-12-01",
        date_to="2026-12-29",
    )
    assert valid.report_type == "roadmap_summary"

    with pytest.raises(ValidationError):
        BoardReportRequest.model_validate(
            {"report_type": "roadmap_summary", "unexpected_param": True}
        )

    with pytest.raises(ValidationError):
        BoardReportRequest.model_validate({"report_type": "unknown_report"})

    with pytest.raises(ValidationError):
        BoardReportRequest.model_validate(
            {
                "report_type": "retro",
                "date_from": "2026-12-29",
                "date_to": "2026-12-01",
            }
        )


def test_local_board_reports_all_four_types_and_errors_ac2(tmp_path: Path) -> None:
    """000152 (AC-2): Local board POST /board/reports serves all 4 report types and handles errors."""
    workspace = _seed_local_workspace(tmp_path)
    cfg = load_project_config(workspace / "spechatch.project.yml")
    server = create_local_board_server(cfg, workspace, port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/api/spechatch/v1/projects/{cfg.project}/board/reports"

    try:
        # 1. roadmap_summary
        code, data = _post_json(
            url,
            json.dumps({"report_type": "roadmap_summary", "audience": "stakeholders"}).encode(
                "utf-8"
            ),
        )
        assert code == 200
        assert data["source_mode"] == "local"
        assert data["report_type"] == "roadmap_summary"
        assert "Shipped Feature" in str(data["markdown"])
        assert isinstance(data["payload"], dict)

        # 2. retro
        code, data = _post_json(
            url,
            json.dumps({"report_type": "retro", "window": "all"}).encode("utf-8"),
        )
        assert code == 200
        assert data["source_mode"] == "local"
        assert data["report_type"] == "retro"
        assert "Retrospective" in str(data["markdown"])
        assert data["payload"]["velocity"]["total_points_delivered"] == 7  # type: ignore[index]

        # 3. changelog
        code, data = _post_json(
            url,
            json.dumps({"report_type": "changelog", "include_unreleased": True}).encode("utf-8"),
        )
        assert code == 200
        assert data["report_type"] == "changelog"
        assert "0.2.1" in str(data["markdown"])
        assert "0.2.0" in str(data["markdown"])

        # 4. estimate_calibrate
        code, data = _post_json(
            url,
            json.dumps({"report_type": "estimate_calibrate", "limit_per_card": 5}).encode("utf-8"),
        )
        assert code == 200
        assert data["report_type"] == "estimate_calibrate"
        assert "5 pts" in str(data["markdown"])
        assert data["payload"]["total_estimated_done"] == 2  # type: ignore[index]

        # Error cases: unknown field -> 422, bad JSON -> 400, oversized -> 413, bad version -> 422
        code, _ = _post_json(
            url,
            json.dumps({"report_type": "retro", "bogus": 1}).encode("utf-8"),
        )
        assert code == 422

        code, _ = _post_json(url, b"{not-json")
        assert code == 400

        code, _ = _post_json(url, b" " * 70000)
        assert code == 413

        code, _ = _post_json(
            url,
            json.dumps({"report_type": "changelog", "version": "9.9.9"}).encode("utf-8"),
        )
        assert code == 422
    finally:
        server.shutdown()
        server.server_close()


def test_incubator_board_reports_auth_csrf_and_all_four_types_ac3(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """000152 (AC-3): Incubator POST /board/reports enforces RBAC, CSRF, validation, and 4 reports."""
    client, admin_key, alice_key, _ = _setup_incubator_env(tmp_path, monkeypatch)
    try:
        alpha_url = "/api/spechatch/v1/projects/alpha/board/reports"
        beta_url = "/api/spechatch/v1/projects/beta/board/reports"
        alice_hdr = {"Authorization": f"Bearer {alice_key}"}
        admin_hdr = {"Authorization": f"Bearer {admin_key}"}

        # 1. Unauthenticated -> 401
        r = client.post(alpha_url, json={"report_type": "roadmap_summary"})
        assert r.status_code == 401

        # 2. Cross-project RBAC isolation -> 403
        r = client.post(beta_url, json={"report_type": "roadmap_summary"}, headers=alice_hdr)
        assert r.status_code == 403

        # 3. Mint board cookie session for alice on alpha
        sess_resp = client.post(
            "/api/spechatch/v1/projects/alpha/board/session",
            json={},
            headers=alice_hdr,
        )
        assert sess_resp.status_code == 200
        launch_url = sess_resp.json()["launch_url"]
        redeem_resp = client.get(launch_url, follow_redirects=False)
        assert redeem_resp.status_code == 303

        # Cookie auth WITHOUT X-SpecHatch-Board: 1 -> 403 CSRF
        r = client.post(alpha_url, json={"report_type": "roadmap_summary"})
        assert r.status_code == 403
        assert "CSRF" in r.json()["detail"]

        # Cookie auth WITH X-SpecHatch-Board: 1 -> 200 for all 4 report types
        csrf_hdr = {"X-SpecHatch-Board": "1"}
        for req_body in (
            {"report_type": "roadmap_summary", "audience": "stakeholders"},
            {"report_type": "retro", "window": "30d"},
            {"report_type": "changelog", "include_unreleased": True},
            {"report_type": "estimate_calibrate", "limit_per_card": 3},
        ):
            resp = client.post(alpha_url, json=req_body, headers=csrf_hdr)
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["source_mode"] == "incubator"
            assert body["report_type"] == req_body["report_type"]
            assert body["markdown"].strip()
            assert isinstance(body["payload"], dict)
            if req_body["report_type"] == "changelog":
                assert "### Features" in body["markdown"]
                assert "Shipped Feature" in body["markdown"]
                assert "### Bug Fixes" in body["markdown"]
                assert "Fix Crash" in body["markdown"]

        # Bearer API key auth works without CSRF header
        r = client.post(alpha_url, json={"report_type": "estimate_calibrate"}, headers=alice_hdr)
        assert r.status_code == 200
        assert r.json()["payload"]["total_estimated_done"] == 2

        # Strict extra='forbid' -> 422
        r = client.post(
            alpha_url,
            json={"report_type": "retro", "unknown_field": "nope"},
            headers=alice_hdr,
        )
        assert r.status_code == 422

        # Unknown changelog version -> 422
        r = client.post(
            alpha_url,
            json={"report_type": "changelog", "version": "9.9.9"},
            headers=alice_hdr,
        )
        assert r.status_code == 422

        # Empty project (beta) returns 200 for all 4 report types
        for rtype in ("roadmap_summary", "retro", "changelog", "estimate_calibrate"):
            r = client.post(beta_url, json={"report_type": rtype}, headers=admin_hdr)
            assert r.status_code == 200, r.text
            assert r.json()["source_mode"] == "incubator"
    finally:
        client.__exit__(None, None, None)
        clear_engine_cache()
        get_settings.cache_clear()


def test_incubator_bulk_upsert_preserves_spec_dates_for_report_windows_hf0034(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HF-0034 (AC-1): Bulk roadmap sync preserves frontmatter dates so 7d and From/To filter accurately."""
    client, admin_key, _, _ = _setup_incubator_env(tmp_path, monkeypatch)
    try:
        admin_hdr = {"Authorization": f"Bearer {admin_key}"}
        bulk_url = "/api/spechatch/v1/projects/beta/roadmap/bulk"
        beta_reports_url = "/api/spechatch/v1/projects/beta/board/reports"

        # Seed two specs with distinct historical vs. recent frontmatter dates
        r = client.post(
            bulk_url,
            json={
                "specs": [
                    {
                        "spec_id": "000010",
                        "kind": "spec",
                        "title": "Old Shipped Spec",
                        "status": "done",
                        "version": "0.1.0",
                        "created_at": "2026-10-01T10:00:00+00:00",
                        "updated_at": "2026-10-15T10:00:00+00:00",
                    },
                    {
                        "spec_id": "000011",
                        "kind": "spec",
                        "title": "Recent Shipped Spec",
                        "status": "done",
                        "version": "0.2.0",
                        "created_at": "2026-12-20T10:00:00+00:00",
                        "updated_at": "2026-12-28T10:00:00+00:00",
                    },
                ]
            },
            headers=admin_hdr,
        )
        assert r.status_code == 200, r.text
        assert r.json()["created"] == 2

        # Explicit From/To for October returns ONLY 000010
        oct_resp = client.post(
            beta_reports_url,
            json={
                "report_type": "roadmap_summary",
                "date_from": "2026-10-01",
                "date_to": "2026-10-31",
            },
            headers=admin_hdr,
        )
        assert oct_resp.status_code == 200
        oct_ids = [it["id"] for it in oct_resp.json()["payload"]["shipped"]]
        assert oct_ids == ["000010"]

        # Explicit From/To for late December returns ONLY 000011
        dec_resp = client.post(
            beta_reports_url,
            json={
                "report_type": "roadmap_summary",
                "date_from": "2026-12-25",
                "date_to": "2026-12-31",
            },
            headers=admin_hdr,
        )
        assert dec_resp.status_code == 200
        dec_ids = [it["id"] for it in dec_resp.json()["payload"]["shipped"]]
        assert dec_ids == ["000011"]
    finally:
        client.__exit__(None, None, None)
        clear_engine_cache()
        get_settings.cache_clear()


def test_board_reports_understand_briefs_local_and_incubator_000154(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """000154 (AC-1): report_type='understand' works in Local & Incubator modes and returns 422 on invalid spec_id."""
    # Missing spec_id fails strict Pydantic validation
    with pytest.raises(ValidationError):
        BoardReportRequest.model_validate({"report_type": "understand"})

    # 1. Local mode via HTTP server
    local_dir = tmp_path / "local_ws"
    local_dir.mkdir(parents=True, exist_ok=True)
    workspace = _seed_local_workspace(local_dir)
    cfg = load_project_config(workspace / "spechatch.project.yml")
    server = create_local_board_server(cfg, workspace, port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    local_url = f"http://127.0.0.1:{port}/api/spechatch/v1/projects/{cfg.project}/board/reports"
    try:
        for aud in ("non-technical", "technical"):
            code, data = _post_json(
                local_url,
                json.dumps(
                    {
                        "report_type": "understand",
                        "spec_id": "000001",
                        "brief_audience": aud,
                    }
                ).encode("utf-8"),
            )
            assert code == 200
            assert data["source_mode"] == "local"
            assert data["report_type"] == "understand"
            assert "Shipped Feature" in str(data["markdown"])
            assert data["payload"]["id"] == "000001"  # type: ignore[index]

        # Unknown spec_id -> 422
        code, _ = _post_json(
            local_url,
            json.dumps({"report_type": "understand", "spec_id": "999999"}).encode("utf-8"),
        )
        assert code == 422
    finally:
        server.shutdown()
        server.server_close()

    # 2. Incubator mode via TestClient
    inc_dir = tmp_path / "inc_db"
    inc_dir.mkdir(parents=True, exist_ok=True)
    client, _, alice_key, _ = _setup_incubator_env(inc_dir, monkeypatch)
    try:
        alpha_url = "/api/spechatch/v1/projects/alpha/board/reports"
        alice_hdr = {"Authorization": f"Bearer {alice_key}"}

        for aud in ("non-technical", "technical"):
            resp = client.post(
                alpha_url,
                json={
                    "report_type": "understand",
                    "spec_id": "E-0001",
                    "brief_audience": aud,
                },
                headers=alice_hdr,
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["source_mode"] == "incubator"
            assert body["report_type"] == "understand"
            assert "Reports Hub" in body["markdown"]
            assert "No implementation source files recorded" not in body["markdown"]
            assert "Verification & Acceptance Criteria (0/0)" not in body["markdown"]
            assert "## Delivery & Test Health" in body["markdown"]
            assert body["payload"]["id"] == "E-0001"
            assert len(body["payload"]["children"]) == 1

        # Missing spec_id -> 422, unknown spec_id -> 422
        r_missing = client.post(
            alpha_url,
            json={"report_type": "understand"},
            headers=alice_hdr,
        )
        assert r_missing.status_code == 422

        r_unknown = client.post(
            alpha_url,
            json={"report_type": "understand", "spec_id": "999999"},
            headers=alice_hdr,
        )
        assert r_unknown.status_code == 422
    finally:
        client.__exit__(None, None, None)
        clear_engine_cache()
        get_settings.cache_clear()
