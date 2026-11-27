"""Runtime environment settings for spechatch."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from spechatch.secrets import global_secrets_path, local_secrets_path


class SpechatchSettings(BaseSettings):
    """Typed SPECHATCH_* environment configuration."""

    model_config = SettingsConfigDict(
        env_prefix="SPECHATCH_",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    url: str = "http://127.0.0.1:8787"
    config: Path = Path("spechatch.project.yml")
    api_key: str | None = None
    api_token: str | None = None
    database_url: str | None = None
    table_prefix: str = "spechatch_"
    auth_enabled: bool = False
    admin_username: str | None = None
    admin_password: str | None = None
    bootstrap_api_key: str | None = None

    @property
    def effective_api_key(self) -> str | None:
        """Return the active API credential (`SPECHATCH_API_KEY` or legacy `SPECHATCH_API_TOKEN`)."""
        return self.api_key or self.api_token

    @property
    def effective_database_url(self) -> str:
        """Return configured `SPECHATCH_DATABASE_URL` or local SQLite fallback."""
        return self.database_url or "sqlite:///spechatch.db"


def prefixed_table_name(base_name: str, *, prefix: str | None = None) -> str:
    """Apply `SPECHATCH_TABLE_PREFIX` to a logical table name."""
    active_prefix = prefix if prefix is not None else get_settings().table_prefix
    return f"{active_prefix}{base_name}"


def _is_readable_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def load_settings(
    *,
    cwd: Path | None = None,
    global_env: Path | None = None,
) -> SpechatchSettings:
    """Load SpechatchSettings with precedence: env > .spechatch/.env > .env > global .env."""
    work_dir = (cwd or Path.cwd()).resolve()
    global_path = global_env if global_env is not None else global_secrets_path()
    candidates = (
        global_path,
        work_dir / ".env",
        local_secrets_path(work_dir),
    )
    readable_files = tuple(p for p in candidates if _is_readable_file(p))
    return SpechatchSettings(_env_file=readable_files or None)  # type: ignore[call-arg]


@lru_cache(maxsize=1)
def get_settings() -> SpechatchSettings:
    """Return the cached SpechatchSettings instance."""
    return load_settings()
