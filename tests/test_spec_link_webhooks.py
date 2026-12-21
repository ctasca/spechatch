"""Tests for spec.linked and spec.unlinked webhook notifications (E-0008 / Spec 000117)."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
from spechatch.settings import get_settings


class _FakeResp:
    status = 200

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def _setup_webhook_app(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TestClient, dict[str, str], list[dict[str, Any]]]:
    db_url = f"sqlite:///{(tmp_path / 'incubator.db').as_posix()}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    get_settings.cache_clear()
    clear_engine_cache()

    delivered: list[dict[str, Any]] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 5.0) -> _FakeResp:
        del timeout
        raw_body = req.data if isinstance(req.data, bytes) else b"{}"
        headers = {k.lower(): v for k, v in req.header_items()}
        delivered.append(
            {
                "url": req.full_url,
                "body": raw_body.decode("utf-8"),
                "parsed": json.loads(raw_body.decode("utf-8")),
                "signature": headers.get("x-spechatch-signature"),
                "event_header": headers.get("x-spechatch-event"),
            }
        )
        return _FakeResp()

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    app = create_app(run_startup=True)
    client = TestClient(app)
    client.__enter__()
    hdrs: dict[str, str] = {}
    assert (
        client.post(
            "/api/spechatch/v1/projects",
            json={"slug": "acme", "name": "Acme"},
            headers=hdrs,
        ).status_code
        == 201
    )
    return client, hdrs, delivered


def test_spec_linked_and_unlinked_filtering_hmac_and_all_4_formats(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, hdrs, delivered = _setup_webhook_app(tmp_path, monkeypatch)

    # Register 5 webhooks: json (spec.linked), slack (spec.unlinked), discord (*), teams (*), and regressed-only
    hooks = [
        ("https://hooks.example.com/json", "json", ["spec.linked"], "sec_json"),
        ("https://hooks.example.com/slack", "slack", ["spec.unlinked"], "sec_slack"),
        ("https://hooks.example.com/discord", "discord", ["*"], "sec_discord"),
        ("https://hooks.example.com/teams", "teams", ["*"], "sec_teams"),
        ("https://hooks.example.com/regressed", "json", ["spec.regressed"], "sec_reg"),
    ]
    hook_ids: dict[str, str] = {}
    for url, fmt, events, secret in hooks:
        resp = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={"url": url, "payload_format": fmt, "events": events, "secret": secret},
            headers=hdrs,
        )
        assert resp.status_code == 201
        hook_ids[fmt + ":" + ",".join(events)] = resp.json()["id"]

    # 1. POST link -> triggers json (spec.linked), discord (*), teams (*); skips slack & regressed
    post_resp = client.post(
        "/api/spechatch/v1/projects/acme/specs/000042/links",
        json={
            "provider": "jira",
            "kind": "issue",
            "ref": "PROJ-42",
            "url": "https://acme.atlassian.net/browse/PROJ-42",
            "title": "Add OAuth",
            "relation": "implements",
        },
        headers=hdrs,
    )
    assert post_resp.status_code == 200
    link_id = post_resp.json()["id"]

    urls_hit = {d["url"] for d in delivered}
    assert urls_hit == {
        "https://hooks.example.com/json",
        "https://hooks.example.com/discord",
        "https://hooks.example.com/teams",
    }

    json_delivery = next(d for d in delivered if d["url"] == "https://hooks.example.com/json")
    assert json_delivery["parsed"]["event"] == "spec.linked"
    assert json_delivery["parsed"]["spec_id"] == "000042"
    assert json_delivery["parsed"]["data"]["provider"] == "jira"
    assert json_delivery["parsed"]["data"]["ref"] == "PROJ-42"
    assert json_delivery["parsed"]["data"]["relation"] == "implements"
    assert json_delivery["signature"] and json_delivery["signature"].startswith("sha256=")

    discord_delivery = next(d for d in delivered if d["url"] == "https://hooks.example.com/discord")
    assert "PROJ-42" in discord_delivery["parsed"]["content"]
    assert "https://acme.atlassian.net/browse/PROJ-42" in discord_delivery["parsed"]["content"]

    teams_delivery = next(d for d in delivered if d["url"] == "https://hooks.example.com/teams")
    facts = teams_delivery["parsed"]["attachments"][0]["content"]["body"][1]["facts"]
    fact_map = {f["title"]: f["value"] for f in facts}
    assert fact_map["Provider"] == "jira"
    assert fact_map["Ref"] == "PROJ-42"
    assert fact_map["Relation"] == "implements"
    assert fact_map["URL"] == "https://acme.atlassian.net/browse/PROJ-42"

    # 2. Idempotent re-POST with identical fields emits ZERO duplicate deliveries
    count_before = len(delivered)
    re_resp = client.post(
        "/api/spechatch/v1/projects/acme/specs/000042/links",
        json={
            "provider": "jira",
            "kind": "issue",
            "ref": "PROJ-42",
            "url": "https://acme.atlassian.net/browse/PROJ-42",
            "title": "Add OAuth",
            "relation": "implements",
        },
        headers=hdrs,
    )
    assert re_resp.status_code == 200
    assert len(delivered) == count_before

    # 3. DELETE link -> triggers slack (spec.unlinked), discord (*), teams (*); skips json & regressed
    delivered.clear()
    del_resp = client.delete(
        f"/api/spechatch/v1/projects/acme/specs/000042/links/{link_id}",
        headers=hdrs,
    )
    assert del_resp.status_code == 200
    urls_del = {d["url"] for d in delivered}
    assert urls_del == {
        "https://hooks.example.com/slack",
        "https://hooks.example.com/discord",
        "https://hooks.example.com/teams",
    }
    slack_delivery = next(d for d in delivered if d["url"] == "https://hooks.example.com/slack")
    assert "spec.unlinked" in slack_delivery["parsed"]["text"]
    assert "PROJ-42" in slack_delivery["parsed"]["text"]

    # Delivery audit rows recorded
    slack_id = hook_ids["slack:spec.unlinked"]
    deliv_log = client.get(
        f"/api/spechatch/v1/projects/acme/webhooks/{slack_id}/deliveries",
        headers=hdrs,
    )
    assert deliv_log.status_code == 200
    assert len(deliv_log.json()) == 1
    assert deliv_log.json()[0]["event"] == "spec.unlinked"


def test_roadmap_bulk_reconcile_dispatches_spec_link_webhooks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, hdrs, delivered = _setup_webhook_app(tmp_path, monkeypatch)
    assert (
        client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.com/links",
                "payload_format": "json",
                "events": ["spec.linked", "spec.unlinked"],
            },
            headers=hdrs,
        ).status_code
        == 201
    )

    # First bulk sync adds link -> spec.linked
    r1 = client.post(
        "/api/spechatch/v1/projects/acme/roadmap/bulk",
        json={
            "specs": [
                {
                    "spec_id": "000001",
                    "kind": "spec",
                    "title": "OAuth",
                    "status": "in_progress",
                    "links": [
                        {
                            "provider": "github",
                            "kind": "issue",
                            "ref": "#10",
                            "url": "https://github.com/acme/app/issues/10",
                            "relation": "tracks",
                        }
                    ],
                }
            ]
        },
        headers=hdrs,
    )
    assert r1.status_code == 200
    assert [d["parsed"]["event"] for d in delivered] == ["spec.linked"]

    # Second bulk sync with identical link -> zero duplicate events
    delivered.clear()
    r2 = client.post(
        "/api/spechatch/v1/projects/acme/roadmap/bulk",
        json={
            "specs": [
                {
                    "spec_id": "000001",
                    "kind": "spec",
                    "title": "OAuth",
                    "status": "in_progress",
                    "links": [
                        {
                            "provider": "github",
                            "kind": "issue",
                            "ref": "#10",
                            "url": "https://github.com/acme/app/issues/10",
                            "relation": "tracks",
                        }
                    ],
                }
            ]
        },
        headers=hdrs,
    )
    assert r2.status_code == 200
    assert delivered == []

    # Third bulk sync removes link -> spec.unlinked
    r3 = client.post(
        "/api/spechatch/v1/projects/acme/roadmap/bulk",
        json={
            "specs": [
                {
                    "spec_id": "000001",
                    "kind": "spec",
                    "title": "OAuth",
                    "status": "in_progress",
                    "links": [],
                }
            ]
        },
        headers=hdrs,
    )
    assert r3.status_code == 200
    assert [d["parsed"]["event"] for d in delivered] == ["spec.unlinked"]
