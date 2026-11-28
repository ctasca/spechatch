from __future__ import annotations

import io
import json
import os
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from spechatch.cli import run_cli
from spechatch.hooks import MANAGED_GIT_HOOK_MARKER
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


def _bridge_urlopen(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_urlopen(req: urllib.request.Request, timeout: float = 10.0) -> _FakeHTTPResponse:
        url = req.full_url
        path = "/" + url.split("://", 1)[1].split("/", 1)[1]
        resp = client.request(
            req.get_method(),
            path,
            headers=dict(req.header_items()),
            content=req.data if isinstance(req.data, bytes) else None,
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


def test_init_emits_simplified_hooks_config(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "acme"], cwd=tmp_path) == 0
    raw = (tmp_path / "spechatch.project.yml").read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    assert data["hooks"] == {"before-spec": [], "after-spec": []}
    assert "before-spec-step" not in raw
    assert "after-spec-step" not in raw


def test_before_and_after_spec_hooks_with_kinds_filter_and_abort(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["init", "--project", "acme"], cwd=tmp_path) == 0

    log_file = tmp_path / "hook_events.jsonl"
    logger_script = tmp_path / "log_hook.py"
    logger_script.write_text(
        "import sys, pathlib\n"
        f"pathlib.Path({str(log_file)!r}).open('a', encoding='utf-8').write(sys.stdin.read() + '\\n')\n",
        encoding="utf-8",
    )
    fail_script = tmp_path / "fail_hook.py"
    fail_script.write_text(
        "import sys; sys.stderr.write('blocked hotfix'); sys.exit(2)\n", encoding="utf-8"
    )

    cfg_path = tmp_path / "spechatch.project.yml"
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    data["hooks"] = {
        "before-spec": [
            {"command": f'"{sys.executable}" "{logger_script}"'},
            {"command": f'"{sys.executable}" "{fail_script}"', "kinds": ["hotfix"]},
        ],
        "after-spec": [
            {"command": f'"{sys.executable}" "{logger_script}"', "kinds": ["spec", "epic"]},
        ],
    }
    cfg_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    # 1. `spec` runs before-spec + after-spec logger (skips hotfix-only fail_script)
    assert run_cli(["new", "spec", "Normal Feature"], cwd=tmp_path) == 0
    capsys.readouterr()
    lines = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
    assert [e["event"] for e in lines] == ["before-spec", "after-spec"]
    assert lines[0]["kind"] == "spec"
    assert lines[1]["spec_id"] == "000001"

    # 2. `hotfix` hits fail_script in before-spec -> aborts without creating hotfix file
    assert run_cli(["new", "hotfix", "Urgent Patch"], cwd=tmp_path) == 1
    assert "blocked hotfix" in capsys.readouterr().err
    assert not list((tmp_path / "specs" / "hotfixes").glob("HF-*"))

    # 3. `--no-hooks` bypasses failing hook
    assert run_cli(["new", "hotfix", "Urgent Patch", "--no-hooks"], cwd=tmp_path) == 0
    assert len(list((tmp_path / "specs" / "hotfixes").glob("HF-*.md"))) == 1


def test_cli_step_local_and_remote_sync(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_url = f"sqlite:///{tmp_path / 'step.db'}"
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", db_url)
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "spechatch_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_URL", "http://incubator.test")
    get_settings.cache_clear()
    clear_engine_cache()
    get_event_bus().clear()

    with TestClient(create_app(run_startup=True)) as client:
        _bridge_urlopen(client, monkeypatch)
        assert (
            client.post(
                "/api/spechatch/v1/projects",
                json={"slug": "acme", "name": "Acme"},
            ).status_code
            == 201
        )

        repo = tmp_path / "repo"
        repo.mkdir()
        assert run_cli(["init", "--project", "acme"], cwd=repo) == 0
        assert run_cli(["new", "spec", "Task Progress"], cwd=repo) == 0
        capsys.readouterr()

        tasks_file = repo / "specs" / "000001-task-progress" / "tasks.md"
        tasks_file.write_text(
            "# 000001 — Atomic Tasks\n\n- [x] T1\n- [x] T2\n- [ ] T3\n",
            encoding="utf-8",
        )

        assert run_cli(["step", "000001", "--remote"], cwd=repo) == 0
        out = capsys.readouterr().out
        assert "000001 (spec, status=draft): 2/3 tasks complete" in out

        rm = client.get("/api/spechatch/v1/projects/acme/roadmap").json()
        assert rm[0]["tasks_done"] == 2
        assert rm[0]["tasks_total"] == 3

        assert run_cli(["step", "999999"], cwd=repo) == 1
        assert "not found" in capsys.readouterr().err

    clear_engine_cache()
    get_settings.cache_clear()
    get_event_bus().clear()


def test_install_and_uninstall_git_hooks_standard_and_worktree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Missing .git fails clearly
    no_git = tmp_path / "no-git"
    no_git.mkdir()
    assert run_cli(["install-hooks"], cwd=no_git) == 1
    assert "Not a Git repository" in capsys.readouterr().err

    # Standard .git directory
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    assert run_cli(["install-hooks"], cwd=repo) == 0
    hook_file = repo / ".git" / "hooks" / "pre-commit"
    assert hook_file.is_file()
    assert MANAGED_GIT_HOOK_MARKER in hook_file.read_text(encoding="utf-8")
    if os.name == "posix":
        assert stat.S_IMODE(hook_file.stat().st_mode) & stat.S_IXUSR

    # Idempotent re-run
    assert run_cli(["install-hooks"], cwd=repo) == 0
    assert "already up to date" in capsys.readouterr().out

    # Uninstall removes managed hook
    assert run_cli(["install-hooks", "--uninstall"], cwd=repo) == 0
    assert not hook_file.exists()

    # Refuses to overwrite or uninstall unmanaged hook without --force
    hook_file.write_text("#!/bin/sh\necho custom\n", encoding="utf-8")
    assert run_cli(["install-hooks"], cwd=repo) == 1
    assert "unmanaged" in capsys.readouterr().err
    assert run_cli(["install-hooks", "--uninstall"], cwd=repo) == 1
    assert "unmanaged" in capsys.readouterr().err

    # --force overwrites unmanaged hook
    assert run_cli(["install-hooks", "--force"], cwd=repo) == 0
    assert MANAGED_GIT_HOOK_MARKER in hook_file.read_text(encoding="utf-8")

    # Worktree `.git` file pointing to external gitdir
    real_gitdir = tmp_path / "real_gitdir"
    real_gitdir.mkdir()
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {real_gitdir}\n", encoding="utf-8")
    assert run_cli(["install-hooks"], cwd=worktree) == 0
    assert (real_gitdir / "hooks" / "pre-commit").is_file()
