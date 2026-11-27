from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.settings import SpechatchSettings, get_settings


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "SPECHATCH_URL",
        "SPECHATCH_CONFIG",
        "SPECHATCH_API_TOKEN",
        "SPECHATCH_DATABASE_URL",
    ):
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()

    settings = get_settings()
    assert isinstance(settings, SpechatchSettings)
    assert settings.url == "http://127.0.0.1:8787"
    assert settings.config == Path("spechatch.project.yml")
    assert settings.api_token is None
    assert settings.database_url is None


def test_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPECHATCH_URL", "https://spechatch.internal")
    monkeypatch.setenv("SPECHATCH_CONFIG", "custom/project.yml")
    monkeypatch.setenv("SPECHATCH_API_TOKEN", "secret-token")
    monkeypatch.setenv("SPECHATCH_DATABASE_URL", "postgresql://localhost/spechatch")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.url == "https://spechatch.internal"
    assert settings.config == Path("custom/project.yml")
    assert settings.api_token == "secret-token"
    assert settings.database_url == "postgresql://localhost/spechatch"
    get_settings.cache_clear()
