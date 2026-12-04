from __future__ import annotations

import io
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.incubator.app import create_app
from spechatch.incubator.database import clear_engine_cache
from spechatch.incubator.events import get_event_bus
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


def _bridge_urlopen_to_testclient(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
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


def test_cli_coordination_and_offline_draft_sync(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'cli_coord.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://incubator.test")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()

    with TestClient(create_app(run_startup=True)) as client:
        _bridge_urlopen_to_testclient(client, monkeypatch)

        # Create project in incubator
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "demo-repo", "name": "Demo Repo"},
            ).status_code
            == 201
        )

        repo = tmp_path / "demo-repo"
        repo.mkdir()
        assert run_cli(["init", "--project", "demo-repo"], cwd=repo) == 0
        assert run_cli(["constitute"], cwd=repo) == 0
        assert run_cli(["new", "epic", "Phase 2"], cwd=repo) == 0
        assert (
            run_cli(["new", "spec", "Offline First", "--epic", "E-0001", "--offline"], cwd=repo)
            == 0
        )
        capsys.readouterr()

        draft_dirs = sorted((repo / "specs").glob("DRAFT-*"))
        assert len(draft_dirs) == 1
        draft_1_id = draft_dirs[0].name

        assert (
            run_cli(
                [
                    "new",
                    "spec",
                    "Offline Second",
                    "--epic",
                    "E-0001",
                    "--depends-on",
                    draft_1_id,
                    "--offline",
                ],
                cwd=repo,
            )
            == 0
        )
        capsys.readouterr()

        # Bootstrap epic first
        assert run_cli(["bootstrap"], cwd=repo) == 0
        capsys.readouterr()

        # Run `spechatch sync` to reconcile offline DRAFT-* specs -> sequential IDs 000001 & 000002
        assert run_cli(["sync"], cwd=repo) == 0
        sync_out = capsys.readouterr().out
        assert "Reconciled 2 offline draft(s)" in sync_out
        assert not list((repo / "specs").glob("DRAFT-*"))
        assert (repo / "specs" / "000001-offline-first" / "specification.md").is_file()
        second_text = (repo / "specs" / "000002-offline-second" / "specification.md").read_text(
            encoding="utf-8"
        )
        assert "000001" in second_text
        assert draft_1_id not in second_text

        # CLI approve, claim, epic status/next, context, revise
        assert (
            run_cli(["approve", "000001", "--phase", "specify", "--comment", "ok"], cwd=repo) == 0
        )
        assert "Approved 000001 phase 'specify'" in capsys.readouterr().out

        assert run_cli(["claim", "000001", "--ttl", "600"], cwd=repo) == 0
        assert "Claimed 000001" in capsys.readouterr().out

        assert run_cli(["epic", "status", "E-0001"], cwd=repo) == 0
        assert "E-0001" in capsys.readouterr().out

        assert run_cli(["claim", "000001", "--release"], cwd=repo) == 0
        assert "Released lease on 000001" in capsys.readouterr().out

        assert run_cli(["epic", "next", "E-0001"], cwd=repo) == 0
        assert "000001" in capsys.readouterr().out

        assert run_cli(["context", "--spec", "000002", "--json"], cwd=repo) == 0
        ctx_out = capsys.readouterr().out
        assert '"spec_id": "000002"' in ctx_out
        assert '"local_constitution_hash"' in ctx_out

        assert (
            run_cli(
                [
                    "revise",
                    "000001",
                    "--summary",
                    "Clarify retry behavior",
                    "--added",
                    "Exponential backoff",
                ],
                cwd=repo,
            )
            == 0
        )
        assert "Revised 000001 -> rev 2" in capsys.readouterr().out
        first_text = (repo / "specs" / "000001-offline-first" / "specification.md").read_text(
            encoding="utf-8"
        )
        assert "## Revision 2 — Change Delta" in first_text
        assert "Exponential backoff" in first_text

        # Second sync reports nothing to reconcile
        assert run_cli(["sync"], cwd=repo) == 0
        assert "No offline DRAFT specs found" in capsys.readouterr().out

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()


def test_cli_roadmap_sync_remote_prune(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Covers 000058 CLI `spechatch roadmap sync --remote --prune` dry-run, live prune, and --local guard."""
    db_url = f"sqlite:///{tmp_path / 'cli_prune.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://incubator.test")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()

    with TestClient(create_app(run_startup=True)) as client:
        _bridge_urlopen_to_testclient(client, monkeypatch)

        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "prune-repo", "name": "Prune Repo"},
            ).status_code
            == 201
        )

        repo = tmp_path / "prune-repo"
        repo.mkdir()
        assert run_cli(["init", "--project", "prune-repo"], cwd=repo) == 0
        assert run_cli(["constitute"], cwd=repo) == 0
        assert run_cli(["new", "nice-to-have", "Digest Mode"], cwd=repo) == 0
        capsys.readouterr()

        # Inject an orphaned spec directly into the Incubator ledger that does not exist on disk
        assert (
            client.post(
                "/api/spechatch/v1/projects/prune-repo/roadmap",
                json={
                    "spec_id": "000058",
                    "kind": "nice-to-have",
                    "title": "Ghost Orphan",
                    "status": "draft",
                },
            ).status_code
            == 200
        )

        # --prune with --local must fail cleanly
        assert run_cli(["roadmap", "sync", "--local", "--prune"], cwd=repo) == 1
        err_out = capsys.readouterr().err
        assert "'--prune' requires Incubator sync" in err_out

        # Dry-run previews pruning 000058 without deleting it
        assert run_cli(["roadmap", "sync", "--remote", "--prune", "--dry-run"], cwd=repo) == 0
        dry_out = capsys.readouterr().out
        assert "[dry-run] Would prune 1 orphaned spec(s) (000058)" in dry_out
        remote_ids = {
            r["spec_id"] for r in client.get("/api/spechatch/v1/projects/prune-repo/roadmap").json()
        }
        assert "000058" in remote_ids

        # Live prune removes 000058 from the Incubator
        assert run_cli(["roadmap", "sync", "--remote", "--prune"], cwd=repo) == 0
        live_out = capsys.readouterr().out
        assert "pruned 1 orphaned spec(s) (000058)" in live_out
        assert "1 created, 0 updated, 0 unchanged" in live_out
        remote_ids_after = {
            r["spec_id"] for r in client.get("/api/spechatch/v1/projects/prune-repo/roadmap").json()
        }
        assert "000058" not in remote_ids_after
        assert "NTH-0001" in remote_ids_after

        # Second bulk sync skips unchanged row
        assert run_cli(["roadmap", "sync", "--remote"], cwd=repo) == 0
        repeat_out = capsys.readouterr().out
        assert "0 created, 0 updated, 1 unchanged" in repeat_out

        # AC-4 (000059): Client gracefully falls back to per-spec POST /roadmap on 404 from older server
        orig_urlopen = urllib.request.urlopen

        def _urlopen_without_bulk(
            req: urllib.request.Request, timeout: float = 10.0
        ) -> _FakeHTTPResponse:
            if req.full_url.endswith("/roadmap/bulk"):
                raise urllib.error.HTTPError(
                    req.full_url,
                    404,
                    "Not Found",
                    hdrs=None,  # type: ignore[arg-type]
                    fp=io.BytesIO(b'{"detail":"Not Found"}'),
                )
            return orig_urlopen(req, timeout=timeout)  # type: ignore[return-value]

        monkeypatch.setattr(urllib.request, "urlopen", _urlopen_without_bulk)
        assert run_cli(["roadmap", "sync", "--remote"], cwd=repo) == 0
        fb_out = capsys.readouterr().out
        assert "Synced 1 spec(s) to incubator project 'prune-repo'." in fb_out

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()
