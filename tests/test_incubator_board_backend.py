from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlmodel import Session, select

from spechatch.incubator.app import create_app
from spechatch.incubator.crypto import hash_secret
from spechatch.incubator.database import (
    clear_engine_cache,
    downgrade_migrations,
    get_db_engine,
    run_migrations,
)
from spechatch.incubator.events import get_event_bus
from spechatch.incubator.models import BoardSession
from spechatch.incubator.routes_board import BOARD_COOKIE_NAME, BOARD_CSP
from spechatch.settings import get_settings


def _setup_board_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, str, str, str]:
    db_url = f"sqlite:///{(tmp_path / 'board_backend.db').as_posix()}"
    admin_key = "shk_test_admin_board_key_000121"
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

    # Create two isolated projects: alpha and beta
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
            json={"slug": "beta", "name": "Beta App"},
            headers=admin_hdr,
        ).status_code
        == 201
    )

    # Create a viewer user restricted strictly to project alpha
    u_resp = client.post(
        "/api/spechatch/v1/users",
        json={
            "username": "alice_viewer",
            "password": "AlicePassword123!",
            "full_name": "Alice Viewer",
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
        json={"name": "alice-board-key"},
        headers=admin_hdr,
    )
    assert k_resp.status_code == 201
    alice_key = k_resp.json()["api_key"]

    return client, admin_key, alice_key, db_url


def test_board_session_ticket_redeem_safari_cookie_csp_and_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """000121 (AC-1..AC-5): Full handshake, security headers, isolation, SSE, and logout."""
    client, admin_key, alice_key, db_url = _setup_board_env(tmp_path, monkeypatch)
    admin_hdr = {"Authorization": f"Bearer {admin_key}"}
    alice_hdr = {"Authorization": f"Bearer {alice_key}"}

    # Seed alpha with an epic, child spec, link, and lease
    assert (
        client.post(
            "/api/spechatch/v1/projects/alpha/roadmap/bulk",
            json={
                "specs": [
                    {
                        "spec_id": "E-0001",
                        "kind": "epic",
                        "title": "Board Epic",
                        "status": "in_progress",
                    },
                    {
                        "spec_id": "000001",
                        "kind": "spec",
                        "title": "First Child Spec",
                        "status": "approved",
                        "epic_id": "E-0001",
                        "depends_on": [],
                        "links": [
                            {
                                "provider": "jira",
                                "kind": "issue",
                                "ref": "PROJ-42",
                                "url": "https://acme.atlassian.net/browse/PROJ-42",
                                "relation": "implements",
                            }
                        ],
                    },
                ]
            },
            headers=admin_hdr,
        ).status_code
        == 200
    )

    # AC-1: Invalid key -> 401; alice on beta (no membership) -> 403
    assert (
        client.post(
            "/api/spechatch/v1/projects/alpha/board/session",
            headers={"Authorization": "Bearer shk_invalid"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/spechatch/v1/projects/beta/board/session",
            headers=alice_hdr,
        ).status_code
        == 403
    )

    # AC-1: Alice mints single-use 30s ticket for alpha; launch_url contains zero API key material
    sess_resp = client.post(
        "/api/spechatch/v1/projects/alpha/board/session",
        json={"ttl_seconds": 3600, "view": "graph"},
        headers=alice_hdr,
    )
    assert sess_resp.status_code == 200
    sess_body = sess_resp.json()
    assert sess_body["expires_in_seconds"] == 30
    assert sess_body["session_ttl_seconds"] == 3600
    assert alice_key not in sess_body["launch_url"]
    assert sess_body["launch_url"].endswith("#view=graph")

    parsed = urlparse(sess_body["launch_url"])
    ticket = parse_qs(parsed.query)["ticket"][0]
    assert len(ticket) >= 32

    # Verify DB stores SHA-256 hash, never plaintext ticket
    engine = get_db_engine(db_url)
    with Session(engine) as db:
        row = db.exec(select(BoardSession)).first()
        assert row is not None
        assert row.ticket_hash == hash_secret(ticket)
        assert row.ticket_hash != ticket
        assert row.session_hash is None

    # AC-2: Cross-project redeem rejected
    assert (
        client.get(
            f"/ui/projects/beta/board/redeem?ticket={ticket}",
            follow_redirects=False,
        ).status_code
        == 401
    )

    # AC-2: Local HTTP redeem (Safari-safe: no Secure flag over plain http://)
    redeem_resp = client.get(
        f"/ui/projects/alpha/board/redeem?ticket={ticket}",
        follow_redirects=False,
    )
    assert redeem_resp.status_code == 303
    assert redeem_resp.headers["location"] == "/ui/projects/alpha/board"
    set_cookie_hdr = redeem_resp.headers["set-cookie"]
    assert f"{BOARD_COOKIE_NAME}=" in set_cookie_hdr
    assert "HttpOnly" in set_cookie_hdr
    assert "SameSite=strict" in set_cookie_hdr.replace("SameSite=Strict", "SameSite=strict")
    assert "; Secure" not in set_cookie_hdr
    cookie_val = redeem_resp.cookies[BOARD_COOKIE_NAME]

    # AC-2: Replaying the burned ticket is rejected (401)
    assert (
        client.get(
            f"/ui/projects/alpha/board/redeem?ticket={ticket}",
            follow_redirects=False,
        ).status_code
        == 401
    )

    # AC-2: HTTPS / X-Forwarded-Proto: https sets Secure flag on cookie
    sess_https = client.post(
        "/api/spechatch/v1/projects/alpha/board/session",
        headers={**alice_hdr, "X-Forwarded-Proto": "https"},
    )
    assert sess_https.status_code == 200
    assert sess_https.json()["launch_url"].startswith("https://")
    ticket_https = parse_qs(urlparse(sess_https.json()["launch_url"]).query)["ticket"][0]
    redeem_https = client.get(
        f"/ui/projects/alpha/board/redeem?ticket={ticket_https}",
        headers={"X-Forwarded-Proto": "https"},
        follow_redirects=False,
    )
    assert redeem_https.status_code == 303
    assert "Secure" in redeem_https.headers["set-cookie"]

    # AC-2: Expired ticket rejected (401)
    sess_exp = client.post("/api/spechatch/v1/projects/alpha/board/session", headers=alice_hdr)
    ticket_exp = parse_qs(urlparse(sess_exp.json()["launch_url"]).query)["ticket"][0]
    with Session(engine) as db:
        exp_row = db.exec(
            select(BoardSession).where(BoardSession.ticket_hash == hash_secret(ticket_exp))
        ).first()
        assert exp_row is not None
        exp_row.ticket_expires_at = datetime.now(UTC) - timedelta(seconds=5)
        db.add(exp_row)
        db.commit()
    assert (
        client.get(
            f"/ui/projects/alpha/board/redeem?ticket={ticket_exp}",
            follow_redirects=False,
        ).status_code
        == 401
    )

    # AC-3: Unauthenticated GET /ui/projects/alpha/board -> 401
    anon_client = TestClient(create_app(run_startup=False))
    assert anon_client.get("/ui/projects/alpha/board").status_code == 401

    # AC-3: Authenticated with alpha cookie -> 200 + strict CSP & security headers
    cookie_hdr = {"Cookie": f"{BOARD_COOKIE_NAME}={cookie_val}"}

    page_resp = anon_client.get(
        "/ui/projects/alpha/board",
        headers=cookie_hdr,
    )
    assert page_resp.status_code == 200
    assert page_resp.headers["content-security-policy"] == BOARD_CSP
    assert "'unsafe-inline'" not in page_resp.headers["content-security-policy"]
    assert page_resp.headers["x-frame-options"] == "DENY"
    assert page_resp.headers["x-content-type-options"] == "nosniff"
    assert page_resp.headers["referrer-policy"] == "no-referrer"
    assert page_resp.headers["cache-control"] == "no-store"

    # AC-3: Cross-project cookie isolation (alpha cookie rejected on beta)
    assert (
        anon_client.get(
            "/ui/projects/beta/board",
            headers=cookie_hdr,
        ).status_code
        == 401
    )

    # Static asset allowlist (board.js/board.css ok, traversal & unlisted files 404)
    assert anon_client.get("/ui/static/board.js").status_code == 200
    assert anon_client.get("/ui/static/board.css").status_code == 200
    icon_resp = anon_client.get("/ui/static/spechatch-icon.svg")
    assert icon_resp.status_code == 200
    assert "image/svg+xml" in icon_resp.headers["content-type"]
    assert anon_client.get("/ui/static/board.html").status_code == 404
    assert anon_client.get("/ui/static/..%2Fmodels.py").status_code == 404

    # AC-4: Board Data API succeeds with alpha cookie & returns typed nodes/edges/links
    data_resp = anon_client.get(
        "/api/spechatch/v1/projects/alpha/board/data",
        headers=cookie_hdr,
    )
    assert data_resp.status_code == 200
    data = data_resp.json()
    assert data["project"]["slug"] == "alpha"
    assert data["summary"]["total"] == 2
    assert any(n["id"] == "000001" and n["links"][0]["ref"] == "PROJ-42" for n in data["nodes"])
    assert {"source": "E-0001", "target": "000001", "kind": "epic", "stale": False} in data["edges"]

    # AC-4: Cross-project cookie rejected on /board/data and /events
    assert (
        anon_client.get(
            "/api/spechatch/v1/projects/beta/board/data",
            headers=cookie_hdr,
        ).status_code
        == 401
    )
    assert (
        anon_client.get(
            "/api/spechatch/v1/projects/beta/events?replay=1&max_events=1",
            headers=cookie_hdr,
        ).status_code
        == 401
    )

    # AC-4: Cookie-authenticated SSE stream works on alpha
    get_event_bus().publish(
        project_slug="alpha",
        event="spec.updated",
        actor="admin",
        spec_id="000001",
        data={"status": "in_progress"},
    )
    sse_resp = anon_client.get(
        "/api/spechatch/v1/projects/alpha/events?replay=1&max_events=1",
        headers=cookie_hdr,
    )
    assert sse_resp.status_code == 200
    assert "event: spec.updated" in sse_resp.text

    # AC-4: Board cookie is strictly read-only — rejected on mutating Incubator routes
    assert (
        anon_client.post(
            "/api/spechatch/v1/projects/alpha/roadmap",
            json={"spec_id": "000099", "kind": "spec", "title": "Hack", "status": "draft"},
            headers=cookie_hdr,
        ).status_code
        == 401
    )
    assert (
        anon_client.post(
            "/api/spechatch/v1/projects/alpha/specs/000001/links",
            json={"provider": "custom", "kind": "custom", "ref": "x", "url": "https://example.com"},
            headers=cookie_hdr,
        ).status_code
        == 401
    )

    # AC-5: Logout requires X-SpecHatch-Board: 1 CSRF guard header
    assert (
        anon_client.post(
            "/api/spechatch/v1/projects/alpha/board/logout",
            headers=cookie_hdr,
        ).status_code
        == 403
    )
    logout_resp = anon_client.post(
        "/api/spechatch/v1/projects/alpha/board/logout",
        headers={"X-SpecHatch-Board": "1", **cookie_hdr},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json()["revoked"] is True

    # After logout, old cookie is permanently rejected
    assert (
        anon_client.get(
            "/ui/projects/alpha/board",
            headers=cookie_hdr,
        ).status_code
        == 401
    )
    assert (
        anon_client.get(
            "/api/spechatch/v1/projects/alpha/board/data",
            headers=cookie_hdr,
        ).status_code
        == 401
    )


def test_board_sessions_migration_upgrade_and_downgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """000121 (AC-6): Migration 0013_board_sessions upgrades & downgrades cleanly."""
    db_url = f"sqlite:///{tmp_path / 'board_mig.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    get_settings.cache_clear()
    clear_engine_cache()

    run_migrations("head", database_url=db_url)
    engine = get_db_engine(db_url)
    assert "spechatch_board_sessions" in set(inspect(engine).get_table_names())

    downgrade_migrations("0012_spec_links", database_url=db_url)
    assert "spechatch_board_sessions" not in set(inspect(engine).get_table_names())

    run_migrations("head", database_url=db_url)
    assert "spechatch_board_sessions" in set(inspect(engine).get_table_names())


def test_board_in_review_column_positioned_after_in_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF-0024 (AC-1..AC-3): in_review appears immediately after in_progress and before done."""
    client, admin_key, alice_key, _db_url = _setup_board_env(tmp_path, monkeypatch)
    admin_hdr = {"Authorization": f"Bearer {admin_key}"}
    alice_hdr = {"Authorization": f"Bearer {alice_key}"}

    # Redeem board session cookie for alice on alpha
    sess_resp = client.post("/api/spechatch/v1/projects/alpha/board/session", headers=alice_hdr)
    assert sess_resp.status_code == 200
    ticket = parse_qs(urlparse(sess_resp.json()["launch_url"]).query)["ticket"][0]
    redeem_resp = client.get(
        f"/ui/projects/alpha/board/redeem?ticket={ticket}",
        follow_redirects=False,
    )
    assert redeem_resp.status_code == 303
    cookie_hdr = {"Cookie": f"{BOARD_COOKIE_NAME}={redeem_resp.cookies[BOARD_COOKIE_NAME]}"}

    # AC-2: Even with zero in_review specs, in_review is ordered right after in_progress & before done
    empty_data = client.get("/api/spechatch/v1/projects/alpha/board/data", headers=cookie_hdr)
    assert empty_data.status_code == 200
    empty_statuses = empty_data.json()["statuses"]
    assert empty_statuses == ["draft", "clarified", "approved", "in_progress", "in_review", "done"]

    # AC-1: With specs across draft, in_progress, done, wont_fix, deferred, and in_review
    assert (
        client.post(
            "/api/spechatch/v1/projects/alpha/roadmap/bulk",
            json={
                "specs": [
                    {"spec_id": "000001", "kind": "spec", "title": "Done Spec", "status": "done"},
                    {
                        "spec_id": "000002",
                        "kind": "spec",
                        "title": "Wont Fix Spec",
                        "status": "wont_fix",
                    },
                    {
                        "spec_id": "000003",
                        "kind": "spec",
                        "title": "Deferred Spec",
                        "status": "deferred",
                    },
                    {
                        "spec_id": "000004",
                        "kind": "spec",
                        "title": "Review Spec",
                        "status": "in_review",
                    },
                    {
                        "spec_id": "000005",
                        "kind": "spec",
                        "title": "WIP Spec",
                        "status": "in_progress",
                    },
                ]
            },
            headers=admin_hdr,
        ).status_code
        == 200
    )

    populated = client.get("/api/spechatch/v1/projects/alpha/board/data", headers=cookie_hdr)
    assert populated.status_code == 200
    statuses = populated.json()["statuses"]
    assert statuses.index("in_review") == statuses.index("in_progress") + 1
    assert statuses.index("in_review") < statuses.index("done")
    assert statuses.index("done") < statuses.index("wont_fix")
    assert statuses.index("wont_fix") < statuses.index("deferred")

    # AC-3: Bundled board.js and board.css register in_review styling tokens
    js_resp = client.get("/ui/static/board.js", headers=cookie_hdr)
    css_resp = client.get("/ui/static/board.css", headers=cookie_hdr)
    assert (
        js_resp.status_code == 200
        and '"in_review"' in js_resp.text
        and "in_review:" in js_resp.text
    )
    assert (
        css_resp.status_code == 200
        and "--st-in_review" in css_resp.text
        and ".st-in_review" in css_resp.text
    )


def test_board_session_sliding_renewal_settings_and_absolute_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """000157 (AC-1, AC-2, AC-3): Configurable TTL, throttled sliding renewal, absolute cap & logout."""
    client, admin_key, _, _ = _setup_board_env(tmp_path, monkeypatch)
    admin_hdr = {"Authorization": f"Bearer {admin_key}"}

    # AC-1: Default TTL is 28800s (8h) when omitted
    sess_default = client.post(
        "/api/spechatch/v1/projects/alpha/board/session",
        json={},
        headers=admin_hdr,
    )
    assert sess_default.status_code == 200
    assert sess_default.json()["session_ttl_seconds"] == 28800

    # AC-1: Custom SPECHATCH_BOARD_SESSION_TTL_SECONDS overrides default
    monkeypatch.setenv("SPECHATCH_BOARD_SESSION_TTL_SECONDS", "3600")
    monkeypatch.setenv("SPECHATCH_BOARD_SESSION_SLIDING", "true")
    monkeypatch.setenv("SPECHATCH_BOARD_SESSION_MAX_LIFETIME_SECONDS", "5400")
    get_settings.cache_clear()

    sess_custom = client.post(
        "/api/spechatch/v1/projects/alpha/board/session",
        json={},
        headers=admin_hdr,
    )
    assert sess_custom.status_code == 200
    assert sess_custom.json()["session_ttl_seconds"] == 3600

    ticket = parse_qs(urlparse(sess_custom.json()["launch_url"]).query)["ticket"][0]
    redeem = client.get(
        f"/ui/projects/alpha/board/redeem?ticket={ticket}",
        follow_redirects=False,
    )
    assert redeem.status_code == 303
    cookie_val = redeem.cookies[BOARD_COOKIE_NAME]
    cookie_hdr = {"Cookie": f"{BOARD_COOKIE_NAME}={cookie_val}"}

    # AC-2: Remaining TTL >= 50% -> NO sliding write and NO Set-Cookie header
    res_fresh = client.get("/api/spechatch/v1/projects/alpha/board/data", headers=cookie_hdr)
    assert res_fresh.status_code == 200
    assert "set-cookie" not in res_fresh.headers

    # Backdate session_expires_at to 1000s remaining (< 50% of 3600s) -> triggers sliding renewal
    now = datetime.now(UTC)
    with Session(get_db_engine()) as db:
        row = db.exec(
            select(BoardSession).where(BoardSession.session_hash == hash_secret(cookie_val))
        ).first()
        assert row is not None
        row.session_expires_at = now + timedelta(seconds=1000)
        db.add(row)
        db.commit()

    res_slide = client.get("/api/spechatch/v1/projects/alpha/board/data", headers=cookie_hdr)
    assert res_slide.status_code == 200
    set_cookie = res_slide.headers.get("set-cookie", "")
    assert BOARD_COOKIE_NAME in set_cookie
    assert "httponly" in set_cookie.lower()
    assert "samesite=strict" in set_cookie.lower()

    # HF-0037 (AC-1, AC-2): Sliding renewal rotates to a fresh server-generated token
    rotated_cookie = res_slide.cookies.get(BOARD_COOKIE_NAME)
    assert rotated_cookie is not None
    assert rotated_cookie != cookie_val

    # Old cookie remains valid during the 60s concurrent grace window
    res_grace = client.get("/api/spechatch/v1/projects/alpha/board/data", headers=cookie_hdr)
    assert res_grace.status_code == 200

    # Switch to the rotated cookie for subsequent checks
    cookie_val = rotated_cookie
    cookie_hdr = {"Cookie": f"{BOARD_COOKIE_NAME}={cookie_val}"}

    with Session(get_db_engine()) as db:
        row_after = db.exec(
            select(BoardSession).where(BoardSession.session_hash == hash_secret(cookie_val))
        ).first()
        assert row_after is not None and row_after.session_expires_at is not None
        exp = row_after.session_expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)
        assert (exp - now).total_seconds() > 3000

    # AC-2: Sliding disabled -> no Set-Cookie even when < 50% remaining
    monkeypatch.setenv("SPECHATCH_BOARD_SESSION_SLIDING", "false")
    get_settings.cache_clear()
    with Session(get_db_engine()) as db:
        row = db.exec(
            select(BoardSession).where(BoardSession.session_hash == hash_secret(cookie_val))
        ).first()
        assert row is not None
        row.session_expires_at = datetime.now(UTC) + timedelta(seconds=500)
        db.add(row)
        db.commit()

    res_no_slide = client.get("/api/spechatch/v1/projects/alpha/board/data", headers=cookie_hdr)
    assert res_no_slide.status_code == 200
    assert "set-cookie" not in res_no_slide.headers

    # AC-3: Absolute max lifetime cap prevents extending past created_at + max_lifetime
    monkeypatch.setenv("SPECHATCH_BOARD_SESSION_SLIDING", "true")
    get_settings.cache_clear()
    with Session(get_db_engine()) as db:
        row = db.exec(
            select(BoardSession).where(BoardSession.session_hash == hash_secret(cookie_val))
        ).first()
        assert row is not None
        # Created 5000s ago with max_lifetime=5400s -> max_expires is only 400s from now
        created_past = datetime.now(UTC) - timedelta(seconds=5000)
        row.created_at = created_past
        row.session_expires_at = created_past + timedelta(seconds=5400)
        db.add(row)
        db.commit()

    res_capped = client.get("/ui/projects/alpha/board", headers=cookie_hdr)
    assert res_capped.status_code == 200
    assert "set-cookie" not in res_capped.headers

    # AC-3: Logout immediately revokes session -> 401 with no Set-Cookie
    logout = client.post(
        "/api/spechatch/v1/projects/alpha/board/logout",
        headers={**cookie_hdr, "X-SpecHatch-Board": "1"},
    )
    assert logout.status_code == 200
    res_revoked = client.get("/api/spechatch/v1/projects/alpha/board/data", headers=cookie_hdr)
    assert res_revoked.status_code == 401
    assert "set-cookie" not in res_revoked.headers

    client.__exit__(None, None, None)
    clear_engine_cache()
    get_settings.cache_clear()
