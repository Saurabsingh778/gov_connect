import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.router import api_v1_router
from app.core.cache import _get_redis
from app.core.config import settings
from app.core.middleware import ObservabilityMiddleware, RateLimitMiddleware
from app.db.session import get_db

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "GovConnect Public Data Intelligence Platform API "
        "(v2.0: Open Ecosystem, Scoped Developer API Keys, CSV/GeoJSON Exports, "
        "Connector SDK, Outbound Webhooks, Hybrid Semantic Search, Grounded Q&A, "
        "Corrigendum Diffs & Entity Graph)"
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
app.add_middleware(
    RateLimitMiddleware,
    max_requests=settings.rate_limit_per_minute,
    api_key_max_requests=settings.api_key_rate_limit_per_minute,
    window_seconds=60,
    enabled=settings.rate_limit_enabled,
    trust_proxy_headers=settings.trust_proxy_headers,
    trusted_proxy_ips=settings.trusted_proxy_ip_set,
)
app.add_middleware(ObservabilityMiddleware)

app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    """Fast liveness probe for container orchestrators and frontend status badge."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "env": settings.app_env,
        "version": settings.app_version,
    }


@app.get("/ready", tags=["system"])
async def readiness_check(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Readiness probe verifying PostgreSQL connectivity and optional Redis availability."""
    db_status = "ok"
    redis_status = "degraded"

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    redis_client = _get_redis()
    if redis_client is not None:
        try:
            pong = await redis_client.ping()
            if pong:
                redis_status = "ok"
        except Exception:
            redis_status = "degraded"

    http_status = 200 if db_status == "ok" else 503
    return JSONResponse(
        status_code=http_status,
        content={
            "status": "ready" if db_status == "ok" else "unready",
            "database": db_status,
            "redis": redis_status,
            "version": settings.app_version,
        },
    )
