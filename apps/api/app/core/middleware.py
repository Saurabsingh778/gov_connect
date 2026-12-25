"""Production observability, security headers, and hardened sliding-window rate-limiting middleware."""

from __future__ import annotations

import hmac
import json
import logging
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.api_keys import hash_api_key

logger = logging.getLogger("govconnect.api")

# Result returned by a key verifier: (valid, bucket_id, custom_rate_limit_per_minute)
KeyVerifyResult = tuple[bool, str | None, int | None]
KeyVerifierFn = Callable[[str], Awaitable[KeyVerifyResult]]


class SlidingWindowRateLimiter:
    """In-memory per-key sliding-window rate limiter (zero external dependencies)."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, now: float | None = None, *, limit_override: int | None = None) -> tuple[bool, int, int]:
        """Return `(allowed, remaining, retry_after_seconds)`."""
        limit = max(1, limit_override if limit_override is not None else self.max_requests)
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            retry_after = max(1, int(self.window_seconds - (ts - bucket[0])) + 1)
            return False, 0, retry_after

        bucket.append(ts)
        remaining = max(0, limit - len(bucket))
        return True, remaining, 0


def resolve_client_ip(
    request: Request,
    *,
    trust_proxy_headers: bool = False,
    trusted_proxy_ips: set[str] | None = None,
) -> str:
    """Resolve the true client IP without allowing `X-Forwarded-For` spoofing.

    `X-Forwarded-For` is ignored unless `trust_proxy_headers` is True AND the direct
    TCP peer (`request.client.host`) is in `trusted_proxy_ips`. When trusted, we walk
    `X-Forwarded-For` right-to-left and pick the first non-trusted hop so a client
    cannot spoof the leftmost entry.
    """
    peer_ip = request.client.host if request.client and request.client.host else "unknown"
    if not trust_proxy_headers:
        return peer_ip

    trusted = trusted_proxy_ips or set()
    if trusted and peer_ip not in trusted:
        return peer_ip

    xff = request.headers.get("x-forwarded-for", "").strip()
    if not xff:
        return peer_ip

    hops = [h.strip() for h in xff.split(",") if h.strip()]
    for hop in reversed(hops):
        if hop not in trusted:
            return hop
    return peer_ip


async def _default_db_key_verifier(raw_key: str) -> KeyVerifyResult:
    """Verify an API key against `ADMIN_API_KEY` or the PostgreSQL `api_keys` table."""
    cleaned = raw_key.strip()
    if not cleaned:
        return False, None, None

    from app.core.config import settings

    admin_secret = settings.admin_api_key.strip()
    if admin_secret and hmac.compare_digest(cleaned, admin_secret):
        return True, "admin", settings.api_key_rate_limit_per_minute

    try:
        from sqlalchemy import select

        from app.db.models import ApiKey
        from app.db.session import AsyncSessionLocal

        key_hash = hash_api_key(cleaned)
        async with AsyncSessionLocal() as session:
            row = (
                await session.execute(select(ApiKey).where(ApiKey.key_hash == key_hash))
            ).scalar_one_or_none()
            if row is None or not row.is_active:
                return False, None, None
            if row.expires_at is not None:
                now = datetime.now(timezone.utc)
                exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
                if exp <= now:
                    return False, None, None
            return True, str(row.key_id), int(row.rate_limit_per_minute or settings.api_key_rate_limit_per_minute)
    except Exception as exc:
        logger.warning("API key verification fallback failure (treating as unverified): %s", exc)
        return False, None, None


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Applies hardened per-IP or verified-API-key rate limiting to `/api/*` endpoints.

    Hardening against bypasses:
      1. Ignores `X-Forwarded-For` unless `trust_proxy_headers=True` and the direct
         peer is in `trusted_proxy_ips`.
      2. Never grants elevated quota or separate buckets to unverified/forged `gc_live_`
         keys. Unverified keys are charged to the caller's `ip:<client_ip>` bucket and
         rejected with `401 Unauthorized` (or `429 Too Many Requests` once the IP bucket
         is exhausted).
    """

    EXEMPT_PATHS = {"/health", "/ready", "/docs", "/redoc", "/openapi.json"}

    def __init__(
        self,
        app,
        *,
        max_requests: int = 120,
        api_key_max_requests: int = 600,
        window_seconds: int = 60,
        enabled: bool = True,
        trust_proxy_headers: bool = False,
        trusted_proxy_ips: set[str] | None = None,
        key_verifier: KeyVerifierFn | None = None,
        key_cache_ttl_seconds: float = 30.0,
    ) -> None:
        super().__init__(app)
        self.enabled = enabled
        self.api_key_max_requests = max(max_requests, api_key_max_requests)
        self.trust_proxy_headers = trust_proxy_headers
        self.trusted_proxy_ips = set(trusted_proxy_ips or set())
        self.limiter = SlidingWindowRateLimiter(max_requests=max_requests, window_seconds=window_seconds)
        self._key_verifier = key_verifier or _default_db_key_verifier
        self._key_cache_ttl = max(0.0, key_cache_ttl_seconds)
        # Positive verification cache only: key_hash -> (expires_monotonic, bucket_id, rate_limit)
        self._verified_key_cache: dict[str, tuple[float, str, int]] = {}

    async def _verify_api_key_cached(self, raw_key: str) -> KeyVerifyResult:
        key_hash = hash_api_key(raw_key)
        now = time.monotonic()
        cached = self._verified_key_cache.get(key_hash)
        if cached and cached[0] > now:
            return True, cached[1], cached[2]

        valid, bucket_id, custom_limit = await self._key_verifier(raw_key)
        if valid and bucket_id:
            eff_limit = min(self.api_key_max_requests, max(1, custom_limit or self.api_key_max_requests))
            if self._key_cache_ttl > 0:
                self._verified_key_cache[key_hash] = (now + self._key_cache_ttl, bucket_id, eff_limit)
            return True, bucket_id, eff_limit

        self._verified_key_cache.pop(key_hash, None)
        return False, None, None

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not self.enabled or request.url.path in self.EXEMPT_PATHS or request.method == "OPTIONS":
            return await call_next(request)

        client_ip = resolve_client_ip(
            request,
            trust_proxy_headers=self.trust_proxy_headers,
            trusted_proxy_ips=self.trusted_proxy_ips,
        )

        raw_key = request.headers.get("x-api-key", "").strip()
        if not raw_key:
            auth_hdr = request.headers.get("authorization", "").strip()
            if auth_hdr.lower().startswith("bearer "):
                raw_key = auth_hdr[7:].strip()

        invalid_key_supplied = False
        if raw_key:
            valid, bucket_id, key_limit = await self._verify_api_key_cached(raw_key)
            if valid and bucket_id:
                bucket_key = f"key:{bucket_id}"
                active_limit = min(self.api_key_max_requests, key_limit or self.api_key_max_requests)
                tier = "api_key"
            else:
                # Forged or revoked key: charge against the strict public IP bucket
                invalid_key_supplied = True
                bucket_key = f"ip:{client_ip}"
                active_limit = self.limiter.max_requests
                tier = "public_ip"
        else:
            bucket_key = f"ip:{client_ip}"
            active_limit = self.limiter.max_requests
            tier = "public_ip"

        allowed, remaining, retry_after = self.limiter.check(bucket_key, limit_override=active_limit)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please retry shortly."},
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(active_limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Tier": tier,
                },
            )

        if invalid_key_supplied:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid, expired, or revoked API key."},
                headers={
                    "WWW-Authenticate": "ApiKey",
                    "X-RateLimit-Limit": str(active_limit),
                    "X-RateLimit-Remaining": str(remaining),
                    "X-RateLimit-Tier": tier,
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(active_limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Tier"] = tier
        return response


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Adds request IDs, timing headers, security headers, and structured JSON request logs."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
        response.headers["X-Content-Type-Options"] = "nosniff"
        is_inline_doc = request.url.path.startswith("/api/v1/documents/") and request.url.path.endswith("/raw")
        if is_inline_doc:
            from app.core.config import settings

            ancestors = " ".join(["'self'", *settings.cors_origins])
            response.headers["Content-Security-Policy"] = f"frame-ancestors {ancestors}"
        else:
            response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": elapsed_ms,
                }
            )
        )
        return response
