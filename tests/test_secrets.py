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
