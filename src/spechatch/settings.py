"""Runtime environment settings for spechatch."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from spechatch.secrets import global_secrets_path, local_secrets_path


class SpechatchSettings(BaseSettings):
    """Typed SPECHATCH_* environment configuration."""

    model_config = SettingsConfigDict(
        env_prefix="SPECHATCH_",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    url: str = "http://127.0.0.1:8787"
    timeout: float = Field(default=30.0, gt=0)
    config: Path = Path("spechatch.project.yml")
    locale: str | None = None
    author: str | None = None
    agent_targets: str | None = None
    incubator_auto_sync: bool = False
    mcp_profile: Literal["full", "core"] = "full"
    no_spinner: bool = False
    no_update_check: bool = False
    api_key: str | None = None
    api_token: str | None = None
    database_url: str | None = None
    table_prefix: str = "spechatch_"
    auth_enabled: bool = True
    admin_username: str | None = None
    admin_password: str | None = None
    bootstrap_api_key: str | None = None
    webhook_batch_threshold: int = Field(default=3, ge=0)
    board_session_ttl_seconds: int = Field(default=28800, ge=300, le=86400)
    board_session_sliding: bool = True
    board_session_max_lifetime_seconds: int = Field(default=604800, ge=300, le=2592000)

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


class _OptionalSettingsFields(BaseSettings):
    """Optional mirror of SpechatchSettings fields for per-layer pydantic-settings loading."""

    url: str | None = None
    timeout: float | None = Field(default=None, gt=0)
    config: Path | None = None
    locale: str | None = None
    author: str | None = None
    agent_targets: str | None = None
    incubator_auto_sync: bool | None = None
    mcp_profile: Literal["full", "core"] | None = None
    no_spinner: bool | None = None
    no_update_check: bool | None = None
    api_key: str | None = None
    api_token: str | None = None
    database_url: str | None = None
    table_prefix: str | None = None
    auth_enabled: bool | None = None
    admin_username: str | None = None
    admin_password: str | None = None
    bootstrap_api_key: str | None = None
    webhook_batch_threshold: int | None = Field(default=None, ge=0)
    board_session_ttl_seconds: int | None = Field(default=None, ge=300, le=86400)
    board_session_sliding: bool | None = None
    board_session_max_lifetime_seconds: int | None = Field(default=None, ge=300, le=2592000)


def _load_dotenv_layer(env_prefix: str, env_file: Path) -> dict[str, object]:
    """Load only a single `.env` file layer via pydantic-settings (no process env)."""

    class _DotEnvOnly(_OptionalSettingsFields):
        model_config = SettingsConfigDict(
            env_prefix=env_prefix,
            env_file_encoding="utf-8",
            extra="ignore",
        )

        @classmethod
        def settings_customise_sources(
            cls,
            settings_cls: type[BaseSettings],
            init_settings: PydanticBaseSettingsSource,
            env_settings: PydanticBaseSettingsSource,
            dotenv_settings: PydanticBaseSettingsSource,
            file_secret_settings: PydanticBaseSettingsSource,
        ) -> tuple[PydanticBaseSettingsSource, ...]:
            return (dotenv_settings,)

    loaded = _DotEnvOnly(_env_file=env_file)  # type: ignore[call-arg]
    return {k: v for k, v in loaded.model_dump().items() if v is not None}


def _load_env_layer(env_prefix: str) -> dict[str, object]:
    """Load only process environment variables for `env_prefix` via pydantic-settings."""

    class _EnvOnly(_OptionalSettingsFields):
        model_config = SettingsConfigDict(
            env_prefix=env_prefix,
            extra="ignore",
        )

        @classmethod
        def settings_customise_sources(
            cls,
            settings_cls: type[BaseSettings],
            init_settings: PydanticBaseSettingsSource,
            env_settings: PydanticBaseSettingsSource,
            dotenv_settings: PydanticBaseSettingsSource,
            file_secret_settings: PydanticBaseSettingsSource,
        ) -> tuple[PydanticBaseSettingsSource, ...]:
            return (env_settings,)

    loaded = _EnvOnly()
    return {k: v for k, v in loaded.model_dump().items() if v is not None}


def _detect_secret_prefix(work_dir: Path) -> str | None:
    """Auto-detect `secret_prefix` from `spechatch.project.yml` in `work_dir` if present."""
    config_file = work_dir / "spechatch.project.yml"
    if not _is_readable_file(config_file):
        return None
    try:
        from spechatch.config import load_project_config

        return load_project_config(config_file).secret_prefix
    except Exception:
        return None


def load_settings(
    *,
    cwd: Path | None = None,
    global_env: Path | None = None,
    secret_prefix: str | None = None,
) -> SpechatchSettings:
    """Load SpechatchSettings with strict layer precedence: env > .spechatch/.env > .env > global.

    Within each layer, project-prefixed `SPECHATCH_<PREFIX>_*` keys override shared `SPECHATCH_*`
    keys, while a higher-precedence layer (e.g., repo-local `.spechatch/.env`) always overrides
    lower-precedence layers (e.g., global `~/.config/spechatch/.env`). When `secret_prefix` is
    omitted (`None`), it is auto-detected from `spechatch.project.yml` in `cwd` if present.
    """
    work_dir = (cwd or Path.cwd()).resolve()
    global_path = global_env if global_env is not None else global_secrets_path()
    candidates = (
        global_path,
        work_dir / ".env",
        local_secrets_path(work_dir),
    )
    readable_files = tuple(p for p in candidates if _is_readable_file(p))

    resolved_prefix = _detect_secret_prefix(work_dir) if secret_prefix is None else secret_prefix
    clean_prefix = resolved_prefix.strip().upper().strip("_") if resolved_prefix else ""
    prefixed_env = f"SPECHATCH_{clean_prefix}_" if clean_prefix else None

    merged: dict[str, object] = {}
    for env_file in readable_files:
        merged.update(_load_dotenv_layer("SPECHATCH_", env_file))
        if prefixed_env:
            prefixed_vals = _load_dotenv_layer(prefixed_env, env_file)
            prefixed_vals.pop("auth_enabled", None)
            merged.update(prefixed_vals)

    merged.update(_load_env_layer("SPECHATCH_"))
    if prefixed_env:
        prefixed_env_vals = _load_env_layer(prefixed_env)
        prefixed_env_vals.pop("auth_enabled", None)
        merged.update(prefixed_env_vals)

    return SpechatchSettings.model_validate(merged)


@lru_cache(maxsize=1)
def get_settings() -> SpechatchSettings:
    """Return the cached SpechatchSettings instance."""
    return load_settings()
