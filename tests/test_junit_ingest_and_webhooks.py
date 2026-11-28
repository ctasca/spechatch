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
from spechatch.incubator.database import clear_engine_cache
from spechatch.incubator.events import get_event_bus
from spechatch.incubator.notifier import sign_webhook_payload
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


def test_junit_ci_regression_attribution_and_filtered_signed_webhooks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'ingest.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://incubator.test")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()

    delivered_webhooks: list[tuple[str, dict[str, str], bytes]] = []

    with TestClient(create_app(run_startup=True)) as client:
        # Bridge incubator calls to TestClient AND capture outbound webhook POSTs
        def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
            url = req.full_url
            headers = {k.lower(): v for k, v in req.header_items()}
            body = req.data if isinstance(req.data, bytes) else b""
            if url.startswith("http://incubator.test"):
                path = "/" + url.split("://", 1)[1].split("/", 1)[1]
                resp = client.request(
                    req.get_method(),
                    path,
                    headers=dict(req.header_items()),
                    content=body or None,
                )
                if resp.status_code >= 400:
                    raise urllib.error.HTTPError(
                        url,
                        resp.status_code,
                        resp.reason_phrase,
                        hdrs=None,
                        fp=io.BytesIO(resp.content),  # type: ignore[arg-type]
                    )
                return _FakeHTTPResponse(resp.content, status=resp.status_code)
            delivered_webhooks.append((url, headers, body))
            return _FakeHTTPResponse(b'{"ok":true}', status=200)

        monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "acme", "name": "Acme"},
            ).status_code
            == 201
        )

        # Register 2 webhooks: one for spec.regressed (with secret), one for spec.approved only
        wh_reg = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/regressions",
                "events": ["spec.regressed"],
                "secret": "whsec_super_secret",
            },
        )
        assert wh_reg.status_code == 201
        assert wh_reg.json()["has_secret"] is True
        assert "secret" not in wh_reg.json()

        wh_apr = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/approvals",
                "events": ["spec.approved"],
            },
        )
        assert wh_apr.status_code == 201

        listed = client.get("/api/spechatch/v1/projects/acme/webhooks").json()
        assert len(listed) == 2

        # Scaffold repo with 2 shipped specs linked to different test files
        repo = tmp_path / "acme"
        repo.mkdir()
        assert run_cli(["init", "--project", "acme"], cwd=repo) == 0
        assert run_cli(["new", "spec", "Auth"], cwd=repo) == 0
        assert run_cli(["new", "spec", "Billing"], cwd=repo) == 0
        (repo / "tests").mkdir()
        (repo / "tests" / "test_auth.py").write_text("def test_login(): pass\n", encoding="utf-8")
        (repo / "tests" / "test_billing.py").write_text(
            "def test_charge(): pass\n", encoding="utf-8"
        )

        (repo / "specs" / "000001-auth" / "specification.md").write_text(
            "---\nid: '000001'\nkind: spec\ntitle: Auth\nstatus: done\n"
            "tests:\n  required: true\n  pytest:\n    - tests/test_auth.py\n---\n# 000001 — Auth\n",
            encoding="utf-8",
        )
        (repo / "specs" / "000002-billing" / "specification.md").write_text(
            "---\nid: '000002'\nkind: spec\ntitle: Billing\nstatus: done\n"
            "tests:\n  required: true\n  pytest:\n    - tests/test_billing.py\n---\n# 000002 — Billing\n",
            encoding="utf-8",
        )
        assert run_cli(["bootstrap"], cwd=repo) == 0
        capsys.readouterr()

        # Write JUnit XML where Auth fails and Billing passes
        junit_xml = repo / "report.xml"
        junit_xml.write_text(
            '<?xml version="1.0" encoding="utf-8"?>'
            '<testsuite name="pytest" tests="2" failures="1" errors="0">'
            '<testcase classname="tests.test_auth" file="tests/test_auth.py" name="test_login">'
            '<failure message="AssertionError">login failed</failure>'
            "</testcase>"
            '<testcase classname="tests.test_billing" file="tests/test_billing.py" name="test_charge"/>'
            "</testsuite>",
            encoding="utf-8",
        )

        # Ingest with --remote -> exits 1 due to regression, updates incubator health + fires webhook
        rc = run_cli(
            [
                "test",
                "ingest",
                "--junit",
                "report.xml",
                "--commit",
                "abc1234",
                "--branch",
                "feature/auth-refactor",
                "--remote",
            ],
            cwd=repo,
        )
        assert rc == 1
        out = capsys.readouterr().out
        assert "[REGRESSED] 000001" in out
        assert "[HEALTHY] 000002" in out

        # Verify GET /context surfaces regressed_specs
        ctx = client.get("/api/spechatch/v1/projects/acme/context").json()
        assert [r["spec_id"] for r in ctx["regressed_specs"]] == ["000001"]
        assert ctx["regressed_specs"][0]["last_regression_commit"] == "abc1234"
        assert ctx["regressed_specs"][0]["last_regression_branch"] == "feature/auth-refactor"

        # Verify ONLY the spec.regressed webhook fired, with valid HMAC-SHA256 signature
        assert len(delivered_webhooks) == 1
        wh_url, wh_headers, wh_body = delivered_webhooks[0]
        assert wh_url == "https://hooks.example.test/regressions"
        assert wh_headers["x-spechatch-event"] == "spec.regressed"
        assert wh_headers["x-spechatch-signature"] == sign_webhook_payload(
            "whsec_super_secret", wh_body
        )
        ev_payload = json.loads(wh_body.decode("utf-8"))
        assert ev_payload["spec_id"] == "000001"
        assert ev_payload["data"]["commit_sha"] == "abc1234"

        # Delete webhook
        del_res = client.delete(f"/api/spechatch/v1/projects/acme/webhooks/{wh_reg.json()['id']}")
        assert del_res.status_code == 204
        assert len(client.get("/api/spechatch/v1/projects/acme/webhooks").json()) == 1

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()
