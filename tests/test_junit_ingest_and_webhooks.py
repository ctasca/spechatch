from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.parse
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
            parsed_url = urllib.parse.urlparse(url)
            if parsed_url.scheme == "http" and parsed_url.hostname == "incubator.test":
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


def test_webhooks_presets_lifecycle_retries_retention_ssrf_and_cli(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'webhooks_full.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://incubator.test")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()

    delivered: list[tuple[str, dict[str, str], bytes]] = []
    fail_once_state = {"remaining_500s": 0}

    with TestClient(create_app(run_startup=True)) as client:

        def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
            url = req.full_url
            headers = {k.lower(): v for k, v in req.header_items()}
            body = req.data if isinstance(req.data, bytes) else b""
            parsed_url = urllib.parse.urlparse(url)
            if parsed_url.scheme == "http" and parsed_url.hostname == "incubator.test":
                path = "/" + url.split("://", 1)[1].split("/", 1)[1]
                resp = client.request(
                    req.get_method(), path, headers=dict(req.header_items()), content=body or None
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

            if fail_once_state["remaining_500s"] > 0:
                fail_once_state["remaining_500s"] -= 1
                raise urllib.error.HTTPError(
                    url,
                    503,
                    "Service Unavailable",
                    hdrs=None,
                    fp=io.BytesIO(b"retry"),  # type: ignore[arg-type]
                )
            delivered.append((url, headers, body))
            return _FakeHTTPResponse(b'{"ok": true}', status=200)

        monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

        assert (
            client.post(
                "/api/spechatch/v1/projects", json={"slug": "acme", "name": "Acme"}
            ).status_code
            == 201
        )

        # 1. SSRF / invalid scheme rejected
        bad_scheme = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={"url": "file:///etc/passwd", "events": ["*"]},
        )
        assert bad_scheme.status_code == 400
        bad_meta = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={"url": "http://169.254.169.254/latest/meta-data/", "events": ["*"]},
        )
        assert bad_meta.status_code == 400

        # 2. Register Slack + Discord + Teams + JSON webhooks via CLI & API
        repo = tmp_path / "acme_repo"
        repo.mkdir()
        assert run_cli(["init", "--project", "acme"], cwd=repo) == 0
        capsys.readouterr()

        assert (
            run_cli(
                [
                    "webhook",
                    "add",
                    "https://hooks.example.test/slack",
                    "--events",
                    "roadmap.upserted,spec.claimed,spec.released,spec.approved,spec.revised,spec.abandoned,spec.recovered",
                    "--format",
                    "slack",
                    "--secret",
                    "s3cr3t",
                ],
                cwd=repo,
            )
            == 0
        )
        add_out = capsys.readouterr().out
        assert "Registered webhook whk_" in add_out
        wh_id = add_out.split()[2]

        wh_discord = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/discord",
                "events": ["spec.claimed"],
                "payload_format": "discord",
            },
        ).json()
        wh_teams = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/teams",
                "events": ["spec.claimed"],
                "payload_format": "teams",
            },
        ).json()

        # 3. CLI list & test ping
        assert run_cli(["webhook", "list"], cwd=repo) == 0
        list_out = capsys.readouterr().out
        assert wh_id in list_out and "slack" in list_out

        assert run_cli(["webhook", "test", wh_id], cwd=repo) == 0
        test_out = capsys.readouterr().out
        assert "ping OK" in test_out
        assert delivered[-1][1]["x-spechatch-event"] == "webhook.ping"
        assert "text" in json.loads(delivered[-1][2].decode("utf-8"))

        # 4. Conditional roadmap.upserted: fires on create, NOT on unchanged re-upsert, fires on status change
        delivered.clear()
        r_up1 = client.post(
            "/api/spechatch/v1/projects/acme/roadmap",
            json={
                "spec_id": "000001",
                "kind": "spec",
                "title": "Auth",
                "status": "draft",
                "version": "0.1.0",
            },
        )
        assert r_up1.status_code == 200
        assert len(delivered) == 1
        assert delivered[-1][1]["x-spechatch-event"] == "roadmap.upserted"

        delivered.clear()
        r_up2 = client.post(
            "/api/spechatch/v1/projects/acme/roadmap",
            json={
                "spec_id": "000001",
                "kind": "spec",
                "title": "Auth Updated Title",
                "status": "draft",
                "version": "0.1.0",
            },
        )
        assert r_up2.status_code == 200
        assert len(delivered) == 0  # status and version unchanged -> no noisy webhook!

        r_up3 = client.post(
            "/api/spechatch/v1/projects/acme/roadmap",
            json={
                "spec_id": "000001",
                "kind": "spec",
                "title": "Auth",
                "status": "in_progress",
                "version": "0.1.0",
            },
        )
        assert r_up3.status_code == 200
        assert len(delivered) == 1

        # 5. Lifecycle events + Slack/Discord/Teams presets + transient 503 retry
        delivered.clear()
        fail_once_state["remaining_500s"] = 1
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/specs/000001/claim", json={"ttl_seconds": 600}
            ).status_code
            == 200
        )
        events_by_url = {u: json.loads(b.decode("utf-8")) for u, _, b in delivered}
        assert "text" in events_by_url["https://hooks.example.test/slack"]
        assert "content" in events_by_url["https://hooks.example.test/discord"]
        teams_payload = events_by_url["https://hooks.example.test/teams"]
        assert "text" in teams_payload
        assert teams_payload["type"] == "message"
        assert (
            teams_payload["attachments"][0]["contentType"]
            == "application/vnd.microsoft.card.adaptive"
        )

        assert (
            client.delete("/api/spechatch/v1/projects/acme/specs/000001/claim").status_code == 200
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/specs/000001/approvals", json={"phase": "plan"}
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/specs/000001/revise", json={"summary": "v2"}
            ).status_code
            == 201
        )
        assert (
            client.post("/api/spechatch/v1/projects/acme/specs/000001/abandon").status_code == 200
        )

        seen_events = {h["x-spechatch-event"] for _, h, _ in delivered}
        assert {
            "spec.claimed",
            "spec.released",
            "spec.approved",
            "spec.revised",
            "spec.abandoned",
        }.issubset(seen_events)

        # 6. CLI toggle disable -> no deliveries, then re-enable + deliveries log + delete
        assert run_cli(["webhook", "toggle", wh_id, "--disable"], cwd=repo) == 0
        assert "disabled" in capsys.readouterr().out
        assert run_cli(["webhook", "deliveries", wh_id], cwd=repo) == 0
        dlv_out = capsys.readouterr().out
        assert "[OK  ]" in dlv_out

        # 7. Rolling 50-row retention cap check via 55 test pings on wh_discord
        for _ in range(55):
            assert (
                client.post(
                    f"/api/spechatch/v1/projects/acme/webhooks/{wh_discord['id']}/test"
                ).status_code
                == 200
            )
        dlvs = client.get(
            f"/api/spechatch/v1/projects/acme/webhooks/{wh_discord['id']}/deliveries?limit=50"
        ).json()
        assert len(dlvs) == 50

        assert run_cli(["webhook", "delete", wh_teams["id"]], cwd=repo) == 0
        assert "Deleted webhook" in capsys.readouterr().out

        # 8. Rich Teams FactSet card + custom JSON/text templates + validation (000038)
        # Malformed JSON template rejected with 400
        bad_tpl = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/bad",
                "events": ["*"],
                "payload_format": "teams",
                "payload_template": '{"broken": ',
            },
        )
        assert bad_tpl.status_code == 400

        # Custom JSON Adaptive Card template via CLI --template
        card_tpl = repo / "webhook-teams.json"
        card_tpl.write_text(
            json.dumps(
                {
                    "type": "message",
                    "text": "{{spec_id}}: {{title}} ({{status_transition}})",
                    "attachments": [
                        {
                            "contentType": "application/vnd.microsoft.card.adaptive",
                            "contentUrl": None,
                            "content": {
                                "type": "AdaptiveCard",
                                "version": "1.4",
                                "body": [
                                    {
                                        "type": "TextBlock",
                                        "text": "Custom {{spec_id}} — {{title}} [{{status_transition}}] by {{actor}}",
                                    }
                                ],
                            },
                        }
                    ],
                }
            ),
            encoding="utf-8",
            newline="\n",
        )
        assert (
            run_cli(
                [
                    "webhook",
                    "add",
                    "https://hooks.example.test/custom-json",
                    "--events",
                    "roadmap.upserted",
                    "--format",
                    "teams",
                    "--template",
                    str(card_tpl),
                ],
                cwd=repo,
            )
            == 0
        )
        add_custom_out = capsys.readouterr().out
        assert "custom-template" in add_custom_out
        wh_custom_id = add_custom_out.split()[2]

        # Built-in rich Teams FactSet card webhook
        wh_rich_teams = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/rich-teams",
                "events": ["roadmap.upserted"],
                "payload_format": "teams",
            },
        ).json()

        delivered.clear()
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/roadmap",
                json={
                    "spec_id": "000010",
                    "kind": "spec",
                    "title": 'Fix "quoted" bug',
                    "status": "draft",
                    "version": "0.5.0",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/roadmap",
                json={
                    "spec_id": "000010",
                    "kind": "spec",
                    "title": 'Fix "quoted" bug',
                    "status": "done",
                    "version": "0.5.0",
                },
            ).status_code
            == 200
        )

        # Verify custom JSON template escaped quotes cleanly and rendered transition
        custom_payloads = [
            json.loads(b.decode("utf-8"))
            for u, _, b in delivered
            if u == "https://hooks.example.test/custom-json"
        ]
        assert len(custom_payloads) == 2
        assert custom_payloads[-1]["text"] == '000010: Fix "quoted" bug (draft -> done)'

        # Verify built-in Teams Adaptive Card FactSet includes title, status transition, and version
        rich_payloads = [
            json.loads(b.decode("utf-8"))
            for u, _, b in delivered
            if u == "https://hooks.example.test/rich-teams"
        ]
        assert len(rich_payloads) == 2
        card_body = rich_payloads[-1]["attachments"][0]["content"]["body"]
        assert '000010 — Fix "quoted" bug' in card_body[0]["text"]
        facts = {f["title"]: f["value"] for f in card_body[1]["facts"]}
        assert facts["Status"] == "draft → done"
        assert facts["Version"] == "v0.5.0"

        # CLI update with plain-text template, then --clear-template
        txt_tpl = repo / "msg.md"
        txt_tpl.write_text(
            "Spec {{spec_id}} ({{status}}): {{title}}", encoding="utf-8", newline="\n"
        )
        assert (
            run_cli(["webhook", "update", wh_custom_id, "--template", str(txt_tpl)], cwd=repo) == 0
        )
        assert "custom-template" in capsys.readouterr().out

        delivered.clear()
        assert run_cli(["webhook", "test", wh_custom_id], cwd=repo) == 0
        capsys.readouterr()
        assert delivered[-1][0] == "https://hooks.example.test/custom-json"
        assert "attachments" in json.loads(delivered[-1][2].decode("utf-8"))

        assert run_cli(["webhook", "update", wh_custom_id, "--clear-template"], cwd=repo) == 0
        upd_out = capsys.readouterr().out
        assert "custom-template" not in upd_out
        assert wh_rich_teams["id"]

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()


def test_batched_webhook_digest_unit_and_formats() -> None:
    from datetime import UTC, datetime

    from spechatch.incubator.models import IncubatorEvent
    from spechatch.incubator.notifier import batch_webhook_events, format_webhook_payload

    now = datetime.now(UTC)
    # Build 17 regressed events + 2 recovered events to verify independent batching and >15 truncation
    reg_events = [
        IncubatorEvent(
            event="spec.regressed",
            project_slug="acme",
            spec_id=f"{i:06d}",
            actor="ci-bot",
            next_action="Investigate failing test",
            data={"commit_sha": "abcdef1234567890", "branch": "develop", "failed_count": 2},
            timestamp=now,
        )
        for i in range(1, 18)
    ]
    rec_events = [
        IncubatorEvent(
            event="spec.recovered",
            project_slug="acme",
            spec_id=f"{i:06d}",
            actor="ci-bot",
            next_action="Spec tests are green again",
            data={"commit_sha": "abcdef1234567890", "branch": "develop", "executed_count": 3},
            timestamp=now,
        )
        for i in range(20, 22)
    ]

    # threshold=3: 17 regressions -> 1 digest; 2 recoveries -> 2 individual events
    batched = batch_webhook_events(reg_events + rec_events, threshold=3)
    assert len(batched) == 3
    digest = batched[0]
    assert digest.event == "spec.regressed"
    assert digest.spec_id is None
    assert digest.data["batched"] is True
    assert digest.data["count"] == 17
    assert len(digest.data["spec_ids"]) == 17
    assert digest.data["total_failed_count"] == 34
    assert [e.event for e in batched[1:]] == ["spec.recovered", "spec.recovered"]
    assert [e.spec_id for e in batched[1:]] == ["000020", "000021"]

    # threshold=0 disables batching
    unbatched = batch_webhook_events(reg_events, threshold=0)
    assert len(unbatched) == 17

    # Format across json, slack, discord, teams
    json_body = json.loads(format_webhook_payload(digest, "json").decode("utf-8"))
    assert json_body["data"]["batched"] is True
    assert len(json_body["data"]["spec_ids"]) == 17

    slack_body = json.loads(format_webhook_payload(digest, "slack").decode("utf-8"))
    assert "17 specs" in slack_body["text"]
    assert "branch: develop" in slack_body["text"]
    assert "commit: abcdef1" in slack_body["text"]
    assert "(+2 more)" in slack_body["text"]

    discord_body = json.loads(format_webhook_payload(digest, "discord").decode("utf-8"))
    assert "17 specs" in discord_body["content"]
    assert "(+2 more)" in discord_body["content"]

    teams_body = json.loads(format_webhook_payload(digest, "teams").decode("utf-8"))
    card_body = teams_body["attachments"][0]["content"]["body"]
    assert "spec.regressed — 17 specs" in card_body[0]["text"]
    facts = {f["title"]: f["value"] for f in card_body[1]["facts"]}
    assert facts["Count"] == "17"
    assert facts["Branch"] == "develop"
    assert facts["Commit"] == "abcdef1"
    assert "(+2 more)" in facts["Specs"]


def test_junit_ingest_batched_webhook_digest_threshold_end_to_end(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_url = f"sqlite:///{tmp_path / 'batch_ingest.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_WEBHOOK_BATCH_THRESHOLD", "3")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()

    delivered: list[tuple[str, dict[str, str], bytes]] = []

    with TestClient(create_app(run_startup=True)) as client:

        def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
            headers = {k.lower(): v for k, v in req.header_items()}
            body = req.data if isinstance(req.data, bytes) else b""
            delivered.append((req.full_url, headers, body))
            return _FakeHTTPResponse(b'{"ok":true}', status=200)

        monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

        assert (
            client.post(
                "/api/spechatch/v1/projects", json={"slug": "acme", "name": "Acme"}
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/webhooks",
                json={
                    "url": "https://hooks.example.test/digest",
                    "events": ["spec.regressed", "spec.recovered"],
                    "payload_format": "json",
                },
            ).status_code
            == 201
        )

        # Register 5 specs in the ledger
        for i in range(1, 6):
            assert (
                client.post(
                    "/api/spechatch/v1/projects/acme/roadmap",
                    json={
                        "spec_id": f"{i:06d}",
                        "kind": "spec",
                        "title": f"Spec {i}",
                        "status": "done",
                        "version": "0.1.0",
                    },
                ).status_code
                == 200
            )
        delivered.clear()

        # 1. AC-2: <= threshold (3 specs regress) -> 3 individual webhooks
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/tests/ingest",
                json={
                    "commit_sha": "1111111abcdef",
                    "branch": "develop",
                    "results": [
                        {
                            "spec_id": f"{i:06d}",
                            "executed_count": 2,
                            "failed_count": 1,
                            "failed_tests": ["t1"],
                        }
                        for i in range(1, 4)
                    ],
                },
            ).status_code
            == 200
        )
        assert len(delivered) == 3
        assert all(json.loads(b.decode("utf-8"))["spec_id"] is not None for _, _, b in delivered)
        delivered.clear()

        # 2. AC-1: > threshold (4 specs regress) -> 1 batched digest webhook
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/tests/ingest",
                json={
                    "commit_sha": "2222222abcdef",
                    "branch": "develop",
                    "results": [
                        {
                            "spec_id": f"{i:06d}",
                            "executed_count": 2,
                            "failed_count": 1,
                            "failed_tests": ["t1"],
                        }
                        for i in range(1, 5)
                    ],
                },
            ).status_code
            == 200
        )
        assert len(delivered) == 1
        batch_payload = json.loads(delivered[0][2].decode("utf-8"))
        assert batch_payload["event"] == "spec.regressed"
        assert batch_payload["spec_id"] is None
        assert batch_payload["data"]["batched"] is True
        assert batch_payload["data"]["count"] == 4
        assert batch_payload["data"]["spec_ids"] == ["000001", "000002", "000003", "000004"]
        delivered.clear()

        # 3. AC-1 (recovery): all 4 recover -> 1 batched spec.recovered digest webhook
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/tests/ingest",
                json={
                    "commit_sha": "3333333abcdef",
                    "branch": "develop",
                    "results": [
                        {
                            "spec_id": f"{i:06d}",
                            "executed_count": 2,
                            "failed_count": 0,
                            "failed_tests": [],
                        }
                        for i in range(1, 5)
                    ],
                },
            ).status_code
            == 200
        )
        assert len(delivered) == 1
        rec_payload = json.loads(delivered[0][2].decode("utf-8"))
        assert rec_payload["event"] == "spec.recovered"
        assert rec_payload["data"]["batched"] is True
        assert rec_payload["data"]["count"] == 4
        delivered.clear()

        # 4. AC-3: threshold=0 disables batching -> 5 individual webhooks
        monkeypatch.setenv("SPECHATCH_WEBHOOK_BATCH_THRESHOLD", "0")
        get_settings.cache_clear()
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/tests/ingest",
                json={
                    "commit_sha": "4444444abcdef",
                    "branch": "develop",
                    "results": [
                        {
                            "spec_id": f"{i:06d}",
                            "executed_count": 2,
                            "failed_count": 1,
                            "failed_tests": ["t1"],
                        }
                        for i in range(1, 6)
                    ],
                },
            ).status_code
            == 200
        )
        assert len(delivered) == 5

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()


def test_roadmap_summary_notify_fanout_and_targeted_webhook(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """000104 (AC-3, AC-4): Incubator roadmap.summarized fan-out and single-webhook targeting."""
    import urllib.request

    db_file = tmp_path / "summary_wh.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_REQUIRED", "false")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()

    delivered: list[tuple[str, dict[str, str], bytes]] = []

    class _FakeResp:
        status = 200

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 3.0) -> _FakeResp:
        hdrs = {k.lower(): v for k, v in req.header_items()}
        delivered.append((req.full_url, hdrs, req.data or b""))
        return _FakeResp()

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    app = create_app()
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/spechatch/v1/projects", json={"slug": "acme", "name": "Acme"}
            ).status_code
            == 201
        )

        # Register 3 webhooks: wildcard (*), summary-only (roadmap.summarized), and spec-only (spec.*)
        r_star = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/all",
                "events": ["*"],
                "payload_format": "teams",
            },
        )
        r_sum = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/stakeholders",
                "events": ["roadmap.summarized"],
                "payload_format": "slack",
            },
        )
        r_spec = client.post(
            "/api/spechatch/v1/projects/acme/webhooks",
            json={
                "url": "https://hooks.example.test/dev-only",
                "events": ["spec.*"],
                "payload_format": "json",
            },
        )
        assert r_star.status_code == 201
        assert r_sum.status_code == 201
        assert r_spec.status_code == 201
        wh_sum_id = r_sum.json()["id"]

        summary_payload = {
            "audience": "stakeholders",
            "date_from": "2026-12-12",
            "date_to": "2026-12-18",
            "metrics": {
                "total": 4,
                "shipped": 3,
                "epics_shipped": 1,
                "features_shipped": 2,
                "fixes_shipped": 0,
                "tasks_done": 10,
                "tasks_total": 10,
                "open": 1,
                "in_progress": 0,
                "versions": ["0.95.0"],
            },
            "highlights": [
                {"id": "E-0007", "kind": "epic", "title": "Sandbox Compiler", "version": "0.91.0"}
            ],
            "overflow_count": 0,
            "versions": ["0.95.0"],
        }

        # 1. AC-3: Fan-out delivers to '*' and 'roadmap.summarized', NOT 'spec.*'
        r_fan = client.post(
            "/api/spechatch/v1/projects/acme/roadmap/summarize/notify",
            json=summary_payload,
        )
        assert r_fan.status_code == 200
        assert r_fan.json()["event"] == "roadmap.summarized"
        assert r_fan.json()["delivered"] == 2
        assert r_fan.json()["targeted_webhook_id"] is None
        urls_received = {u for u, _, _ in delivered}
        assert urls_received == {
            "https://hooks.example.test/all",
            "https://hooks.example.test/stakeholders",
        }
        assert all(h["x-spechatch-event"] == "roadmap.summarized" for _, h, _ in delivered)

        # Verify Teams Adaptive Card formatting on the wildcard hook
        teams_body = next(
            json.loads(b.decode("utf-8"))
            for u, _, b in delivered
            if u == "https://hooks.example.test/all"
        )
        assert teams_body["attachments"][0]["content"]["type"] == "AdaptiveCard"
        assert "Sandbox Compiler" in json.dumps(teams_body)

        # 2. AC-4: Targeted webhook_id delivers ONLY to wh_sum_id (bypasses '*')
        delivered.clear()
        r_tgt = client.post(
            "/api/spechatch/v1/projects/acme/roadmap/summarize/notify",
            json={**summary_payload, "webhook_id": wh_sum_id},
        )
        assert r_tgt.status_code == 200
        assert r_tgt.json()["delivered"] == 1
        assert r_tgt.json()["targeted_webhook_id"] == wh_sum_id
        assert [u for u, _, _ in delivered] == ["https://hooks.example.test/stakeholders"]

        # 3. Unknown webhook_id returns 404; inactive webhook_id returns 400
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/roadmap/summarize/notify",
                json={**summary_payload, "webhook_id": "nonexistent"},
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"/api/spechatch/v1/projects/acme/webhooks/{wh_sum_id}",
                json={"is_active": False},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/acme/roadmap/summarize/notify",
                json={**summary_payload, "webhook_id": wh_sum_id},
            ).status_code
            == 400
        )

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()


def test_ingest_tests_publishes_sse_strictly_after_db_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF-0027 (AC-1, AC-2): At publish time for spec.regressed/spec.recovered, DB commit is already visible."""
    from sqlmodel import Session, select

    from spechatch.incubator.database import get_db_engine
    from spechatch.incubator.models import SpecLedgerRow

    db_file = tmp_path / "hf0027_sse_after_commit.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()

    observed_at_publish: list[tuple[str, str, str]] = []
    bus = get_event_bus()
    real_publish = bus.publish

    def _spy_publish(*args: object, **kwargs: object) -> object:
        ev_name = str(kwargs.get("event", ""))
        sid = kwargs.get("spec_id")
        if ev_name in ("spec.regressed", "spec.recovered") and sid:
            with Session(get_db_engine()) as reader:
                row = reader.exec(select(SpecLedgerRow).where(SpecLedgerRow.spec_id == sid)).first()
                assert row is not None
                observed_at_publish.append((ev_name, row.health, row.test_status))
        return real_publish(*args, **kwargs)

    monkeypatch.setattr(bus, "publish", _spy_publish)

    app = create_app()
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "sseorder", "name": "SSE Order"},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/sseorder/roadmap",
                json={
                    "spec_id": "000001",
                    "kind": "spec",
                    "title": "Ordered Recovery",
                    "status": "in_progress",
                },
            ).status_code
            == 200
        )

        # AC-1: Failing ingest publishes spec.regressed AFTER commit
        r_fail = client.post(
            "/api/spechatch/v1/projects/sseorder/tests/ingest",
            json={
                "commit_sha": "aaa1111",
                "branch": "feature/test",
                "results": [
                    {
                        "spec_id": "000001",
                        "executed_count": 1,
                        "failed_count": 1,
                        "failed_tests": ["tests/test_a.py::test_fail"],
                    }
                ],
            },
        )
        assert r_fail.status_code == 200

        # AC-2: Passing ingest publishes spec.recovered AFTER commit
        r_pass = client.post(
            "/api/spechatch/v1/projects/sseorder/tests/ingest",
            json={
                "commit_sha": "bbb2222",
                "branch": "feature/test",
                "results": [
                    {
                        "spec_id": "000001",
                        "executed_count": 1,
                        "failed_count": 0,
                        "failed_tests": [],
                    }
                ],
            },
        )
        assert r_pass.status_code == 200

    assert observed_at_publish == [
        ("spec.regressed", "regressed", "fail"),
        ("spec.recovered", "healthy", "pass"),
    ]

    clear_engine_cache()
    get_settings.cache_clear()


def test_ingest_batches_sse_events_and_preserves_replay_buffer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """000139 (AC-1, AC-2): Bulk tests/ingest batches SSE events, preserves replay buffer, and honors threshold=0."""
    db_file = tmp_path / "sse_batch_ingest.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_WEBHOOK_BATCH_THRESHOLD", "3")
    clear_engine_cache()
    get_settings.cache_clear()
    bus = get_event_bus()
    bus.clear()

    app = create_app()
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "ssebatch", "name": "SSE Batch"},
            ).status_code
            == 201
        )
        # Create 60 specs (exceeds ProjectEventBus history_limit=50)
        for i in range(1, 61):
            assert (
                client.post(
                    "/api/spechatch/v1/projects/ssebatch/roadmap",
                    json={
                        "spec_id": f"{i:06d}",
                        "kind": "spec",
                        "title": f"Spec {i}",
                        "status": "in_progress",
                    },
                ).status_code
                == 200
            )
        # Publish a sentinel event that must survive a 60-spec regression burst
        bus.publish(
            event="version.bumped",
            project_slug="ssebatch",
            actor="tester",
            data={"version": "0.127.0"},
        )

        # AC-1: 60 specs regress -> 1 batched spec.regressed SSE event (replay buffer preserved!)
        assert (
            client.post(
                "/api/spechatch/v1/projects/ssebatch/tests/ingest",
                json={
                    "commit_sha": "deadbeef111",
                    "branch": "develop",
                    "results": [
                        {
                            "spec_id": f"{i:06d}",
                            "executed_count": 1,
                            "failed_count": 1,
                            "failed_tests": ["tests/test_shared.py::test_boom"],
                        }
                        for i in range(1, 61)
                    ],
                },
            ).status_code
            == 200
        )
        recent = bus.recent("ssebatch", limit=50)
        reg_events = [ev for ev in recent if ev.event == "spec.regressed"]
        assert len(reg_events) == 1
        assert reg_events[0].spec_id is None
        assert reg_events[0].data.get("batched") is True
        assert reg_events[0].data.get("count") == 60
        assert len(reg_events[0].data.get("spec_ids", [])) == 60
        assert any(ev.event == "version.bumped" for ev in recent), (
            "Sentinel event was evicted from 50-event replay buffer"
        )

        # Mixed: 50 recover (> threshold -> 1 batched) + 2 stay regressed (<= threshold -> 2 individual)
        bus.clear()
        assert (
            client.post(
                "/api/spechatch/v1/projects/ssebatch/tests/ingest",
                json={
                    "commit_sha": "deadbeef222",
                    "branch": "develop",
                    "results": [
                        {
                            "spec_id": f"{i:06d}",
                            "executed_count": 1,
                            "failed_count": 0,
                            "failed_tests": [],
                        }
                        for i in range(1, 51)
                    ]
                    + [
                        {
                            "spec_id": f"{i:06d}",
                            "executed_count": 1,
                            "failed_count": 1,
                            "failed_tests": ["tests/test_shared.py::test_still_bad"],
                        }
                        for i in range(51, 53)
                    ],
                },
            ).status_code
            == 200
        )
        mixed_recent = bus.recent("ssebatch", limit=50)
        rec_events = [ev for ev in mixed_recent if ev.event == "spec.recovered"]
        ind_reg_events = [ev for ev in mixed_recent if ev.event == "spec.regressed"]
        assert len(rec_events) == 1
        assert rec_events[0].data.get("batched") is True
        assert rec_events[0].data.get("count") == 50
        assert len(ind_reg_events) == 2
        assert {ev.spec_id for ev in ind_reg_events} == {"000051", "000052"}

        # AC-2: threshold=0 disables SSE batching
        monkeypatch.setenv("SPECHATCH_WEBHOOK_BATCH_THRESHOLD", "0")
        get_settings.cache_clear()
        bus.clear()
        assert (
            client.post(
                "/api/spechatch/v1/projects/ssebatch/tests/ingest",
                json={
                    "commit_sha": "deadbeef333",
                    "branch": "develop",
                    "results": [
                        {
                            "spec_id": f"{i:06d}",
                            "executed_count": 1,
                            "failed_count": 1,
                            "failed_tests": ["tests/test_a.py::test_x"],
                        }
                        for i in range(1, 6)
                    ],
                },
            ).status_code
            == 200
        )
        unbatched = [ev for ev in bus.recent("ssebatch", limit=50) if ev.event == "spec.regressed"]
        assert len(unbatched) == 5
        assert all(ev.spec_id is not None for ev in unbatched)

    clear_engine_cache()
    get_settings.cache_clear()
    bus.clear()


def test_active_test_run_lifecycle_multi_user_regression_and_ttl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """000142 (AC-1, AC-2): Active test run start/finish, auto-regression detection, multi-user isolation, and TTL expiry."""
    from datetime import UTC, datetime, timedelta

    from spechatch.incubator.active_runs import get_active_test_run_registry

    db_file = tmp_path / "active_runs.db"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    clear_engine_cache()
    get_settings.cache_clear()
    bus = get_event_bus()
    bus.clear()
    reg = get_active_test_run_registry()
    reg.clear()

    app = create_app()
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "actrun", "name": "Active Runs"},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/spechatch/v1/projects/actrun/roadmap",
                json={
                    "spec_id": "000001",
                    "kind": "spec",
                    "title": "Auth Core",
                    "status": "in_progress",
                },
            ).status_code
            == 200
        )

        # 1. Start standard run (no regressed specs yet) -> mode == "standard"
        r1 = client.post(
            "/api/spechatch/v1/projects/actrun/tests/start",
            json={"run_id": "run_std_1", "runner": "pytest", "branch": "feat/a", "mode": "auto"},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["run_id"] == "run_std_1"
        assert d1["mode"] == "standard"
        assert d1["target_spec_ids"] == []

        # Board data reflects active_test_runs
        bd = client.get("/api/spechatch/v1/projects/actrun/board/data")
        assert bd.status_code == 200
        assert [r["run_id"] for r in bd.json()["active_test_runs"]] == ["run_std_1"]
        assert any(ev.event == "tests.started" for ev in bus.recent("actrun", limit=20))

        # 2. Ingest a failing test for 000001 with run_id -> auto-clears run_std_1 & marks 000001 regressed
        ing = client.post(
            "/api/spechatch/v1/projects/actrun/tests/ingest",
            json={
                "commit_sha": "abc1234",
                "branch": "feat/a",
                "run_id": "run_std_1",
                "results": [
                    {
                        "spec_id": "000001",
                        "executed_count": 1,
                        "failed_count": 1,
                        "failed_tests": ["tests/test_a.py::test_fail"],
                    }
                ],
            },
        )
        assert ing.status_code == 200
        bd2 = client.get("/api/spechatch/v1/projects/actrun/board/data")
        assert bd2.json()["active_test_runs"] == []
        assert any(ev.event == "tests.finished" for ev in bus.recent("actrun", limit=20))

        # 3. Start next run with mode="auto" while 000001 is regressed -> auto-classified as "regression"
        r2 = client.post(
            "/api/spechatch/v1/projects/actrun/tests/start",
            json={"run_id": "run_reg_1", "runner": "pytest", "branch": "fix/auth", "mode": "auto"},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["mode"] == "regression"
        assert d2["target_spec_ids"] == ["000001"]

        # 4. Concurrent second run stays isolated when run_reg_1 finishes explicitly
        r3 = client.post(
            "/api/spechatch/v1/projects/actrun/tests/start",
            json={
                "run_id": "run_other_2",
                "runner": "vitest",
                "branch": "feat/ui",
                "mode": "standard",
            },
        )
        assert r3.status_code == 200
        fin = client.post(
            "/api/spechatch/v1/projects/actrun/tests/finish",
            json={"run_id": "run_reg_1"},
        )
        assert fin.status_code == 200
        assert fin.json()["cleared_run_ids"] == ["run_reg_1"]
        bd3 = client.get("/api/spechatch/v1/projects/actrun/board/data")
        assert [r["run_id"] for r in bd3.json()["active_test_runs"]] == ["run_other_2"]

        # 5. TTL auto-expiry prunes orphaned runs cleanly
        future = datetime.now(UTC) + timedelta(seconds=700)
        assert reg.list_active("actrun", now=future) == []

    clear_engine_cache()
    get_settings.cache_clear()
    bus.clear()
    reg.clear()
    get_event_bus().clear()
