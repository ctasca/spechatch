from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.settings import SpechatchSettings, get_settings, load_settings


def test_settings_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "SPECHATCH_URL",
        "SPECHATCH_TIMEOUT",
        "SPECHATCH_CONFIG",
        "SPECHATCH_MCP_PROFILE",
        "SPECHATCH_API_KEY",
        "SPECHATCH_API_TOKEN",
        "SPECHATCH_DATABASE_URL",
        "SPECHATCH_TABLE_PREFIX",
        "SPECHATCH_AUTH_ENABLED",
        "SPECHATCH_WEBHOOK_BATCH_THRESHOLD",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = load_settings(cwd=tmp_path, global_env=tmp_path / "no-global.env")
    assert isinstance(settings, SpechatchSettings)
    assert settings.url == "http://127.0.0.1:8787"
    assert settings.timeout == 30.0
    assert settings.config == Path("spechatch.project.yml")
    assert settings.mcp_profile == "full"
    assert settings.api_key is None
    assert settings.api_token is None
    assert settings.effective_api_key is None
    assert settings.database_url is None
    assert settings.table_prefix == "spechatch_"
    assert settings.auth_enabled is True
    assert settings.webhook_batch_threshold == 3


def test_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPECHATCH_URL", "https://spechatch.internal")
    monkeypatch.setenv("SPECHATCH_TIMEOUT", "45")
    monkeypatch.setenv("SPECHATCH_CONFIG", "custom/project.yml")
    monkeypatch.setenv("SPECHATCH_MCP_PROFILE", "core")
    monkeypatch.setenv("SPECHATCH_API_KEY", "shk_env_key")
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", "postgresql://localhost/spechatch")
    monkeypatch.setenv("SPECHATCH_TABLE_PREFIX", "custom_")
    monkeypatch.setenv("SPECHATCH_AUTH_ENABLED", "false")
    monkeypatch.setenv("SPECHATCH_WEBHOOK_BATCH_THRESHOLD", "5")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.url == "https://spechatch.internal"
    assert settings.timeout == 45.0
    assert settings.config == Path("custom/project.yml")
    assert settings.mcp_profile == "core"
    assert settings.effective_api_key == "shk_env_key"
    assert settings.database_url == "postgresql://localhost/spechatch"
    assert settings.table_prefix == "custom_"
    assert settings.auth_enabled is False
    assert settings.webhook_batch_threshold == 5
    get_settings.cache_clear()

    # 0 disables batching; negative values are rejected
    from pydantic import ValidationError

    monkeypatch.setenv("SPECHATCH_WEBHOOK_BATCH_THRESHOLD", "0")
    assert get_settings().webhook_batch_threshold == 0
    get_settings.cache_clear()
    monkeypatch.setenv("SPECHATCH_WEBHOOK_BATCH_THRESHOLD", "-1")
    with pytest.raises(ValidationError):
        get_settings()
    get_settings.cache_clear()


def test_settings_multi_env_file_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("SPECHATCH_URL", "SPECHATCH_API_KEY", "SPECHATCH_API_TOKEN"):
        monkeypatch.delenv(var, raising=False)

    global_env = tmp_path / "global.env"
    global_env.write_text(
        "SPECHATCH_URL=https://global.internal\nSPECHATCH_API_KEY=shk_global\n",
        encoding="utf-8",
    )

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".env").write_text("SPECHATCH_URL=https://root.internal\n", encoding="utf-8")

    local_dir = repo / ".spechatch"
    local_dir.mkdir()
    (local_dir / ".env").write_text(
        "SPECHATCH_API_KEY=shk_local_wins\n",
        encoding="utf-8",
    )

    # local (.spechatch/.env) overrides root (.env) overrides global
    settings = load_settings(cwd=repo, global_env=global_env)
    assert settings.url == "https://root.internal"
    assert settings.effective_api_key == "shk_local_wins"

    # Process env overrides everything
    monkeypatch.setenv("SPECHATCH_API_KEY", "shk_process_env_wins")
    settings_env = load_settings(cwd=repo, global_env=global_env)
    assert settings_env.effective_api_key == "shk_process_env_wins"


def test_settings_secret_prefix_override_and_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in (
        "SPECHATCH_URL",
        "SPECHATCH_API_KEY",
        "SPECHATCH_ACME_API_KEY",
        "SPECHATCH_ACME_URL",
    ):
        monkeypatch.delenv(var, raising=False)

    global_env = tmp_path / "global.env"
    global_env.write_text(
        "SPECHATCH_URL=https://shared.internal\n"
        "SPECHATCH_API_KEY=shk_shared\n"
        "SPECHATCH_ACME_API_KEY=shk_acme_only\n",
        encoding="utf-8",
    )

    # Project ACME gets its own API key while inheriting shared URL
    s_acme = load_settings(cwd=tmp_path, global_env=global_env, secret_prefix="ACME")
    assert s_acme.effective_api_key == "shk_acme_only"
    assert s_acme.url == "https://shared.internal"

    # Project BETA falls back to shared API key and URL
    s_beta = load_settings(cwd=tmp_path, global_env=global_env, secret_prefix="BETA")
    assert s_beta.effective_api_key == "shk_shared"
    assert s_beta.url == "https://shared.internal"

    # Repo-local unprefixed .spechatch/.env overrides global project-prefixed key
    repo = tmp_path / "acme-repo"
    local_dir = repo / ".spechatch"
    local_dir.mkdir(parents=True)
    (local_dir / ".env").write_text("SPECHATCH_API_KEY=shk_local_unprefixed\n", encoding="utf-8")

    s_local = load_settings(cwd=repo, global_env=global_env, secret_prefix="ACME")
    assert s_local.effective_api_key == "shk_local_unprefixed"
    assert s_local.url == "https://shared.internal"

    # Process env overrides repo-local .spechatch/.env
    monkeypatch.setenv("SPECHATCH_API_KEY", "shk_env_wins")
    s_env = load_settings(cwd=repo, global_env=global_env, secret_prefix="ACME")
    assert s_env.effective_api_key == "shk_env_wins"


def test_settings_auto_detects_secret_prefix_from_project_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("SPECHATCH_DATABASE_URL", "SPECHATCH_ACME_DATABASE_URL"):
        monkeypatch.delenv(var, raising=False)

    global_env = tmp_path / "global.env"
    global_env.write_text(
        "SPECHATCH_DATABASE_URL=postgresql://shared/db\n"
        "SPECHATCH_ACME_DATABASE_URL=postgresql://acme/neondb?sslmode=require\n",
        encoding="utf-8",
    )

    repo = tmp_path / "acme-repo"
    repo.mkdir()
    (repo / "spechatch.project.yml").write_text(
        "version: 1\nproject: acme\nsecret_prefix: ACME\n",
        encoding="utf-8",
    )

    # Without passing secret_prefix, load_settings auto-detects ACME from spechatch.project.yml
    settings = load_settings(cwd=repo, global_env=global_env)
    assert settings.database_url == "postgresql://acme/neondb?sslmode=require"
