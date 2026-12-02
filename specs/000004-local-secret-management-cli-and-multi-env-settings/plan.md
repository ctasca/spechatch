# 000004 — Technical Plan

## 1. Architecture & Modules

```text
src/spechatch/
├── secrets.py    # Global/local .env secret store, key normalization, chmod 0600, .gitignore guard, masking
├── settings.py   # SpechatchSettings with multi-file env_file precedence + api_key/table_prefix/auth_enabled
└── cli.py        # Add `spechatch secret put|edit|get|list|delete` subcommands
```

No new third-party dependencies are required (`getpass`, `os`, `re`, `pathlib`, `pydantic-settings` are already available).

## 2. Core Contracts

### `secrets.py`
- `SecretError(Exception)`
- `SecretEntry(BaseModel)`: `key: str`, `value: str`, `source: Literal["env", "local", "global"]`
- `global_secrets_path() -> Path`: returns `Path.home() / ".config" / "spechatch" / ".env"`.
- `local_secrets_path(cwd: Path) -> Path`: returns `cwd / ".spechatch" / ".env"`.
- `normalize_secret_key(raw_key: str) -> str`: uppercases, strips whitespace, prepends `SPECHATCH_` if missing, validates `^[A-Z][A-Z0-9_]*$`.
- `mask_secret(value: str) -> str`: for `len <= 8` returns `"****"`; otherwise returns `f"{value[:4]}****{value[-4:]}"`.
- `ensure_local_env_gitignored(cwd: Path) -> bool`: checks if `.spechatch/.env` or `.spechatch/` is already listed in `cwd / ".gitignore"`; appends `.spechatch/.env` if missing and returns `True` if modified.
- `put_secret(key, value, *, path) -> str` (upsert + `chmod 0o600`)
- `edit_secret(key, value, *, path) -> str` (update existing or raise `SecretError`)
- `delete_secret(key, *, path) -> str` (remove existing or raise `SecretError`)
- `list_secrets(*, global_path, local_path, scope="all") -> list[SecretEntry]`
- `get_secret(key, *, global_path, local_path, scope="all") -> SecretEntry | None`

### `settings.py`
- `SpechatchSettings(BaseSettings)`:
  - `url: str = "http://127.0.0.1:8787"`
  - `config: Path = Path("spechatch.project.yml")`
  - `api_key: str | None = None`
  - `api_token: str | None = None`
  - `database_url: str | None = None`
  - `table_prefix: str = "spechatch_"`
  - `auth_enabled: bool = False`
  - `@property def effective_api_key(self) -> str | None`: returns `self.api_key or self.api_token`.
- `get_settings(cwd: Path | None = None, global_env: Path | None = None)` / `@lru_cache` default `get_settings()` passes `_env_file=(global_env, root_env, local_env)` so `pydantic-settings` resolves `env > local > root .env > global` natively with zero raw `os.getenv`!

## 3. Test Strategy
- `tests/test_secrets.py`: key normalization & invalid key rejection, `put`/`edit`/`delete`/`list`/`get`, value quoting with spaces/`#`, `0o600` POSIX permissions, `.gitignore` guard idempotency, masking.
- `tests/test_settings.py`: multi-file precedence (`env > .spechatch/.env > .env > global`), `effective_api_key`, new fields (`table_prefix`, `auth_enabled`).
- `tests/test_cli_secret.py`: end-to-end CLI tests for `secret put`, `secret edit`, `secret get` (masked + `--reveal`), `secret list`, `secret delete`, `--local` `.gitignore` update, and interactive `getpass` prompt mocking.
