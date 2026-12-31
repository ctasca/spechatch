"""Local and global secret management (`.spechatch/.env` & `~/.config/spechatch/.env`)."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_ENV_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$")
_NEEDS_QUOTES_RE = re.compile(r'[\s#"\'\\]')

SecretSource = Literal["local", "global"]
SecretScope = Literal["all", "local", "global"]


class SecretError(Exception):
    """Raised on invalid secret key/value or missing secret target."""


class SecretEntry(BaseModel):
    """Stored secret key, value, and store origin."""

    key: str
    value: str
    source: SecretSource


def global_secrets_path() -> Path:
    """Return the default user-global secrets `.env` file path."""
    return Path.home() / ".config" / "spechatch" / ".env"


def local_secrets_path(cwd: Path) -> Path:
    """Return the repo-local secrets `.env` file path."""
    return cwd / ".spechatch" / ".env"


def normalize_secret_key(
    raw_key: str,
    *,
    secret_prefix: str | None = None,
) -> str:
    """Normalize and validate a secret key to `SPECHATCH_[<PREFIX>_]<KEY>` form."""
    cleaned = raw_key.strip().upper()
    if not cleaned:
        raise SecretError("Secret key must not be empty.")

    if secret_prefix:
        clean_prefix = secret_prefix.strip().upper().strip("_")
        if not clean_prefix or not _KEY_RE.match(clean_prefix):
            raise SecretError(f"Invalid secret_prefix '{secret_prefix}'.")
        target_ns = f"SPECHATCH_{clean_prefix}_"
        if cleaned.startswith(target_ns):
            pass
        elif cleaned.startswith("SPECHATCH_"):
            cleaned = f"{target_ns}{cleaned[len('SPECHATCH_') :]}"
        else:
            cleaned = f"{target_ns}{cleaned}"
    elif not cleaned.startswith("SPECHATCH_"):
        cleaned = f"SPECHATCH_{cleaned}"

    if not _KEY_RE.match(cleaned):
        raise SecretError(
            f"Invalid secret key '{raw_key}'. Use alphanumeric characters and underscores only."
        )
    return cleaned


def mask_secret(value: str) -> str:
    """Return a masked representation of a secret value safe for terminal output."""
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}****{value[-4:]}"


def _format_env_value(value: str) -> str:
    if not value or _NEEDS_QUOTES_RE.search(value):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _parse_env_value(raw: str) -> str:
    stripped = raw.strip()
    if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in ('"', "'"):
        quote = stripped[0]
        inner = stripped[1:-1]
        if quote == '"':
            return inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner
    # Strip unquoted inline comment (` # ...`)
    comment_idx = stripped.find(" #")
    if comment_idx != -1:
        return stripped[:comment_idx].rstrip()
    return stripped


def _read_env_file(path: Path) -> tuple[list[str], dict[str, str]]:
    if not path.is_file():
        return [], {}
    lines = path.read_text(encoding="utf-8").splitlines()
    entries: dict[str, str] = {}
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _ENV_LINE_RE.match(line)
        if match:
            key = match.group(1).strip()
            entries[key] = _parse_env_value(match.group(2))
    return lines, entries


_AUTO_GITIGNORE_HEADER = "# Created by spechatch automatically."
_GLOBAL_DIR_GITIGNORE = f"{_AUTO_GITIGNORE_HEADER}\n*\n"
_LOCAL_DIR_GITIGNORE = (
    f"{_AUTO_GITIGNORE_HEADER}\n*\n!templates/\n!templates/**\n!packs/\n!packs/**\n"
)


def _ensure_dir_gitignore(directory: Path) -> None:
    """Create (or upgrade auto-generated) `.gitignore` inside a secrets directory."""
    gitignore_path = directory / ".gitignore"
    expected = _LOCAL_DIR_GITIGNORE if directory.name == ".spechatch" else _GLOBAL_DIR_GITIGNORE
    if gitignore_path.exists():
        if directory.name == ".spechatch":
            existing = gitignore_path.read_text(encoding="utf-8")
            if existing.startswith(_AUTO_GITIGNORE_HEADER) and "!packs/" not in existing:
                gitignore_path.write_text(expected, encoding="utf-8")
        return
    gitignore_path.write_text(expected, encoding="utf-8")


def _write_env_lines(path: Path, lines: list[str]) -> None:
    if not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass

    _ensure_dir_gitignore(path.parent)
    content = "\n".join(lines) + ("\n" if lines else "")
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def ensure_local_env_gitignored(cwd: Path) -> bool:
    """Ensure `.spechatch/.env` is listed in `cwd/.gitignore`. Returns True if modified."""
    gitignore = cwd / ".gitignore"
    entry = ".spechatch/.env"
    covered_patterns = {entry, ".spechatch/", ".spechatch/*", "/.spechatch/.env", "/.spechatch/"}

    existing_lines: list[str] = []
    if gitignore.is_file():
        existing_lines = gitignore.read_text(encoding="utf-8").splitlines()
        if any(line.strip() in covered_patterns for line in existing_lines):
            return False

    new_lines = list(existing_lines)
    if new_lines and new_lines[-1].strip():
        new_lines.append("")
    new_lines.append(entry)
    gitignore.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return True


def put_secret(
    raw_key: str,
    value: str,
    *,
    path: Path,
    secret_prefix: str | None = None,
) -> str:
    """Create or update a secret in `path` with mode 0600. Returns normalized key."""
    key = normalize_secret_key(raw_key, secret_prefix=secret_prefix)
    cleaned_value = value.strip()
    if not cleaned_value:
        raise SecretError(
            "Secret value must not be empty. Use 'spechatch secret delete' to remove."
        )

    lines, _ = _read_env_file(path)
    formatted = f"{key}={_format_env_value(cleaned_value)}"
    updated = False
    new_lines: list[str] = []
    for line in lines:
        match = (
            _ENV_LINE_RE.match(line) if line.strip() and not line.lstrip().startswith("#") else None
        )
        if match and match.group(1).strip() == key:
            if not updated:
                new_lines.append(formatted)
                updated = True
        else:
            new_lines.append(line)

    if not updated:
        new_lines.append(formatted)

    _write_env_lines(path, new_lines)
    return key


def edit_secret(
    raw_key: str,
    value: str,
    *,
    path: Path,
    secret_prefix: str | None = None,
) -> str:
    """Update an existing secret in `path`; raises SecretError if the key does not exist."""
    key = normalize_secret_key(raw_key, secret_prefix=secret_prefix)
    _, entries = _read_env_file(path)
    if key not in entries:
        raise SecretError(
            f"Secret '{key}' not found in {path}. Use 'spechatch secret put' to create it."
        )
    return put_secret(key, value, path=path)


def delete_secret(
    raw_key: str,
    *,
    path: Path,
    secret_prefix: str | None = None,
) -> str:
    """Remove an existing secret from `path`; raises SecretError if not found."""
    key = normalize_secret_key(raw_key, secret_prefix=secret_prefix)
    lines, entries = _read_env_file(path)
    if key not in entries:
        raise SecretError(f"Secret '{key}' not found in {path}.")

    new_lines: list[str] = []
    for line in lines:
        match = (
            _ENV_LINE_RE.match(line) if line.strip() and not line.lstrip().startswith("#") else None
        )
        if match and match.group(1).strip() == key:
            continue
        new_lines.append(line)

    _write_env_lines(path, new_lines)
    return key


def list_secrets(
    *,
    global_path: Path,
    local_path: Path,
    scope: SecretScope = "all",
) -> list[SecretEntry]:
    """List stored secrets from global and/or local stores (local overrides global)."""
    merged: dict[str, SecretEntry] = {}

    if scope in ("all", "global"):
        _, global_entries = _read_env_file(global_path)
        for key, value in global_entries.items():
            merged[key] = SecretEntry(key=key, value=value, source="global")

    if scope in ("all", "local"):
        _, local_entries = _read_env_file(local_path)
        for key, value in local_entries.items():
            merged[key] = SecretEntry(key=key, value=value, source="local")

    return [merged[k] for k in sorted(merged.keys())]


def get_secret(
    raw_key: str,
    *,
    global_path: Path,
    local_path: Path,
    scope: SecretScope = "all",
    secret_prefix: str | None = None,
) -> SecretEntry | None:
    """Look up a secret: local store overrides global; prefixed beats unprefixed within each store."""
    shared_key = normalize_secret_key(raw_key)
    prefixed_key = (
        normalize_secret_key(raw_key, secret_prefix=secret_prefix) if secret_prefix else None
    )

    stores: list[tuple[SecretSource, Path]] = []
    if scope in ("all", "local"):
        stores.append(("local", local_path))
    if scope in ("all", "global"):
        stores.append(("global", global_path))

    for source, path in stores:
        _, entries = _read_env_file(path)
        if prefixed_key and prefixed_key in entries:
            return SecretEntry(key=prefixed_key, value=entries[prefixed_key], source=source)
        if shared_key in entries:
            return SecretEntry(key=shared_key, value=entries[shared_key], source=source)
    return None
