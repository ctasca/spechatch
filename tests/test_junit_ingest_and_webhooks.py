from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import yaml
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


def test_cli_test_run_executes_configured_runner_and_syncs_health_remote(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'test_run.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://incubator.test")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()

    with TestClient(create_app(run_startup=True)) as client:

        def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
            url = req.full_url
            path = "/" + url.split("://", 1)[1].split("/", 1)[1]
            body = req.data if isinstance(req.data, bytes) else None
            resp = client.request(
                req.get_method(), path, headers=dict(req.header_items()), content=body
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

        monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
        assert (
            client.post(
                "/api/spechatch/v1/projects", json={"slug": "acme", "name": "Acme"}
            ).status_code
            == 201
        )

        repo = tmp_path / "acme"
        repo.mkdir()
        assert run_cli(["init", "--project", "acme"], cwd=repo) == 0
        assert run_cli(["new", "spec", "Checkout"], cwd=repo) == 0

        # No runners configured -> exits 1 cleanly
        assert run_cli(["test", "run"], cwd=repo) == 1
        assert "No test runners configured" in capsys.readouterr().err

        # Configure a language-agnostic runner script emitting JUnit XML
        runner_script = repo / "run_suite.py"
        runner_script.write_text(
            "import sys, pathlib\n"
            "out = pathlib.Path(sys.argv[1])\n"
            "out.write_text("
            '\'<testsuite tests="1" failures="0">'
            '<testcase classname="tests.test_checkout" file="tests/test_checkout.py" name="test_pay"/>'
            "</testsuite>', encoding='utf-8')\n",
            encoding="utf-8",
        )
        cfg_path = repo / "spechatch.project.yml"
        cfg_data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        cfg_data["tests"]["runners"] = {
            "custom": {"command": f'"{sys.executable}" "{runner_script}" {{report}}'}
        }
        cfg_path.write_text(yaml.safe_dump(cfg_data, sort_keys=False), encoding="utf-8")

        (repo / "tests").mkdir()
        (repo / "tests" / "test_checkout.py").write_text("def test_pay(): pass\n", encoding="utf-8")
        (repo / "specs" / "000001-checkout" / "specification.md").write_text(
            "---\nid: '000001'\nkind: spec\ntitle: Checkout\nstatus: done\n"
            "tests:\n  required: true\n  custom:\n    - tests/test_checkout.py\n---\n# 000001 — Checkout\n",
            encoding="utf-8",
        )
        assert run_cli(["bootstrap"], cwd=repo) == 0
        capsys.readouterr()

        # Unknown --runner exits 1 clearly
        assert run_cli(["test", "run", "--runner", "missing"], cwd=repo) == 1
        assert "Unknown test runner" in capsys.readouterr().err

        # `spechatch test run --runner custom --remote` runs suite & flips health -> healthy
        assert run_cli(["test", "run", "--runner", "custom", "--remote"], cwd=repo) == 0
        out = capsys.readouterr().out
        assert "[HEALTHY] 000001" in out
        assert "Ingested 1 spec(s) to incubator (0 regressed, 1 healthy)." in out

        rm = client.get("/api/spechatch/v1/projects/acme/roadmap").json()
        assert rm[0]["health"] == "healthy"

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()
