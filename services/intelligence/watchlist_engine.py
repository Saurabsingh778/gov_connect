"""Smart Watchlist Filter Matcher & Alert Evaluation Engine."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import Project, Tender, Watchlist, WatchlistAlert


def _to_decimal(val: Any) -> Decimal | None:
    if val in (None, ""):
        return None
    try:
        return Decimal(str(val))
    except InvalidOperation:
        return None


def match_record_to_filter(
    record: dict[str, Any],
    entity_type: str,
    filter_query: dict[str, Any],
) -> tuple[bool, str]:
    """Evaluate whether a tender or project dictionary satisfies a watchlist `filter_query_json`.

    Supported filter keys:
      - `entity_type`: `"ALL"` | `"TENDER"` | `"PROJECT"`
      - `q` / `keywords`: space- or comma-separated keywords (matches title/ref/sector)
      - `state`: case-insensitive state match
      - `sector`: case-insensitive substring match (projects)
      - `status`: case-insensitive exact status match
      - `min_value_inr` / `max_value_inr`: numeric INR bounds
    """
    target_type = str(filter_query.get("entity_type") or "ALL").strip().upper()
    if target_type not in ("", "ALL") and target_type != entity_type.upper():
        return False, ""

    reasons: list[str] = []

    req_state = str(filter_query.get("state") or "").strip()
    if req_state:
        rec_state = str(record.get("state") or "").strip()
        if rec_state.lower() != req_state.lower():
            return False, ""
        reasons.append(f"State={rec_state}")

    req_sector = str(filter_query.get("sector") or "").strip()
    if req_sector:
        rec_sector = str(record.get("sector") or "").strip()
        if req_sector.lower() not in rec_sector.lower():
            return False, ""
        reasons.append(f"Sector={rec_sector}")

    req_status = str(filter_query.get("status") or "").strip()
    if req_status:
        rec_status = str(record.get("status") or "").strip()
        if rec_status.upper() != req_status.upper():
            return False, ""
        reasons.append(f"Status={rec_status}")

    min_val = _to_decimal(filter_query.get("min_value_inr"))
    max_val = _to_decimal(filter_query.get("max_value_inr"))
    rec_val = _to_decimal(record.get("value_inr"))
    if min_val is not None:
        if rec_val is None or rec_val < min_val:
            return False, ""
        reasons.append(f"Value>=₹{min_val:,.0f}")
    if max_val is not None:
        if rec_val is None or rec_val > max_val:
            return False, ""
        reasons.append(f"Value<=₹{max_val:,.0f}")

    raw_kw = str(filter_query.get("q") or filter_query.get("keywords") or "").strip()
    if raw_kw:
        haystack = " ".join(
            str(record.get(k) or "") for k in ("title", "ref_no", "sector", "state", "district")
        ).lower()
        terms = [t.strip().lower() for t in raw_kw.replace(",", " ").split() if t.strip()]
        if not terms or not any(t in haystack for t in terms):
            return False, ""
        matched_terms = [t for t in terms if t in haystack]
        reasons.append(f"Keywords={', '.join(matched_terms[:3])}")

    if not reasons:
        reasons.append(f"Matches {entity_type.lower()} feed")

    return True, " · ".join(reasons)


def evaluate_watchlist(session: Session, watchlist: Watchlist) -> int:
    """Evaluate a single `Watchlist` against live `tenders` and `projects`, inserting deduplicated alerts."""
    fq = watchlist.filter_query_json or {}
    created = 0

    tenders = session.execute(select(Tender)).scalars().all()
    for t in tenders:
        ok, reason = match_record_to_filter(
            {
                "title": t.title,
                "ref_no": t.official_ref_no,
                "state": t.state,
                "district": t.district,
                "status": t.status,
                "value_inr": t.estimated_value_inr,
            },
            "TENDER",
            fq,
        )
        if ok:
            res = session.execute(
                pg_insert(WatchlistAlert)
                .values(
                    alert_id=uuid.uuid4(),
                    watchlist_id=watchlist.watchlist_id,
                    entity_type="TENDER",
                    entity_id=t.tender_id,
                    entity_title=t.title,
                    match_reason=reason,
                    is_read=False,
                )
                .on_conflict_do_nothing(constraint="uq_watchlist_alerts_match")
            )
            created += int(bool(res.rowcount))

    projects = session.execute(select(Project)).scalars().all()
    for p in projects:
        ok, reason = match_record_to_filter(
            {
                "title": p.name,
                "ref_no": p.official_project_code,
                "sector": p.sector,
                "state": p.state,
                "district": p.district,
                "status": p.status,
                "value_inr": p.sanctioned_budget_inr,
            },
            "PROJECT",
            fq,
        )
        if ok:
            res = session.execute(
                pg_insert(WatchlistAlert)
                .values(
                    alert_id=uuid.uuid4(),
                    watchlist_id=watchlist.watchlist_id,
                    entity_type="PROJECT",
                    entity_id=p.project_id,
                    entity_title=p.name,
                    match_reason=reason,
                    is_read=False,
                )
                .on_conflict_do_nothing(constraint="uq_watchlist_alerts_match")
            )
            created += int(bool(res.rowcount))

    watchlist.last_notified_at = datetime.now(timezone.utc)
    return created


def evaluate_all_watchlists(session: Session) -> dict[str, int]:
    """Evaluate all saved watchlists and persist newly matched alerts."""
    watchlists = session.execute(select(Watchlist)).scalars().all()
    total_alerts = 0
    for wl in watchlists:
        total_alerts += evaluate_watchlist(session, wl)
    session.commit()
    return {"watchlists_evaluated": len(watchlists), "new_alerts_created": total_alerts}
