from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from spechatch.secrets import (
    SecretError,
    delete_secret,
    edit_secret,
    ensure_local_env_gitignored,
    get_secret,
    list_secrets,
    mask_secret,
    normalize_secret_key,
    put_secret,
)


def test_normalize_and_validate_secret_keys() -> None:
    assert normalize_secret_key("api_key") == "SPECHATCH_API_KEY"
    assert normalize_secret_key("SPECHATCH_URL") == "SPECHATCH_URL"
    assert normalize_secret_key("  url  ") == "SPECHATCH_URL"

    with pytest.raises(SecretError):
        normalize_secret_key("")
    with pytest.raises(SecretError):
        normalize_secret_key("bad-key!")


def test_mask_secret() -> None:
    assert mask_secret("short") == "****"
    assert mask_secret("12345678") == "****"
    assert mask_secret("shk_abcdef123456") == "shk_****3456"


def test_put_edit_get_list_delete_and_permissions(tmp_path: Path) -> None:
    global_file = tmp_path / "global" / ".env"
    local_file = tmp_path / "repo" / ".spechatch" / ".env"

    key = put_secret("api_key", "shk_global_secret_1234", path=global_file)
    assert key == "SPECHATCH_API_KEY"
    assert global_file.is_file()
    if os.name == "posix":
        mode = stat.S_IMODE(global_file.stat().st_mode)
        assert mode == 0o600

    # Values with spaces and # are safely round-tripped
    put_secret("url", "https://inc.local/path # note", path=global_file)
    entry_url = get_secret("url", global_path=global_file, local_path=local_file)
    assert entry_url is not None
    assert entry_url.value == "https://inc.local/path # note"

    # Local overrides global in merged view
    put_secret("api_key", "shk_local_secret_9999", path=local_file)
    effective = get_secret("api_key", global_path=global_file, local_path=local_file)
    assert effective is not None
    assert effective.value == "shk_local_secret_9999"
    assert effective.source == "local"

    listed = list_secrets(global_path=global_file, local_path=local_file)
    assert [e.key for e in listed] == ["SPECHATCH_API_KEY", "SPECHATCH_URL"]

    # edit updates existing, rejects missing
    edit_secret("api_key", "shk_local_updated_8888", path=local_file)
    updated = get_secret("api_key", global_path=global_file, local_path=local_file, scope="local")
    assert updated is not None
    assert updated.value == "shk_local_updated_8888"

    with pytest.raises(SecretError, match="not found"):
        edit_secret("missing_key", "val", path=local_file)

    # delete removes key, rejects missing
    delete_secret("api_key", path=local_file)
    assert (
        get_secret("api_key", global_path=global_file, local_path=local_file, scope="local") is None
    )
    with pytest.raises(SecretError, match="not found"):
        delete_secret("api_key", path=local_file)


def test_ensure_local_env_gitignored_is_idempotent(tmp_path: Path) -> None:
    assert ensure_local_env_gitignored(tmp_path) is True
    assert ".spechatch/.env" in (tmp_path / ".gitignore").read_text(encoding="utf-8")

    # Second call is a no-op
    assert ensure_local_env_gitignored(tmp_path) is False


def test_secret_prefix_isolation_and_shared_fallback(tmp_path: Path) -> None:
    global_file = tmp_path / "global.env"
    local_file = tmp_path / "local.env"

    assert normalize_secret_key("api_key", secret_prefix="acme") == "SPECHATCH_ACME_API_KEY"
    assert (
        normalize_secret_key("SPECHATCH_API_KEY", secret_prefix="acme") == "SPECHATCH_ACME_API_KEY"
    )
    assert (
        normalize_secret_key("SPECHATCH_ACME_API_KEY", secret_prefix="acme")
        == "SPECHATCH_ACME_API_KEY"
    )

    # Store shared fallback + project-specific keys in the same global file
    put_secret("api_key", "shk_shared_fallback_1111", path=global_file)
    put_secret("api_key", "shk_acme_specific_2222", path=global_file, secret_prefix="ACME")

    acme_entry = get_secret(
        "api_key", global_path=global_file, local_path=local_file, secret_prefix="ACME"
    )
    assert acme_entry is not None
    assert acme_entry.key == "SPECHATCH_ACME_API_KEY"
    assert acme_entry.value == "shk_acme_specific_2222"

    # Unconfigured project falls back cleanly to shared SPECHATCH_API_KEY
    beta_entry = get_secret(
        "api_key", global_path=global_file, local_path=local_file, secret_prefix="BETA"
    )
    assert beta_entry is not None
    assert beta_entry.key == "SPECHATCH_API_KEY"
    assert beta_entry.value == "shk_shared_fallback_1111"

    # Repo-local unprefixed key overrides global project-prefixed key
    put_secret("api_key", "shk_local_unprefixed_3333", path=local_file)
    local_override = get_secret(
        "api_key", global_path=global_file, local_path=local_file, secret_prefix="ACME"
    )
    assert local_override is not None
    assert local_override.key == "SPECHATCH_API_KEY"
    assert local_override.value == "shk_local_unprefixed_3333"
    assert local_override.source == "local"


def test_secret_dirs_auto_create_self_gitignore(tmp_path: Path) -> None:
    global_env = tmp_path / "home_config" / "spechatch" / ".env"
    local_env = tmp_path / "repo" / ".spechatch" / ".env"

    put_secret("api_key", "shk_global_1234", path=global_env)
    global_gi = global_env.parent / ".gitignore"
    assert global_gi.is_file()
    assert global_gi.read_text(encoding="utf-8") == "# Created by spechatch automatically.\n*\n"

    put_secret("api_key", "shk_local_5678", path=local_env)
    local_gi = local_env.parent / ".gitignore"
    assert local_gi.is_file()
    local_gi_text = local_gi.read_text(encoding="utf-8")
    assert "*" in local_gi_text
    assert "!templates/" in local_gi_text

    # Existing custom .gitignore is preserved untouched
    global_gi.write_text("# custom\n.env\n", encoding="utf-8")
    put_secret("url", "https://example.test", path=global_env)
    assert global_gi.read_text(encoding="utf-8") == "# custom\n.env\n"


def test_put_and_edit_secret_trim_outer_whitespace_and_reject_blank(tmp_path: Path) -> None:
    env_file = tmp_path / "global.env"
    local_file = tmp_path / "local.env"

    # Leading/trailing spaces, tabs, and newlines are stripped
    put_secret("api_key", "  \tshk_trimmed_token_9999 \r\n", path=env_file)
    entry = get_secret("api_key", global_path=env_file, local_path=local_file)
    assert entry is not None
    assert entry.value == "shk_trimmed_token_9999"

    # Internal whitespace is preserved while outer whitespace is stripped
    put_secret("author", "  Carlo Tasca  \n", path=env_file)
    author_entry = get_secret("author", global_path=env_file, local_path=local_file)
    assert author_entry is not None
    assert author_entry.value == "Carlo Tasca"

    # edit_secret trims outer whitespace too
    edit_secret("api_key", "\n  shk_edited_token_0000  \t", path=env_file)
    edited = get_secret("api_key", global_path=env_file, local_path=local_file)
    assert edited is not None
    assert edited.value == "shk_edited_token_0000"

    # Whitespace-only values are rejected on both put and edit without altering existing values
    with pytest.raises(SecretError, match="must not be empty"):
        put_secret("url", "   \t\n  ", path=env_file)

    with pytest.raises(SecretError, match="must not be empty"):
        edit_secret("api_key", "   ", path=env_file)

    still_valid = get_secret("api_key", global_path=env_file, local_path=local_file)
    assert still_valid is not None
    assert still_valid.value == "shk_edited_token_0000"


def test_write_env_lines_atomic_0600_creation_and_no_tmp_leftover(tmp_path: Path) -> None:
    env_file = tmp_path / "secure" / ".env"
    local_file = tmp_path / "other" / ".env"

    if os.name == "posix":
        previous_umask = os.umask(0o000)
        try:
            put_secret("api_key", "shk_atomic_secret_1234", path=env_file)
        finally:
            os.umask(previous_umask)
        assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    else:
        put_secret("api_key", "shk_atomic_secret_1234", path=env_file)

    assert not list(env_file.parent.glob("*.tmp"))
    entry = get_secret("api_key", global_path=env_file, local_path=local_file)
    assert entry is not None
    assert entry.value == "shk_atomic_secret_1234"

    # edit_secret and delete_secret preserve 0o600 atomically with no leftover temp files
    edit_secret("api_key", "shk_atomic_secret_5678", path=env_file)
    if os.name == "posix":
        assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert not list(env_file.parent.glob("*.tmp"))
    edited = get_secret("api_key", global_path=env_file, local_path=local_file)
    assert edited is not None
    assert edited.value == "shk_atomic_secret_5678"

    delete_secret("api_key", path=env_file)
    if os.name == "posix":
        assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert not list(env_file.parent.glob("*.tmp"))
    assert get_secret("api_key", global_path=env_file, local_path=local_file) is None


def test_write_env_lines_cleans_up_temp_file_on_replace_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env_file = tmp_path / "secure" / ".env"
    local_file = tmp_path / "other" / ".env"
    put_secret("api_key", "shk_original_1111", path=env_file)

    def _fail_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr("spechatch.secrets.os.replace", _fail_replace)

    with pytest.raises(OSError, match="simulated replace failure"):
        edit_secret("api_key", "shk_updated_2222", path=env_file)

    # Original file remains intact and temp file was cleaned up
    assert not list(env_file.parent.glob("*.tmp"))
    entry = get_secret("api_key", global_path=env_file, local_path=local_file)
    assert entry is not None
    assert entry.value == "shk_original_1111"
