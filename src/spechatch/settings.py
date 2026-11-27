"""Runtime environment settings for spechatch."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class SpechatchSettings(BaseSettings):
    """Typed SPECHATCH_* environment configuration."""

    model_config = SettingsConfigDict(
        env_prefix="SPECHATCH_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    url: str = "http://127.0.0.1:8787"
    config: Path = Path("spechatch.project.yml")
    api_token: str | None = None
    database_url: str | None = None


@lru_cache(maxsize=1)
def get_settings() -> SpechatchSettings:
    """Return the cached SpechatchSettings instance."""
    return SpechatchSettings()
