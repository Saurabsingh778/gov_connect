"""Smart Watchlist Filter Matcher & Alert Evaluation Engine (Tenders, Projects & Phase 9.2 Live Signals)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session
    from app.db.models import ScrapedSignal, Watchlist


def _to_decimal(val: Any) -> Decimal | None:
    if val in (None, ""):
        return None
    try:
        return Decimal(str(val))
    except InvalidOperation:
        return None


def _normalize_entity_type(raw: str | None) -> str:
    val = str(raw or "ALL").strip().upper()
    if val in ("SIGNAL", "LIVE_SIGNAL", "SCRAPED_SIGNALS"):
        return "SCRAPED_SIGNAL"
    if val in ("DEBARMENT", "DEBARMENTS", "DEBARMENT_ORDERS"):
        return "DEBARMENT_ORDER"
    if val in ("AWARD", "AWARDS", "CONTRACT_AWARDS"):
        return "CONTRACT_AWARD"
    if val in ("CONTRACTORS",):
        return "CONTRACTOR"
    if val in ("DISTRICT_WORK", "DISTRICT_WORKS", "PMGSY", "MPLADS"):
        return "DISTRICT_WORK"
    if val in ("CLEARANCE", "CLEARANCES", "PARIVESH", "ENV_CLEARANCE", "ENV_CLEARANCES"):
        return "ENV_CLEARANCE"
    if val in ("LAND_GAZETTE", "LAND_GAZETTES", "NHAI_LAND"):
        return "LAND_GAZETTE"
    if val in ("SOVEREIGN_YIELD", "SDL_YIELD", "BORROWING_YIELD", "RBI_YIELD"):
        return "SOVEREIGN_YIELD"
    return val or "ALL"


def signal_to_watchlist_record(sig: Any) -> dict[str, Any]:
    """Convert a `ScrapedSignal` ORM object or dict into a matcher-ready dictionary."""
    if isinstance(sig, dict):
        meta = dict(sig.get("raw_metadata_json") or {})
        return {
            "title": sig.get("title"),
            "title_en": meta.get("title_en") or sig.get("title_en"),
            "title_hi": meta.get("title_hi") or sig.get("title_hi"),
            "summary": sig.get("summary"),
            "ref_no": sig.get("external_id"),
            "sector": sig.get("signal_type"),
            "state": sig.get("state"),
            "status": sig.get("severity_or_tag"),
            "severity_or_tag": sig.get("severity_or_tag"),
            "scraper_code": sig.get("scraper_code"),
            "signal_type": sig.get("signal_type"),
            "ministry_or_agency": sig.get("ministry_or_agency"),
            "value_inr": sig.get("amount_inr"),
            "district": meta.get("district") or sig.get("district"),
            "is_stalled": bool(meta.get("is_stalled")) or str(sig.get("severity_or_tag") or "").upper() == "CLEARANCE_STALLED",
            "contractor_name": meta.get("contractor_name") or sig.get("contractor_name"),
            "is_debarred": bool(meta.get("is_active")) if sig.get("signal_type") == "DEBARMENT_ORDER" else bool(sig.get("is_debarred")),
            "spread_over_gsec_bps": meta.get("spread_over_gsec_bps") if meta.get("spread_over_gsec_bps") is not None else sig.get("spread_over_gsec_bps"),
            "cut_off_yield_pct": meta.get("cut_off_yield_pct") if meta.get("cut_off_yield_pct") is not None else sig.get("cut_off_yield_pct"),
        }

    meta = dict(getattr(sig, "raw_metadata_json", None) or {})
    return {
        "title": getattr(sig, "title", None),
        "title_en": meta.get("title_en"),
        "title_hi": meta.get("title_hi"),
        "summary": getattr(sig, "summary", None),
        "ref_no": getattr(sig, "external_id", None),
        "sector": getattr(sig, "signal_type", None),
        "state": getattr(sig, "state", None),
        "status": getattr(sig, "severity_or_tag", None),
        "severity_or_tag": getattr(sig, "severity_or_tag", None),
        "scraper_code": getattr(sig, "scraper_code", None),
        "signal_type": getattr(sig, "signal_type", None),
        "ministry_or_agency": getattr(sig, "ministry_or_agency", None),
        "value_inr": getattr(sig, "amount_inr", None),
        "district": meta.get("district"),
        "is_stalled": bool(meta.get("is_stalled")) or str(getattr(sig, "severity_or_tag", "") or "").upper() == "CLEARANCE_STALLED",
        "contractor_name": meta.get("contractor_name"),
        "is_debarred": bool(meta.get("is_active")) if getattr(sig, "signal_type", None) == "DEBARMENT_ORDER" else False,
        "spread_over_gsec_bps": meta.get("spread_over_gsec_bps"),
        "cut_off_yield_pct": meta.get("cut_off_yield_pct"),
    }


def match_record_to_filter(
    record: dict[str, Any],
    entity_type: str,
    filter_query: dict[str, Any],
) -> tuple[bool, str]:
    """Evaluate whether a tender, project, or live scraped signal satisfies `filter_query_json`.

    Supported filter keys:
      - `entity_type`: `"ALL"` | `"TENDER"` | `"PROJECT"` | `"SCRAPED_SIGNAL"`
      - `q` / `keywords`: space- or comma-separated keywords (matches title/ref/sector/summary/ministry/portal)
      - `state`: case-insensitive state match
      - `sector`: case-insensitive substring match (projects & signals)
      - `status`: case-insensitive exact status/severity match
      - `scraper_code`: optional Phase 9.2 portal filter (e.g. `pib_press_releases`, `cag_audit_reports`)
      - `severity` / `severity_or_tag`: optional signal tag filter (e.g. `AUDIT_RED_FLAG`, `CABINET_DECISION`)
      - `ministry` / `ministry_or_agency`: optional agency substring filter
      - `min_value_inr` / `max_value_inr`: numeric INR bounds
    """
    norm_entity = _normalize_entity_type(entity_type)
    target_type = _normalize_entity_type(filter_query.get("entity_type"))
    if target_type not in ("", "ALL") and target_type != norm_entity:
        return False, ""

    reasons: list[str] = []

    req_scraper = str(filter_query.get("scraper_code") or "").strip().lower()
    if req_scraper and req_scraper != "all":
        rec_scraper = str(record.get("scraper_code") or "").strip().lower()
        if rec_scraper != req_scraper:
            return False, ""
        reasons.append(f"Portal={rec_scraper}")

    req_severity = str(filter_query.get("severity") or filter_query.get("severity_or_tag") or "").strip().upper()
    if req_severity and req_severity != "ALL":
        rec_sev = str(record.get("severity_or_tag") or record.get("status") or "").strip().upper()
        if rec_sev != req_severity:
            return False, ""
        reasons.append(f"Tag={rec_sev}")

    req_ministry = str(filter_query.get("ministry") or filter_query.get("ministry_or_agency") or "").strip()
    if req_ministry:
        rec_min = str(record.get("ministry_or_agency") or "").strip()
        if req_ministry.lower() not in rec_min.lower():
            return False, ""
        reasons.append(f"Agency={rec_min}")

    req_state = str(filter_query.get("state") or "").strip()
    if req_state:
        rec_state = str(record.get("state") or "").strip()
        if rec_state.lower() != req_state.lower():
            return False, ""
        reasons.append(f"State={rec_state}")

    req_sector = str(filter_query.get("sector") or "").strip()
    if req_sector:
        if norm_entity == "SCRAPED_SIGNAL":
            sector_haystack = " ".join(
                str(record.get(k) or "")
                for k in ("sector", "signal_type", "severity_or_tag", "scraper_code", "ministry_or_agency", "title", "title_en", "summary")
            ).lower()
            if req_sector.lower() not in sector_haystack:
                return False, ""
            reasons.append(f"Topic={req_sector}")
        else:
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

    if filter_query.get("debarred_only") is True:
        is_deb = bool(record.get("is_debarred")) or str(record.get("severity_or_tag") or "").upper() == "DEBARMENT_RED_FLAG"
        if not is_deb:
            return False, ""
        reasons.append("DebarmentRedFlag")

    req_district = str(filter_query.get("district") or "").strip()
    if req_district:
        rec_dist = str(record.get("district") or "").strip()
        if req_district.lower() not in rec_dist.lower():
            return False, ""
        reasons.append(f"District={rec_dist}")

    if filter_query.get("stalled_clearances_only") is True:
        is_st = bool(record.get("is_stalled")) or str(record.get("severity_or_tag") or "").upper() == "CLEARANCE_STALLED"
        if not is_st:
            return False, ""
        reasons.append("ClearanceStalled")

    min_spread = filter_query.get("min_spread_bps")
    if min_spread is not None and str(min_spread).strip() != "":
        try:
            min_spread_f = float(min_spread)
            rec_spread = record.get("spread_over_gsec_bps")
            if rec_spread is None or float(rec_spread) < min_spread_f:
                return False, ""
            reasons.append(f"Spread>={min_spread_f:.0f}bps")
        except (TypeError, ValueError):
            return False, ""


    req_contractor = str(filter_query.get("contractor_name") or "").strip()
    if req_contractor:
        rec_contractor = str(record.get("contractor_name") or record.get("title") or "").strip()
        if req_contractor.lower() not in rec_contractor.lower():
            return False, ""
        reasons.append(f"Contractor={req_contractor}")

    raw_kw = str(filter_query.get("q") or filter_query.get("keywords") or "").strip()
    if raw_kw:
        haystack = " ".join(
            str(record.get(k) or "")
            for k in (
                "title",
                "title_en",
                "title_hi",
                "summary",
                "ref_no",
                "sector",
                "state",
                "district",
                "ministry_or_agency",
                "scraper_code",
                "severity_or_tag",
                "contractor_name",
            )
        ).lower()
        terms = [t.strip().lower() for t in raw_kw.replace(",", " ").split() if t.strip()]
        if not terms or not any(t in haystack for t in terms):
            return False, ""
        matched_terms = [t for t in terms if t in haystack]
        reasons.append(f"Keywords={', '.join(matched_terms[:3])}")

    if not reasons:
        reasons.append(f"Matches {norm_entity.lower().replace('_', ' ')} feed")

    return True, " · ".join(reasons)


def evaluate_watchlist(session: Session, watchlist: Watchlist) -> int:
    """Evaluate a single `Watchlist` against live `tenders`, `projects`, and `scraped_signals`."""
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from app.db.models import Project, ScrapedSignal, Tender, WatchlistAlert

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

    signals = session.execute(select(ScrapedSignal)).scalars().all()
    for sig in signals:
        ok, reason = match_record_to_filter(signal_to_watchlist_record(sig), "SCRAPED_SIGNAL", fq)
        if ok:
            display_title = str((sig.raw_metadata_json or {}).get("title_en") or sig.title)
            res = session.execute(
                pg_insert(WatchlistAlert)
                .values(
                    alert_id=uuid.uuid4(),
                    watchlist_id=watchlist.watchlist_id,
                    entity_type="SCRAPED_SIGNAL",
                    entity_id=sig.signal_id,
                    entity_title=display_title,
                    match_reason=reason,
                    is_read=False,
                )
                .on_conflict_do_nothing(constraint="uq_watchlist_alerts_match")
            )
            created += int(bool(res.rowcount))

    watchlist.last_notified_at = datetime.now(timezone.utc)
    return created


def evaluate_signals_against_watchlists(
    session: Session,
    signals: list[ScrapedSignal] | None = None,
) -> dict[str, int]:
    """Evaluate newly scraped Wave 7 signals against all saved Phase 5 Watchlists.

    Called automatically at the end of `persist_scraped_batch()` so live scraped
    signals immediately generate deduplicated `watchlist_alerts`.
    """
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from app.db.models import ScrapedSignal, Watchlist, WatchlistAlert

    watchlists = session.execute(select(Watchlist)).scalars().all()
    if not watchlists:
        return {"watchlists_evaluated": 0, "signals_checked": 0, "new_alerts_created": 0}

    target_signals = signals if signals is not None else list(session.execute(select(ScrapedSignal)).scalars().all())
    if not target_signals:
        return {"watchlists_evaluated": len(watchlists), "signals_checked": 0, "new_alerts_created": 0}

    now = datetime.now(timezone.utc)
    total_created = 0

    for wl in watchlists:
        fq = wl.filter_query_json or {}
        wl_created = 0
        for sig in target_signals:
            ok, reason = match_record_to_filter(signal_to_watchlist_record(sig), "SCRAPED_SIGNAL", fq)
            if not ok:
                continue
            display_title = str((sig.raw_metadata_json or {}).get("title_en") or sig.title)
            res = session.execute(
                pg_insert(WatchlistAlert)
                .values(
                    alert_id=uuid.uuid4(),
                    watchlist_id=wl.watchlist_id,
                    entity_type="SCRAPED_SIGNAL",
                    entity_id=sig.signal_id,
                    entity_title=display_title,
                    match_reason=reason,
                    is_read=False,
                )
                .on_conflict_do_nothing(constraint="uq_watchlist_alerts_match")
            )
            if res.rowcount:
                wl_created += 1
                total_created += 1
        if wl_created > 0:
            wl.last_notified_at = now

    session.commit()
    return {
        "watchlists_evaluated": len(watchlists),
        "signals_checked": len(target_signals),
        "new_alerts_created": total_created,
    }


def evaluate_all_watchlists(session: Session) -> dict[str, int]:
    """Evaluate all saved watchlists across tenders, projects, and live scraped signals."""
    from sqlalchemy import select
    from app.db.models import Watchlist

    watchlists = session.execute(select(Watchlist)).scalars().all()
    total_alerts = 0
    for wl in watchlists:
        total_alerts += evaluate_watchlist(session, wl)
    session.commit()
    return {"watchlists_evaluated": len(watchlists), "new_alerts_created": total_alerts}
