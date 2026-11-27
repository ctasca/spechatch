from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli


def test_cli_secret_put_get_list_edit_delete(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    global_env = tmp_path / "home_cfg" / ".env"
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()

    # Empty list
    assert run_cli(["secret", "list"], cwd=repo_dir, global_env=global_env) == 0
    assert "No secrets stored" in capsys.readouterr().out

    # Put global secret
    assert (
        run_cli(
            ["secret", "put", "API_KEY", "shk_1234567890abcd"], cwd=repo_dir, global_env=global_env
        )
        == 0
    )
    assert "Saved SPECHATCH_API_KEY (global:" in capsys.readouterr().out

    # Get masked vs revealed
    assert run_cli(["secret", "get", "api_key"], cwd=repo_dir, global_env=global_env) == 0
    out_masked = capsys.readouterr().out
    assert "shk_****abcd" in out_masked
    assert "1234567890" not in out_masked

    assert (
        run_cli(["secret", "get", "api_key", "--reveal"], cwd=repo_dir, global_env=global_env) == 0
    )
    assert "shk_1234567890abcd" in capsys.readouterr().out

    # Put local secret adds .spechatch/.env to .gitignore
    assert (
        run_cli(
            ["secret", "put", "API_KEY", "shk_local_override_99", "--local"],
            cwd=repo_dir,
            global_env=global_env,
        )
        == 0
    )
    out_local = capsys.readouterr().out
    assert "Added .spechatch/.env to .gitignore" in out_local
    assert ".spechatch/.env" in (repo_dir / ".gitignore").read_text(encoding="utf-8")

    # Edit existing local secret
    assert (
        run_cli(
            ["secret", "edit", "API_KEY", "shk_local_edited_77", "--local"],
            cwd=repo_dir,
            global_env=global_env,
        )
        == 0
    )
    capsys.readouterr()

    # Edit missing key fails
    assert (
        run_cli(
            ["secret", "edit", "NONEXISTENT", "val"],
            cwd=repo_dir,
            global_env=global_env,
        )
        == 1
    )
    assert "spechatch secret put" in capsys.readouterr().err

    # Delete local secret
    assert (
        run_cli(["secret", "delete", "API_KEY", "--local"], cwd=repo_dir, global_env=global_env)
        == 0
    )
    assert "Deleted SPECHATCH_API_KEY (local:" in capsys.readouterr().out


def test_cli_secret_put_interactive_getpass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    global_env = tmp_path / "home_cfg" / ".env"
    monkeypatch.setattr("spechatch.cli.getpass.getpass", lambda _prompt: "shk_prompted_secret_42")

    assert run_cli(["secret", "put", "API_KEY"], cwd=tmp_path, global_env=global_env) == 0
    capsys.readouterr()

    assert (
        run_cli(["secret", "get", "API_KEY", "--reveal"], cwd=tmp_path, global_env=global_env) == 0
    )
    assert "shk_prompted_secret_42" in capsys.readouterr().out


def test_cli_secret_auto_uses_project_secret_prefix_and_shared_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    global_env = tmp_path / "home_cfg" / ".env"
    repo_dir = tmp_path / "normify-repo"
    repo_dir.mkdir()

    # Initialize repo -> auto-populates secret_prefix: NORMIFY
    assert run_cli(["init", "--project", "normify"], cwd=repo_dir) == 0
    capsys.readouterr()

    # Default put uses SPECHATCH_NORMIFY_API_KEY
    assert (
        run_cli(
            ["secret", "put", "API_KEY", "shk_normify_key_1234"],
            cwd=repo_dir,
            global_env=global_env,
        )
        == 0
    )
    assert "Saved SPECHATCH_NORMIFY_API_KEY" in capsys.readouterr().out

    # --shared put writes unprefixed SPECHATCH_API_KEY
    assert (
        run_cli(
            ["secret", "put", "API_KEY", "shk_shared_key_5678", "--shared"],
            cwd=repo_dir,
            global_env=global_env,
        )
        == 0
    )
    assert "Saved SPECHATCH_API_KEY" in capsys.readouterr().out

    # get inside normify resolves project-specific key; --shared resolves shared key
    assert (
        run_cli(["secret", "get", "API_KEY", "--reveal"], cwd=repo_dir, global_env=global_env) == 0
    )
    assert "SPECHATCH_NORMIFY_API_KEY=shk_normify_key_1234" in capsys.readouterr().out

    assert (
        run_cli(
            ["secret", "get", "API_KEY", "--shared", "--reveal"],
            cwd=repo_dir,
            global_env=global_env,
        )
        == 0
    )
    assert "SPECHATCH_API_KEY=shk_shared_key_5678" in capsys.readouterr().out

    # --local omits secret_prefix (repo-local .spechatch/.env is already isolated) and overrides global prefixed
    assert (
        run_cli(
            ["secret", "put", "API_KEY", "shk_local_override_9999", "--local"],
            cwd=repo_dir,
            global_env=global_env,
        )
        == 0
    )
    out_local = capsys.readouterr().out
    assert "Saved SPECHATCH_API_KEY (local:" in out_local

    assert (
        run_cli(["secret", "get", "API_KEY", "--reveal"], cwd=repo_dir, global_env=global_env) == 0
    )
    assert "SPECHATCH_API_KEY=shk_local_override_9999 [local]" in capsys.readouterr().out

    # --local DATABASE_URL writes unprefixed SPECHATCH_DATABASE_URL without needing --shared
    assert (
        run_cli(
            [
                "secret",
                "put",
                "DATABASE_URL",
                "postgresql://user:pw@ep.neon.tech/neondb",
                "--local",
            ],
            cwd=repo_dir,
            global_env=global_env,
        )
        == 0
    )
    assert "Saved SPECHATCH_DATABASE_URL (local:" in capsys.readouterr().out
