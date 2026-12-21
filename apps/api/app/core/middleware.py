"""Production observability, security headers, and tiered sliding-window rate-limiting middleware."""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections import defaultdict, deque
from typing import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.api_keys import KEY_PREFIX_TAG, hash_api_key

logger = logging.getLogger("govconnect.api")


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


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Applies tiered per-IP or per-API-key rate limiting to `/api/*` endpoints."""

    EXEMPT_PATHS = {"/health", "/ready", "/docs", "/redoc", "/openapi.json"}

    def __init__(
        self,
        app,
        *,
        max_requests: int = 120,
        api_key_max_requests: int = 600,
        window_seconds: int = 60,
        enabled: bool = True,
    ) -> None:
        super().__init__(app)
        self.enabled = enabled
        self.api_key_max_requests = max(max_requests, api_key_max_requests)
        self.limiter = SlidingWindowRateLimiter(max_requests=max_requests, window_seconds=window_seconds)

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not self.enabled or request.url.path in self.EXEMPT_PATHS or request.method == "OPTIONS":
            return await call_next(request)

        api_key = request.headers.get("x-api-key", "").strip()
        if api_key.startswith(KEY_PREFIX_TAG) and len(api_key) >= 24:
            bucket_key = f"key:{hash_api_key(api_key)[:16]}"
            active_limit = self.api_key_max_requests
            tier = "api_key"
        else:
            forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            client_ip = forwarded or (request.client.host if request.client else "unknown")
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
