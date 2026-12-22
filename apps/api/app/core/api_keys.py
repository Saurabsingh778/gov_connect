"""Scoped Developer API Key generation, SHA-256 hashing, and scope validation."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Iterable

KEY_PREFIX_TAG = "gc_live_"

AVAILABLE_SCOPES: tuple[str, ...] = (
    "read:tenders",
    "read:projects",
    "read:directory",
    "read:exports",
    "read:intelligence",
    "write:watchlists",
    "write:scrapers",
    "write:webhooks",
    "admin:keys",
)

DEFAULT_DEVELOPER_SCOPES: list[str] = [
    "read:tenders",
    "read:projects",
    "read:directory",
    "read:exports",
]


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key tuple `(plaintext_key, key_prefix, sha256_hash)`.

    The plaintext key is returned only once at creation time and must never be
    persisted in the database; only `key_prefix` and `sha256_hash` are stored.
    """
    token = secrets.token_urlsafe(30)
    plaintext = f"{KEY_PREFIX_TAG}{token}"
    key_prefix = plaintext[:16]
    key_hash = hash_api_key(plaintext)
    return plaintext, key_prefix, key_hash


def hash_api_key(plaintext_key: str) -> str:
    """Compute a deterministic SHA-256 hex digest of an API key."""
    return hashlib.sha256(plaintext_key.strip().encode("utf-8")).hexdigest()


def verify_api_key_hash(plaintext_key: str, expected_hash: str) -> bool:
    """Constant-time verification of a plaintext API key against its stored SHA-256 hash."""
    if not plaintext_key or not expected_hash:
        return False
    actual = hash_api_key(plaintext_key)
    return hmac.compare_digest(actual, expected_hash)


def normalize_scopes(scopes: Iterable[str] | None) -> list[str]:
    """Validate and deduplicate requested API key scopes."""
    if not scopes:
        return list(DEFAULT_DEVELOPER_SCOPES)
    allowed = set(AVAILABLE_SCOPES)
    cleaned: list[str] = []
    for raw in scopes:
        s = str(raw).strip().lower()
        if s not in allowed:
            raise ValueError(f"Unsupported API key scope: {raw!r}. Allowed: {', '.join(AVAILABLE_SCOPES)}")
        if s not in cleaned:
            cleaned.append(s)
    return cleaned or list(DEFAULT_DEVELOPER_SCOPES)


def has_required_scope(granted_scopes: Iterable[str], required_scope: str) -> bool:
    """Return True if `required_scope` is present in `granted_scopes`."""
    return required_scope.strip().lower() in {str(s).strip().lower() for s in granted_scopes}
