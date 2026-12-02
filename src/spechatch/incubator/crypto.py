"""Cryptographic utilities: Argon2id password hashing and SHA-256 API keys."""

from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=19456,
    parallelism=1,
)

API_KEY_PREFIX = "shk_"


def hash_password(password: str) -> str:
    """Hash a password using Argon2id with OWASP-aligned parameters."""
    return _HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify candidate password against an Argon2id hash."""
    try:
        return _HASHER.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def hash_secret(value: str) -> str:
    """Compute SHA-256 hex digest of a sensitive API key or token."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def secrets_match(stored_hash: str, candidate_hash: str) -> bool:
    """Constant-time comparison between two hex digests."""
    return hmac.compare_digest(stored_hash, candidate_hash)


def new_id(prefix: str) -> str:
    """Generate a prefixed random identifier (e.g. usr_..., prj_..., key_..., evt_...)."""
    return f"{prefix}_{secrets.token_hex(8)}"


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new `shk_*` API key.

    Returns `(plaintext_key, key_prefix, key_hash)`.
    """
    raw = f"{API_KEY_PREFIX}{secrets.token_urlsafe(32)}"
    return raw, raw[:12], hash_secret(raw)
