"""CLI entrypoint for Phase 2: Entity Graph Construction & Corrigendum Diff Computation."""

from __future__ import annotations

from app.core.config import settings
from services.connectors.db_utils import SessionLocal
from services.diff_engine.entity_graph import build_entity_graph_and_diffs

CACHE_KEYS_TO_INVALIDATE = (
    "govconnect:v1:geo_summary:state",
    "govconnect:v1:geo_summary:district",
    "govconnect:v1:system_sources",
)


def _invalidate_api_caches() -> int:
    """Fail-open invalidation of Redis summary caches after graph/geo updates."""
    try:
        import redis

        client = redis.from_url(settings.redis_url, socket_connect_timeout=1.5, socket_timeout=1.5)
        deleted = client.delete(*CACHE_KEYS_TO_INVALIDATE)
        return int(deleted or 0)
    except Exception:
        return 0


def main() -> None:
    with SessionLocal() as session:
        stats = build_entity_graph_and_diffs(session)
    cleared = _invalidate_api_caches()
    print(f"[phase2:entity-graph-and-diffs] {stats} (redis_keys_cleared={cleared})")


if __name__ == "__main__":
    main()
