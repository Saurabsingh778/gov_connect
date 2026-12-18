"""CLI entrypoint for Phase 5: Build Hybrid Search Index & Evaluate Smart Watchlists."""

from __future__ import annotations

from services.connectors.db_utils import SessionLocal
from services.intelligence.indexer import index_all_search_chunks
from services.intelligence.watchlist_engine import evaluate_all_watchlists


def main() -> None:
    with SessionLocal() as session:
        index_stats = index_all_search_chunks(session)
        alert_stats = evaluate_all_watchlists(session)
    print(f"[phase5:search-index] {index_stats}")
    print(f"[phase5:watchlists]   {alert_stats}")


if __name__ == "__main__":
    main()
