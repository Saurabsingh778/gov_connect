"""FastAPI API Key Authentication & Scope Enforcement Dependencies.

Every mutating or sensitive endpoint (key management, watchlists, scrapers, webhooks)
requires a verified API key with the required scope (or the configured `ADMIN_API_KEY`).
"""

from __future__ import annotations

import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_keys import AVAILABLE_SCOPES, has_required_scope, hash_api_key
from app.core.config import settings
from app.db.models import ApiKey
from app.db.session import get_db


@dataclass(frozen=True)
class AuthPrincipal:
    key_id: uuid.UUID | None
    key_prefix: str
    scopes: frozenset[str]
    is_admin: bool
    rate_limit_per_minute: int


def extract_raw_api_key(request: Request) -> str | None:
    """Extract an API key from `X-API-Key` or `Authorization: Bearer <key>`."""
    header_key = request.headers.get("x-api-key", "").strip()
    if header_key:
        return header_key
    auth = request.headers.get("authorization", "").strip()
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        if token:
            return token
    return None


async def authenticate_api_key(
    raw_key: str,
    db: AsyncSession,
) -> AuthPrincipal | None:
    """Verify a plaintext API key against `ADMIN_API_KEY` or the `api_keys` table."""
    cleaned = raw_key.strip()
    if not cleaned:
        return None

    admin_secret = settings.admin_api_key.strip()
    if admin_secret and hmac.compare_digest(cleaned, admin_secret):
        return AuthPrincipal(
            key_id=None,
            key_prefix="admin",
            scopes=frozenset(AVAILABLE_SCOPES),
            is_admin=True,
            rate_limit_per_minute=settings.api_key_rate_limit_per_minute,
        )

    key_hash = hash_api_key(cleaned)
    row = (
        await db.execute(select(ApiKey).where(ApiKey.key_hash == key_hash))
    ).scalar_one_or_none()
    if row is None or not row.is_active:
        return None

    now = datetime.now(timezone.utc)
    if row.expires_at is not None:
        exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
        if exp <= now:
            return None

    # Best-effort last_used_at audit stamp
    try:
        row.last_used_at = now
        await db.commit()
    except Exception:
        await db.rollback()

    scopes = frozenset(str(s).strip().lower() for s in (row.scopes_json or []))
    return AuthPrincipal(
        key_id=row.key_id,
        key_prefix=row.key_prefix,
        scopes=scopes,
        is_admin=("admin:keys" in scopes),
        rate_limit_per_minute=max(1, int(row.rate_limit_per_minute or settings.api_key_rate_limit_per_minute)),
    )


def require_scope(*required_scopes: str) -> Callable[..., object]:
    """FastAPI dependency requiring a valid API key that holds all `required_scopes`."""

    async def _dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
    ) -> AuthPrincipal:
        raw_key = extract_raw_api_key(request)
        if not raw_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing API key. Provide a valid key via the X-API-Key header.",
                headers={"WWW-Authenticate": "ApiKey"},
            )

        principal = await authenticate_api_key(raw_key, db)
        if principal is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid, expired, or revoked API key.",
                headers={"WWW-Authenticate": "ApiKey"},
            )

        if not principal.is_admin:
            for scope in required_scopes:
                if not has_required_scope(principal.scopes, scope):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"API key lacks required scope '{scope}'.",
                    )

        return principal

    return _dependency


require_admin_key = require_scope("admin:keys")


def enforce_optional_key_scope(required_scope: str) -> Callable[..., object]:
    """For public read/export endpoints: allow unauthenticated public reads,
    but if an API key IS supplied, validate it and verify `required_scope`."""

    async def _dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
    ) -> AuthPrincipal | None:
        raw_key = extract_raw_api_key(request)
        if not raw_key:
            return None

        principal = await authenticate_api_key(raw_key, db)
        if principal is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid, expired, or revoked API key.",
                headers={"WWW-Authenticate": "ApiKey"},
            )

        if not principal.is_admin and not has_required_scope(principal.scopes, required_scope):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"API key lacks required scope '{required_scope}'.",
            )
        return principal

    return _dependency
