"""GovConnect Phase 10.2 API Routes: Contractor Award & Debarment Intelligence ("Follow the Contractor")."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.developer import serialize_records_to_csv
from app.core.auth import AuthPrincipal, enforce_optional_key_scope
from app.core.config import settings
from app.db.models import (
    ContractAward,
    Contractor,
    DebarmentOrder,
    Department,
    EntityLink,
    GeoRegion,
    ScrapedSignal,
    Tender,
)
from app.db.session import get_db
from app.schemas.api import PaginatedResponse
from app.schemas.contractors import (
    AgencyConcentrationOut,
    ContractAwardOut,
    ContractorDetailOut,
    ContractorEntityLinkOut,
    ContractorOut,
    ContractorsOverviewResponse,
    DebarmentOrderOut,
)
from services.connectors.provenance import PROVENANCE_OFFICIAL, PROVENANCE_SAMPLE
from services.scrapers.contractors import compute_agency_concentration

contractors_router = APIRouter()


def _contractor_to_out(row: Contractor) -> ContractorOut:
    meta = dict(row.metadata_json or {})
    return ContractorOut(
        contractor_id=row.contractor_id,
        canonical_name=row.canonical_name,
        normalized_name=row.normalized_name,
        registration_id=row.registration_id,
        entity_type=row.entity_type,
        headquarters_state=row.headquarters_state,
        primary_sector=row.primary_sector,
        total_awards_count=row.total_awards_count,
        total_award_value_inr=row.total_award_value_inr,
        active_debarments_count=row.active_debarments_count,
        historical_debarments_count=row.historical_debarments_count,
        risk_score=row.risk_score,
        risk_level=row.risk_level,
        is_debarred=row.is_debarred,
        risk_flags=list(meta.get("risk_flags") or []),
        single_bidder_awards=int(meta.get("single_bidder_awards") or 0),
        cag_audit_links=int(meta.get("cag_audit_links") or 0),
        awarded_while_debarred=bool(meta.get("awarded_while_debarred") or False),
        data_provenance=row.data_provenance,
        updated_at=row.updated_at,
    )


def _award_to_out(row: ContractAward, contractor_name: str | None = None) -> ContractAwardOut:
    return ContractAwardOut(
        award_id=row.award_id,
        award_ref_no=row.award_ref_no,
        tender_ref_no=row.tender_ref_no,
        tender_id=row.tender_id,
        contractor_id=row.contractor_id,
        contractor_name=contractor_name,
        ministry_or_agency=row.ministry_or_agency,
        title=row.title,
        sector=row.sector,
        state=row.state,
        award_value_inr=row.award_value_inr,
        estimated_value_inr=row.estimated_value_inr,
        bidder_count=row.bidder_count,
        award_date=row.award_date,
        completion_status=row.completion_status,
        portal_source=row.portal_source,
        source_url=row.source_url,
        data_provenance=row.data_provenance,
    )


def _debarment_to_out(row: DebarmentOrder, contractor_name: str | None = None) -> DebarmentOrderOut:
    return DebarmentOrderOut(
        debarment_id=row.debarment_id,
        order_ref_no=row.order_ref_no,
        contractor_id=row.contractor_id,
        contractor_name=contractor_name,
        issuing_authority=row.issuing_authority,
        reason_category=row.reason_category,
        reason_summary=row.reason_summary,
        order_date=row.order_date,
        debarment_start_date=row.debarment_start_date,
        debarment_end_date=row.debarment_end_date,
        is_active=row.is_active,
        severity=row.severity,
        state=row.state,
        portal_source=row.portal_source,
        source_url=row.source_url,
        data_provenance=row.data_provenance,
    )


@contractors_router.get("/contractors/overview", response_model=ContractorsOverviewResponse, tags=["contractors"])
async def get_contractors_overview(
    include_samples: bool | None = Query(default=None, description="Include SAMPLE records (blocked in production)"),
    db: AsyncSession = Depends(get_db),
) -> ContractorsOverviewResponse:
    """High-level KPI summary for Contractor Awards, Active Debarments, Red-Flags & Agency Concentration."""
    show_samples = settings.samples_allowed if include_samples is None else (include_samples and settings.samples_allowed)

    c_stmt = select(Contractor)
    a_stmt = select(ContractAward, Contractor.canonical_name, Contractor.is_debarred).join(
        Contractor, ContractAward.contractor_id == Contractor.contractor_id
    )
    d_stmt = select(DebarmentOrder, Contractor.canonical_name).join(
        Contractor, DebarmentOrder.contractor_id == Contractor.contractor_id
    )

    if not show_samples:
        c_stmt = c_stmt.where(Contractor.data_provenance != PROVENANCE_SAMPLE)
        a_stmt = a_stmt.where(ContractAward.data_provenance != PROVENANCE_SAMPLE)
        d_stmt = d_stmt.where(DebarmentOrder.data_provenance != PROVENANCE_SAMPLE)

    contractors = (await db.execute(c_stmt)).scalars().all()
    award_rows = (await db.execute(a_stmt)).all()
    deb_rows = (
        await db.execute(d_stmt.order_by(desc(DebarmentOrder.is_active), desc(DebarmentOrder.order_date).nullslast()).limit(10))
    ).all()

    total_award_val = sum((a.award_value_inr or Decimal("0") for a, _, _ in award_rows), Decimal("0")).quantize(
        Decimal("0.01")
    )
    single_bid_count = sum(1 for a, _, _ in award_rows if a.bidder_count == 1)
    active_deb_count = sum(c.active_debarments_count for c in contractors)
    debarred_contractors = sum(1 for c in contractors if c.is_debarred)
    high_risk_count = sum(1 for c in contractors if c.risk_level in ("HIGH", "CRITICAL"))
    awarded_while_debarred_count = sum(
        1 for c in contractors if bool((c.metadata_json or {}).get("awarded_while_debarred"))
    )

    concentration_raw = compute_agency_concentration(
        [
            {
                "ministry_or_agency": a.ministry_or_agency,
                "contractor_id": str(a.contractor_id),
                "contractor_name": cname,
                "award_value_inr": a.award_value_inr,
                "bidder_count": a.bidder_count,
                "is_debarred": is_deb,
            }
            for a, cname, is_deb in award_rows
        ],
        min_awards=1,
    )

    has_official = any(c.data_provenance == PROVENANCE_OFFICIAL for c in contractors)
    overall_prov = PROVENANCE_OFFICIAL if (has_official or not contractors) else PROVENANCE_SAMPLE

    return ContractorsOverviewResponse(
        total_contractors=len(contractors),
        total_awards=len(award_rows),
        total_award_value_inr=total_award_val,
        active_debarments_count=active_deb_count,
        debarred_contractors_count=debarred_contractors,
        high_or_critical_risk_count=high_risk_count,
        single_bidder_awards_count=single_bid_count,
        awarded_while_debarred_count=awarded_while_debarred_count,
        data_provenance=overall_prov,
        top_concentration_agencies=[AgencyConcentrationOut(**row) for row in concentration_raw[:8]],
        recent_debarments=[_debarment_to_out(d, cname) for d, cname in deb_rows],
    )


@contractors_router.get("/contractors", response_model=PaginatedResponse[ContractorOut], tags=["contractors"])
async def list_contractors(
    q: str | None = Query(default=None, description="Search contractor name or CIN/GSTIN/GeM registration ID"),
    state: str | None = Query(default=None),
    sector: str | None = Query(default=None),
    risk_level: str | None = Query(default=None, description="LOW, MEDIUM, HIGH, or CRITICAL"),
    debarred_only: bool = Query(default=False),
    include_samples: bool | None = Query(default=None),
    sort: Literal["risk_desc", "value_desc", "awards_desc", "name_asc"] = Query(default="risk_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ContractorOut]:
    """Paginated contractor leaderboard with risk score, debarment, state, and sector filters."""
    show_samples = settings.samples_allowed if include_samples is None else (include_samples and settings.samples_allowed)
    stmt = select(Contractor)
    count_stmt = select(func.count(Contractor.contractor_id))

    filters = []
    if not show_samples:
        filters.append(Contractor.data_provenance != PROVENANCE_SAMPLE)
    if q:
        pat = f"%{q.strip()}%"
        filters.append(
            or_(
                Contractor.canonical_name.ilike(pat),
                Contractor.normalized_name.ilike(pat),
                Contractor.registration_id.ilike(pat),
            )
        )
    if state:
        filters.append(Contractor.headquarters_state.ilike(state.strip()))
    if sector:
        filters.append(Contractor.primary_sector.ilike(f"%{sector.strip()}%"))
    if risk_level:
        filters.append(Contractor.risk_level == risk_level.strip().upper())
    if debarred_only:
        filters.append(Contractor.is_debarred.is_(True))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    if sort == "value_desc":
        stmt = stmt.order_by(Contractor.total_award_value_inr.desc(), Contractor.risk_score.desc())
    elif sort == "awards_desc":
        stmt = stmt.order_by(Contractor.total_awards_count.desc(), Contractor.total_award_value_inr.desc())
    elif sort == "name_asc":
        stmt = stmt.order_by(Contractor.canonical_name.asc())
    else:
        stmt = stmt.order_by(
            Contractor.is_debarred.desc(),
            Contractor.risk_score.desc(),
            Contractor.total_award_value_inr.desc(),
        )

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return PaginatedResponse[ContractorOut](
        page=page,
        page_size=page_size,
        total=total,
        items=[_contractor_to_out(r) for r in rows],
    )


@contractors_router.get(
    "/contractors/concentration",
    response_model=list[AgencyConcentrationOut],
    tags=["contractors"],
)
async def get_agency_concentration(
    min_awards: int = Query(default=1, ge=1, le=50),
    state: str | None = Query(default=None),
    include_samples: bool | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[AgencyConcentrationOut]:
    """Repeat-winner concentration & Herfindahl-Hirschman Index (HHI) analytics per procuring agency."""
    show_samples = settings.samples_allowed if include_samples is None else (include_samples and settings.samples_allowed)
    stmt = select(ContractAward, Contractor.canonical_name, Contractor.is_debarred).join(
        Contractor, ContractAward.contractor_id == Contractor.contractor_id
    )
    if not show_samples:
        stmt = stmt.where(ContractAward.data_provenance != PROVENANCE_SAMPLE)
    if state:
        stmt = stmt.where(ContractAward.state.ilike(state.strip()))

    rows = (await db.execute(stmt)).all()
    computed = compute_agency_concentration(
        [
            {
                "ministry_or_agency": a.ministry_or_agency,
                "contractor_id": str(a.contractor_id),
                "contractor_name": cname,
                "award_value_inr": a.award_value_inr,
                "bidder_count": a.bidder_count,
                "is_debarred": is_deb,
            }
            for a, cname, is_deb in rows
        ],
        min_awards=min_awards,
    )
    return [AgencyConcentrationOut(**r) for r in computed]


@contractors_router.get(
    "/contractors/debarments",
    response_model=PaginatedResponse[DebarmentOrderOut],
    tags=["contractors"],
)
async def list_debarment_orders(
    q: str | None = Query(default=None, description="Search contractor name, order ref, or reason"),
    authority: str | None = Query(default=None),
    reason_category: str | None = Query(default=None),
    active_only: bool = Query(default=False),
    include_samples: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DebarmentOrderOut]:
    """Paginated Debarment & Banning Watchlist across CPPP, GeM, NHAI, and Indian Railways."""
    show_samples = settings.samples_allowed if include_samples is None else (include_samples and settings.samples_allowed)
    stmt = select(DebarmentOrder, Contractor.canonical_name).join(
        Contractor, DebarmentOrder.contractor_id == Contractor.contractor_id
    )
    count_stmt = select(func.count(DebarmentOrder.debarment_id)).join(
        Contractor, DebarmentOrder.contractor_id == Contractor.contractor_id
    )

    filters = []
    if not show_samples:
        filters.append(DebarmentOrder.data_provenance != PROVENANCE_SAMPLE)
    if q:
        pat = f"%{q.strip()}%"
        filters.append(
            or_(
                Contractor.canonical_name.ilike(pat),
                DebarmentOrder.order_ref_no.ilike(pat),
                DebarmentOrder.reason_summary.ilike(pat),
            )
        )
    if authority:
        filters.append(DebarmentOrder.issuing_authority.ilike(f"%{authority.strip()}%"))
    if reason_category:
        filters.append(DebarmentOrder.reason_category == reason_category.strip().upper())
    if active_only:
        filters.append(DebarmentOrder.is_active.is_(True))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    stmt = stmt.order_by(desc(DebarmentOrder.is_active), desc(DebarmentOrder.order_date).nullslast())
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()
    return PaginatedResponse[DebarmentOrderOut](
        page=page,
        page_size=page_size,
        total=total,
        items=[_debarment_to_out(d, cname) for d, cname in rows],
    )


@contractors_router.get("/contractors/{contractor_id}", response_model=ContractorDetailOut, tags=["contractors"])
async def get_contractor_detail(
    contractor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ContractorDetailOut:
    """Full contractor dossier: profile, risk flags, awards history, debarment orders, and entity graph links."""
    row = await db.get(Contractor, contractor_id)
    if row is None or (not settings.samples_allowed and row.data_provenance == PROVENANCE_SAMPLE):
        raise HTTPException(status_code=404, detail="Contractor not found")

    awards = (
        await db.execute(
            select(ContractAward)
            .where(ContractAward.contractor_id == contractor_id)
            .order_by(desc(ContractAward.award_date).nullslast(), desc(ContractAward.created_at))
        )
    ).scalars().all()

    debarments = (
        await db.execute(
            select(DebarmentOrder)
            .where(DebarmentOrder.contractor_id == contractor_id)
            .order_by(desc(DebarmentOrder.is_active), desc(DebarmentOrder.order_date).nullslast())
        )
    ).scalars().all()

    raw_links = (
        await db.execute(
            select(EntityLink)
            .where(EntityLink.from_type == "CONTRACTOR", EntityLink.from_id == contractor_id)
            .order_by(desc(EntityLink.confidence_score))
            .limit(40)
        )
    ).scalars().all()

    resolved_links: list[ContractorEntityLinkOut] = []
    for lk in raw_links:
        label = f"{lk.to_type} ({str(lk.to_id)[:8]})"
        if lk.to_type == "TENDER":
            t = await db.get(Tender, lk.to_id)
            if t:
                label = f"{t.official_ref_no} — {t.title[:100]}"
        elif lk.to_type == "DEPARTMENT":
            d = await db.get(Department, lk.to_id)
            if d:
                label = d.name
        elif lk.to_type == "GEO_REGION":
            g = await db.get(GeoRegion, lk.to_id)
            if g:
                label = g.name
        elif lk.to_type == "SCRAPED_SIGNAL":
            s = await db.get(ScrapedSignal, lk.to_id)
            if s:
                label = f"[{s.severity_or_tag}] {s.title[:110]}"
        resolved_links.append(
            ContractorEntityLinkOut(
                link_id=lk.link_id,
                target_type=lk.to_type,
                target_id=lk.to_id,
                target_label=label,
                relation_type=lk.relation_type,
                confidence_score=lk.confidence_score,
            )
        )

    return ContractorDetailOut(
        contractor=_contractor_to_out(row),
        awards=[_award_to_out(a, row.canonical_name) for a in awards],
        debarments=[_debarment_to_out(d, row.canonical_name) for d in debarments],
        entity_links=resolved_links,
    )


@contractors_router.get("/exports/contractors", tags=["exports"])
async def export_contractors(
    format: Literal["csv", "json"] = Query(default="csv"),
    debarred_only: bool = Query(default=False),
    include_samples: bool | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=5000),
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal | None = Depends(enforce_optional_key_scope("read:exports")),
) -> Response:
    """Open Data bulk export of Contractors & Debarment risk profiles in CSV or JSON."""
    show_samples = settings.samples_allowed if include_samples is None else (include_samples and settings.samples_allowed)
    stmt = select(Contractor).order_by(Contractor.is_debarred.desc(), Contractor.risk_score.desc()).limit(limit)
    if not show_samples:
        stmt = stmt.where(Contractor.data_provenance != PROVENANCE_SAMPLE)
    if debarred_only:
        stmt = stmt.where(Contractor.is_debarred.is_(True))

    rows = (await db.execute(stmt)).scalars().all()
    records = [
        {
            "contractor_id": str(r.contractor_id),
            "canonical_name": r.canonical_name,
            "registration_id": r.registration_id,
            "entity_type": r.entity_type,
            "headquarters_state": r.headquarters_state,
            "primary_sector": r.primary_sector,
            "total_awards_count": r.total_awards_count,
            "total_award_value_inr": str(r.total_award_value_inr),
            "active_debarments_count": r.active_debarments_count,
            "historical_debarments_count": r.historical_debarments_count,
            "risk_score": r.risk_score,
            "risk_level": r.risk_level,
            "is_debarred": r.is_debarred,
            "data_provenance": r.data_provenance,
        }
        for r in rows
    ]

    if format == "json":
        return JSONResponse(content={"count": len(records), "items": records})

    csv_text = serialize_records_to_csv(
        records,
        fieldnames=[
            "contractor_id",
            "canonical_name",
            "registration_id",
            "entity_type",
            "headquarters_state",
            "primary_sector",
            "total_awards_count",
            "total_award_value_inr",
            "active_debarments_count",
            "historical_debarments_count",
            "risk_score",
            "risk_level",
            "is_debarred",
            "data_provenance",
        ],
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="govconnect_contractors.csv"'},
    )
