"""GovConnect Phase 5 API Routes: Hybrid Semantic Search, Grounded Q&A, Smart Watchlists, Analytics & Issue Reports."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_get_json, cache_set_json
from app.db.models import (
    Department,
    IssueReport,
    Project,
    ScrapedSignal,
    SearchChunk,
    Tender,
    Watchlist,
    WatchlistAlert,
)
from app.core.auth import AuthPrincipal, require_scope
from app.db.session import get_db
from app.schemas.intelligence import (
    AnalyticsBucket,
    AnalyticsOverviewResponse,
    IssueReportCreate,
    IssueReportOut,
    QACitation,
    QARequest,
    QAResponse,
    SemanticSearchHit,
    SemanticSearchResponse,
    UnreadAlertsCountResponse,
    WatchlistAlertOut,
    WatchlistCreate,
    WatchlistEvaluateResponse,
    WatchlistOut,
)
from services.intelligence.embeddings import embed_text, hybrid_score
from services.intelligence.rag_qa import synthesize_grounded_answer
from services.intelligence.watchlist_engine import match_record_to_filter, signal_to_watchlist_record

intelligence_router = APIRouter()


async def _rank_search_chunks(
    db: AsyncSession,
    query: str,
    *,
    entity_type: str | None = None,
    state: str | None = None,
    limit: int = 12,
) -> tuple[int, list[dict[str, Any]]]:
    """Score indexed `search_chunks` with semantic + lexical hybrid ranking."""
    total_indexed = int((await db.execute(select(func.count(SearchChunk.chunk_id)))).scalar_one() or 0)
    if total_indexed == 0:
        return 0, []

    stmt = select(SearchChunk)
    if entity_type and entity_type.strip().upper() not in ("", "ALL"):
        stmt = stmt.where(SearchChunk.entity_type == entity_type.strip().upper())

    chunks = (await db.execute(stmt)).scalars().all()
    q_vec = embed_text(query)
    req_state = state.strip().lower() if state else ""

    scored: list[dict[str, Any]] = []
    for ch in chunks:
        meta = ch.metadata_json or {}
        if req_state:
            rec_state = str(meta.get("state") or meta.get("jurisdiction") or "").strip().lower()
            if rec_state != req_state:
                continue

        hyb, sem, lex = hybrid_score(query, q_vec, ch.title, ch.content, ch.embedding_json or [])
        if hyb <= 0.0:
            continue

        snippet = ch.content if len(ch.content) <= 280 else ch.content[:277].rstrip() + "..."
        scored.append(
            {
                "chunk_id": ch.chunk_id,
                "entity_type": ch.entity_type,
                "entity_id": ch.entity_id,
                "title": ch.title,
                "snippet": snippet,
                "semantic_score": sem,
                "lexical_score": lex,
                "hybrid_score": hyb,
                "metadata": meta,
            }
        )

    scored.sort(key=lambda item: (item["hybrid_score"], item["lexical_score"]), reverse=True)
    return total_indexed, scored[:limit]


async def _evaluate_watchlist_async(db: AsyncSession, watchlist: Watchlist) -> int:
    """Async evaluation of a single Watchlist against live tenders and projects."""
    fq = watchlist.filter_query_json or {}
    created = 0

    tenders = (await db.execute(select(Tender))).scalars().all()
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
            res = await db.execute(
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

    projects = (await db.execute(select(Project))).scalars().all()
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
            res = await db.execute(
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

    signals = (await db.execute(select(ScrapedSignal))).scalars().all()
    for sig in signals:
        ok, reason = match_record_to_filter(signal_to_watchlist_record(sig), "SCRAPED_SIGNAL", fq)
        if ok:
            display_title = str((sig.raw_metadata_json or {}).get("title_en") or sig.title)
            res = await db.execute(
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
    await db.commit()
    return created


async def _watchlist_alert_counts(db: AsyncSession, watchlist_id: uuid.UUID) -> tuple[int, int]:
    row = (
        await db.execute(
            select(
                func.count(WatchlistAlert.alert_id),
                func.coalesce(
                    func.sum(case((WatchlistAlert.is_read.is_(False), 1), else_=0)),
                    0,
                ),
            ).where(WatchlistAlert.watchlist_id == watchlist_id)
        )
    ).one()
    return int(row[0] or 0), int(row[1] or 0)


# ---------------------------------------------------------------------------
# Hybrid Semantic Search & Citation-Enforced Q&A
# ---------------------------------------------------------------------------


@intelligence_router.get("/search/semantic", response_model=SemanticSearchResponse, tags=["intelligence"])
async def semantic_search(
    q: str = Query(..., min_length=2, max_length=400, description="Natural-language search query"),
    entity_type: str | None = Query(default=None, description="Optional filter: TENDER, PROJECT, or OFFICIAL"),
    state: str | None = Query(default=None, description="Optional Indian state filter"),
    limit: int = Query(default=12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> SemanticSearchResponse:
    total_indexed, hits = await _rank_search_chunks(
        db,
        q,
        entity_type=entity_type,
        state=state,
        limit=limit,
    )
    return SemanticSearchResponse(
        query=q,
        total_indexed=total_indexed,
        hits=[SemanticSearchHit(**h) for h in hits],
    )


@intelligence_router.post("/qa", response_model=QAResponse, tags=["intelligence"])
async def grounded_qa(
    payload: QARequest,
    db: AsyncSession = Depends(get_db),
) -> QAResponse:
    _, hits = await _rank_search_chunks(
        db,
        payload.question,
        entity_type=payload.entity_type,
        state=payload.state,
        limit=payload.top_k,
    )
    synthesized = synthesize_grounded_answer(payload.question, hits)
    return QAResponse(
        question=synthesized["question"],
        grounded=synthesized["grounded"],
        answer=synthesized["answer"],
        citations=[QACitation(**c) for c in synthesized["citations"]],
    )


# ---------------------------------------------------------------------------
# Smart Watchlists & Alerts
# ---------------------------------------------------------------------------


@intelligence_router.get("/watchlists", response_model=list[WatchlistOut], tags=["watchlists"])
async def list_watchlists(
    user_ref: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[WatchlistOut]:
    stmt = select(Watchlist).order_by(Watchlist.created_at.desc())
    if user_ref:
        stmt = stmt.where(Watchlist.user_id == user_ref.strip())
    watchlists = (await db.execute(stmt)).scalars().all()

    counts_rows = (
        await db.execute(
            select(
                WatchlistAlert.watchlist_id,
                func.count(WatchlistAlert.alert_id),
                func.coalesce(
                    func.sum(case((WatchlistAlert.is_read.is_(False), 1), else_=0)),
                    0,
                ),
            ).group_by(WatchlistAlert.watchlist_id)
        )
    ).all()
    counts_map = {r[0]: (int(r[1] or 0), int(r[2] or 0)) for r in counts_rows}

    out: list[WatchlistOut] = []
    for wl in watchlists:
        total, unread = counts_map.get(wl.watchlist_id, (0, 0))
        out.append(
            WatchlistOut(
                watchlist_id=wl.watchlist_id,
                user_ref=wl.user_id,
                name=wl.name,
                filter_query_json=wl.filter_query_json or {},
                alert_channel=wl.alert_channel,
                last_notified_at=wl.last_notified_at,
                created_at=wl.created_at,
                total_alerts=total,
                unread_alerts=unread,
            )
        )
    return out


@intelligence_router.post("/watchlists", response_model=WatchlistOut, status_code=201, tags=["watchlists"])
async def create_watchlist(
    payload: WatchlistCreate,
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_scope("write:watchlists")),
) -> WatchlistOut:
    wl = Watchlist(
        watchlist_id=uuid.uuid4(),
        user_id=payload.user_ref.strip(),
        name=payload.name.strip(),
        filter_query_json=payload.filter_query_json or {},
        alert_channel=payload.alert_channel,
    )
    db.add(wl)
    await db.commit()
    await db.refresh(wl)

    await _evaluate_watchlist_async(db, wl)
    await db.refresh(wl)
    total, unread = await _watchlist_alert_counts(db, wl.watchlist_id)

    return WatchlistOut(
        watchlist_id=wl.watchlist_id,
        user_ref=wl.user_id,
        name=wl.name,
        filter_query_json=wl.filter_query_json or {},
        alert_channel=wl.alert_channel,
        last_notified_at=wl.last_notified_at,
        created_at=wl.created_at,
        total_alerts=total,
        unread_alerts=unread,
    )


@intelligence_router.delete("/watchlists/{watchlist_id}", tags=["watchlists"])
async def delete_watchlist(
    watchlist_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_scope("write:watchlists")),
) -> dict[str, Any]:
    wl = (await db.execute(select(Watchlist).where(Watchlist.watchlist_id == watchlist_id))).scalar_one_or_none()
    if wl is None:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    await db.delete(wl)
    await db.commit()
    return {"deleted": True, "watchlist_id": str(watchlist_id)}


@intelligence_router.post(
    "/watchlists/{watchlist_id}/evaluate",
    response_model=WatchlistEvaluateResponse,
    tags=["watchlists"],
)
async def evaluate_single_watchlist(
    watchlist_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_scope("write:watchlists")),
) -> WatchlistEvaluateResponse:
    wl = (await db.execute(select(Watchlist).where(Watchlist.watchlist_id == watchlist_id))).scalar_one_or_none()
    if wl is None:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    new_created = await _evaluate_watchlist_async(db, wl)
    total, unread = await _watchlist_alert_counts(db, watchlist_id)
    return WatchlistEvaluateResponse(
        watchlist_id=watchlist_id,
        new_alerts_created=new_created,
        total_alerts=total,
        unread_alerts=unread,
    )


@intelligence_router.get(
    "/watchlists/{watchlist_id}/alerts",
    response_model=list[WatchlistAlertOut],
    tags=["watchlists"],
)
async def list_watchlist_alerts(
    watchlist_id: uuid.UUID,
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[WatchlistAlertOut]:
    wl = (await db.execute(select(Watchlist).where(Watchlist.watchlist_id == watchlist_id))).scalar_one_or_none()
    if wl is None:
        raise HTTPException(status_code=404, detail="Watchlist not found")

    stmt = (
        select(WatchlistAlert)
        .where(WatchlistAlert.watchlist_id == watchlist_id)
        .order_by(WatchlistAlert.is_read.asc(), WatchlistAlert.created_at.desc())
        .limit(limit)
    )
    if unread_only:
        stmt = stmt.where(WatchlistAlert.is_read.is_(False))

    alerts = (await db.execute(stmt)).scalars().all()
    return [WatchlistAlertOut.model_validate(a) for a in alerts]


@intelligence_router.get("/alerts/unread-count", response_model=UnreadAlertsCountResponse, tags=["watchlists"])
async def get_unread_alerts_count(
    user_ref: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> UnreadAlertsCountResponse:
    """Return total & unread watchlist alert counts (including Wave 7 live signal alerts) for the Navbar badge."""
    wl_stmt = select(Watchlist.watchlist_id)
    if user_ref:
        wl_stmt = wl_stmt.where(Watchlist.user_id == user_ref.strip())
    wl_ids = list((await db.execute(wl_stmt)).scalars().all())
    if not wl_ids:
        return UnreadAlertsCountResponse(unread_count=0, total_alerts=0, signal_unread_count=0, watchlists_count=0)

    row = (
        await db.execute(
            select(
                func.count(WatchlistAlert.alert_id),
                func.coalesce(func.sum(case((WatchlistAlert.is_read.is_(False), 1), else_=0)), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                (WatchlistAlert.is_read.is_(False)) & (WatchlistAlert.entity_type == "SCRAPED_SIGNAL"),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(WatchlistAlert.watchlist_id.in_(wl_ids))
        )
    ).one()
    return UnreadAlertsCountResponse(
        unread_count=int(row[1] or 0),
        total_alerts=int(row[0] or 0),
        signal_unread_count=int(row[2] or 0),
        watchlists_count=len(wl_ids),
    )


@intelligence_router.patch("/alerts/{alert_id}/read", response_model=WatchlistAlertOut, tags=["watchlists"])
async def mark_alert_read(
    alert_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_scope("write:watchlists")),
) -> WatchlistAlertOut:
    alert = (
        await db.execute(select(WatchlistAlert).where(WatchlistAlert.alert_id == alert_id))
    ).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.is_read = True
    await db.commit()
    await db.refresh(alert)
    return WatchlistAlertOut.model_validate(alert)


# ---------------------------------------------------------------------------
# Sector, State & Status Analytics
# ---------------------------------------------------------------------------


@intelligence_router.get("/analytics/overview", response_model=AnalyticsOverviewResponse, tags=["analytics"])
async def analytics_overview(db: AsyncSession = Depends(get_db)) -> AnalyticsOverviewResponse:
    cache_key = "govconnect:v1:analytics_overview"
    cached = await cache_get_json(cache_key)
    if cached is not None:
        return AnalyticsOverviewResponse(**{**cached, "cached": True})

    total_tenders = int((await db.execute(select(func.count(Tender.tender_id)))).scalar_one() or 0)
    total_projects = int((await db.execute(select(func.count(Project.project_id)))).scalar_one() or 0)
    total_project_budget = (
        await db.execute(select(func.coalesce(func.sum(Project.sanctioned_budget_inr), 0)))
    ).scalar_one()
    total_search_chunks = int((await db.execute(select(func.count(SearchChunk.chunk_id)))).scalar_one() or 0)
    open_issues_count = int(
        (
            await db.execute(
                select(func.count(IssueReport.report_id)).where(IssueReport.status == "OPEN")
            )
        ).scalar_one()
        or 0
    )

    sector_rows = (
        await db.execute(
            select(
                Project.sector,
                func.count(Project.project_id),
                func.coalesce(func.sum(Project.sanctioned_budget_inr), 0),
            )
            .group_by(Project.sector)
            .order_by(func.coalesce(func.sum(Project.sanctioned_budget_inr), 0).desc())
            .limit(10)
        )
    ).all()

    state_rows = (
        await db.execute(
            select(
                func.coalesce(Project.state, "National / Multi-State").label("st"),
                func.count(Project.project_id),
                func.coalesce(func.sum(Project.sanctioned_budget_inr), 0),
            )
            .group_by("st")
            .order_by(func.coalesce(func.sum(Project.sanctioned_budget_inr), 0).desc())
            .limit(10)
        )
    ).all()

    tender_status_rows = (
        await db.execute(
            select(
                Tender.status,
                func.count(Tender.tender_id),
                func.coalesce(func.sum(Tender.estimated_value_inr), 0),
            )
            .group_by(Tender.status)
            .order_by(func.count(Tender.tender_id).desc())
        )
    ).all()

    project_status_rows = (
        await db.execute(
            select(
                Project.status,
                func.count(Project.project_id),
                func.coalesce(func.sum(Project.sanctioned_budget_inr), 0),
            )
            .group_by(Project.status)
            .order_by(func.count(Project.project_id).desc())
        )
    ).all()

    dept_level_rows = (
        await db.execute(
            select(Department.level, func.count(Department.department_id))
            .group_by(Department.level)
            .order_by(func.count(Department.department_id).desc())
        )
    ).all()

    response = AnalyticsOverviewResponse(
        cached=False,
        total_tenders=total_tenders,
        total_projects=total_projects,
        total_project_budget_inr=Decimal(str(total_project_budget or 0)),
        total_search_chunks=total_search_chunks,
        open_issues_count=open_issues_count,
        top_sectors=[
            AnalyticsBucket(label=str(r[0] or "Other"), count=int(r[1] or 0), total_value_inr=Decimal(str(r[2] or 0)))
            for r in sector_rows
        ],
        top_states=[
            AnalyticsBucket(label=str(r[0]), count=int(r[1] or 0), total_value_inr=Decimal(str(r[2] or 0)))
            for r in state_rows
        ],
        tender_statuses=[
            AnalyticsBucket(label=str(r[0]), count=int(r[1] or 0), total_value_inr=Decimal(str(r[2] or 0)))
            for r in tender_status_rows
        ],
        project_statuses=[
            AnalyticsBucket(label=str(r[0]), count=int(r[1] or 0), total_value_inr=Decimal(str(r[2] or 0)))
            for r in project_status_rows
        ],
        department_levels=[
            AnalyticsBucket(label=str(r[0]), count=int(r[1] or 0), total_value_inr=Decimal("0"))
            for r in dept_level_rows
        ],
    )
    await cache_set_json(cache_key, response.model_dump(mode="json"), ttl_seconds=120)
    return response


# ---------------------------------------------------------------------------
# Human-in-the-Loop Data / OCR Issue Reporting
# ---------------------------------------------------------------------------


@intelligence_router.post("/issues", response_model=IssueReportOut, status_code=201, tags=["quality"])
async def create_issue_report(
    payload: IssueReportCreate,
    db: AsyncSession = Depends(get_db),
) -> IssueReportOut:
    report = IssueReport(
        report_id=uuid.uuid4(),
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        issue_category=payload.issue_category,
        description=payload.description.strip(),
        status="OPEN",
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return IssueReportOut(
        issue_id=report.report_id,
        entity_type=report.entity_type,
        entity_id=report.entity_id,
        issue_category=report.issue_category,
        description=report.description,
        reporter_ref=payload.reporter_ref.strip() if payload.reporter_ref else None,
        status=report.status,
        created_at=report.created_at,
    )


@intelligence_router.get("/issues", response_model=list[IssueReportOut], tags=["quality"])
async def list_issue_reports(
    status: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[IssueReportOut]:
    stmt = select(IssueReport).order_by(IssueReport.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(IssueReport.status == status.strip().upper())
    if entity_type:
        stmt = stmt.where(IssueReport.entity_type == entity_type.strip().upper())
    rows = (await db.execute(stmt)).scalars().all()
    return [
        IssueReportOut(
            issue_id=r.report_id,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            issue_category=r.issue_category,
            description=r.description,
            reporter_ref=None,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]
