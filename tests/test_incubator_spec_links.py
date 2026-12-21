"""End-to-end tests for Incubator spec_links table, REST API, RBAC, reverse lookup & remote sync (Spec 000116)."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache, downgrade_migrations, run_migrations
from spechatch.settings import get_settings


class _FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def _bridge_urlopen(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
        del timeout
        url = req.full_url
        path = "/" + url.split("://", 1)[1].split("/", 1)[1]
        method = req.get_method()
        headers = dict(req.header_items())
        content = req.data if isinstance(req.data, bytes) else None
        resp = client.request(method, path, headers=headers, content=content)
        if resp.status_code >= 400:
            raise urllib.error.HTTPError(
                url,
                resp.status_code,
                resp.reason_phrase,
                hdrs=None,  # type: ignore[arg-type]
                fp=io.BytesIO(resp.content),
            )
        return _FakeHTTPResponse(resp.content, status=resp.status_code)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)


def _setup_auth_incubator(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TestClient, str, dict[str, str], dict[str, str]]:
    db_file = tmp_path / "incubator.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "true")
    monkeypatch.setenv("SPECHATCH_ADMIN_USERNAME", "root")
    monkeypatch.setenv("SPECHATCH_ADMIN_PASSWORD", "SuperSecret123!")
    monkeypatch.setenv("SPECHATCH_BOOTSTRAP_API_KEY", "shk_root_bootstrap_key_12345")
    get_settings.cache_clear()
    clear_engine_cache()

    app = create_app(run_startup=True)
    client = TestClient(app)
    client.__enter__()
    root_hdr = {"Authorization": "Bearer shk_root_bootstrap_key_12345"}

    # Create project, developer user, and viewer user
    assert (
        client.post(
            "/api/spechatch/v1/projects", json={"slug": "acme", "name": "Acme"}, headers=root_hdr
        ).status_code
        == 201
    )

    dev_user = client.post(
        "/api/spechatch/v1/users",
        json={
            "username": "dev1",
            "password": "DevPassword123!",
            "full_name": "Dev One",
            "role": "member",
        },
        headers=root_hdr,
    ).json()
    view_user = client.post(
        "/api/spechatch/v1/users",
        json={
            "username": "viewer1",
            "password": "ViewPassword123!",
            "full_name": "Viewer One",
            "role": "member",
        },
        headers=root_hdr,
    ).json()

    assert (
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            json={"user_id": dev_user["id"], "role": "developer"},
            headers=root_hdr,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/spechatch/v1/projects/acme/members",
            json={"user_id": view_user["id"], "role": "viewer"},
            headers=root_hdr,
        ).status_code
        == 201
    )

    dev_key = client.post(
        f"/api/spechatch/v1/users/{dev_user['id']}/api-keys",
        json={"name": "dev-key"},
        headers=root_hdr,
    ).json()["api_key"]
    view_key = client.post(
        f"/api/spechatch/v1/users/{view_user['id']}/api-keys",
        json={"name": "view-key"},
        headers=root_hdr,
    ).json()["api_key"]

    return (
        client,
        db_url,
        {"Authorization": f"Bearer {dev_key}"},
        {"Authorization": f"Bearer {view_key}"},
    )


def test_spec_links_crud_rbac_reverse_lookup_and_migration_downgrade(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, db_url, dev_hdr, view_hdr = _setup_auth_incubator(tmp_path, monkeypatch)

    # 1. Unsafe URL rejected with 422
    bad_resp = client.post(
        "/api/spechatch/v1/projects/acme/specs/000001/links",
        json={
            "provider": "custom",
            "kind": "custom",
            "ref": "bad",
            "url": "https://example.com/item?token=leaked_secret",
        },
        headers=dev_hdr,
    )
    assert bad_resp.status_code == 422

    # 2. Viewer forbidden (403) on write
    view_write = client.post(
        "/api/spechatch/v1/projects/acme/specs/000001/links",
        json={
            "provider": "jira",
            "kind": "issue",
            "ref": "PROJ-123",
            "url": "https://acme.atlassian.net/browse/PROJ-123",
            "relation": "implements",
        },
        headers=view_hdr,
    )
    assert view_write.status_code == 403

    # 3. Developer idempotent upsert on 000001 & 000002
    r1 = client.post(
        "/api/spechatch/v1/projects/acme/specs/000001/links",
        json={
            "provider": "jira",
            "kind": "issue",
            "ref": "PROJ-123",
            "url": "https://acme.atlassian.net/browse/PROJ-123",
            "relation": "implements",
        },
        headers=dev_hdr,
    )
    assert r1.status_code == 200
    link1 = r1.json()
    assert link1["id"].startswith("lnk_")

    # Idempotent re-upsert preserves ID and updates title
    r1_again = client.post(
        "/api/spechatch/v1/projects/acme/specs/000001/links",
        json={
            "provider": "jira",
            "kind": "issue",
            "ref": "PROJ-123",
            "url": "https://acme.atlassian.net/browse/PROJ-123/",
            "title": "OAuth Epic",
            "relation": "implements",
        },
        headers=dev_hdr,
    )
    assert r1_again.status_code == 200
    assert r1_again.json()["id"] == link1["id"]
    assert r1_again.json()["title"] == "OAuth Epic"

    r2 = client.post(
        "/api/spechatch/v1/projects/acme/specs/000002/links",
        json={
            "provider": "jira",
            "kind": "issue",
            "ref": "PROJ-123",
            "url": "https://acme.atlassian.net/browse/PROJ-123",
            "relation": "tracks",
        },
        headers=dev_hdr,
    )
    assert r2.status_code == 200

    # 4. Viewer succeeds on GET /links and JSON-body POST /links/query (zero query params)
    all_links = client.get("/api/spechatch/v1/projects/acme/links", headers=view_hdr)
    assert all_links.status_code == 200
    assert all_links.json()["total"] == 2

    q_resp = client.post(
        "/api/spechatch/v1/projects/acme/links/query",
        json={"ref": "PROJ-123", "provider": "jira"},
        headers=view_hdr,
    )
    assert q_resp.status_code == 200
    assert {item["spec_id"] for item in q_resp.json()["links"]} == {"000001", "000002"}

    # 5. Viewer gets 403 on DELETE; developer deletes cleanly
    assert (
        client.delete(
            f"/api/spechatch/v1/projects/acme/specs/000001/links/{link1['id']}",
            headers=view_hdr,
        ).status_code
        == 403
    )
    del_resp = client.delete(
        f"/api/spechatch/v1/projects/acme/specs/000001/links/{link1['id']}",
        headers=dev_hdr,
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    # 6. Migration 0012 downgrades cleanly to 0011 and re-upgrades to head
    downgrade_migrations("0011_spec_closed_reason", database_url=db_url)
    run_migrations("head", database_url=db_url)


def test_roadmap_bulk_reconcile_context_and_cli_remote_sync(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys,  # type: ignore[no-untyped-def]
) -> None:
    client, _, dev_hdr, _ = _setup_auth_incubator(tmp_path, monkeypatch)
    _bridge_urlopen(client, monkeypatch)

    repo = tmp_path / "repo"
    repo.mkdir()
    assert run_cli(["init", "--project", "acme"], cwd=repo) == 0
    assert run_cli(["new", "spec", "OAuth", "--local"], cwd=repo) == 0
    monkeypatch.setenv("SPECHATCH_URL", "http://testserver")
    monkeypatch.setenv("SPECHATCH_API_KEY", dev_hdr["Authorization"].split(" ", 1)[1])
    monkeypatch.setenv("SPECHATCH_INCUBATOR_AUTO_SYNC", "true")
    get_settings.cache_clear()

    # Auto-sync pushes link on `spechatch link add`
    capsys.readouterr()
    assert (
        run_cli(
            ["link", "add", "000001", "https://github.com/acme/app/issues/77", "--json"],
            cwd=repo,
        )
        == 0
    )
    add_out = json.loads(capsys.readouterr().out)
    assert add_out["remote_synced"] is True

    # Cross-branch reverse lookup via `spechatch link list --remote --ref #77`
    assert run_cli(["link", "list", "--remote", "--ref", "#77", "--json"], cwd=repo) == 0
    ls_out = json.loads(capsys.readouterr().out)
    assert ls_out["remote"] is True
    assert ls_out["count"] == 1
    assert ls_out["links"][0]["spec_id"] == "000001"

    # Roadmap bulk sync reconciles links + GET /context exposes focus_spec.links
    assert run_cli(["roadmap", "sync", "--remote"], cwd=repo) == 0
    ctx_resp = client.get("/api/spechatch/v1/projects/acme/context?spec_id=000001", headers=dev_hdr)
    assert ctx_resp.status_code == 200
    assert len(ctx_resp.json()["focus_spec"]["links"]) == 1
    assert ctx_resp.json()["focus_spec"]["links"][0]["ref"] == "#77"

    # Remove with --remote deletes on Incubator too
    capsys.readouterr()
    assert run_cli(["link", "remove", "000001", "#77", "--remote", "--json"], cwd=repo) == 0
    rm_out = json.loads(capsys.readouterr().out)
    assert rm_out["remote_synced"] is True
    assert client.get("/api/spechatch/v1/projects/acme/links", headers=dev_hdr).json()["total"] == 0
