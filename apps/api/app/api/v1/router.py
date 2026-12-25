"""GovConnect API v1 Routes.

Provides fast paginated search & multi-facet filtering, geospatial aggregations,
entity version history & diffs, and source health / freshness monitoring.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_get_json, cache_set_json
from app.core.config import settings
from app.db.models import (
    ApiKey,
    ContractAward,
    Contractor,
    DebarmentOrder,
    DistrictWork,
    EnvironmentalClearance,
    LandGazetteNotice,
    SovereignYieldAuction,
    DisbursementTranche,
    StateFiscalTransfer,
    FiscalFlow,
    PayPensionOutflow,
    PublicPostingCircular,
    ScrapedSignal,
    ScraperRun,
    WorkforceStrength,
    PublicDebtInstrument,
    PipelineRun,
    WebhookDelivery,
    Department,
    DocumentVersion,
    EntityLink,
    GeoRegion,
    OfficialDirectory,
    OgdRecord,
    Project,
    RawDocument,
    IssueReport,
    SearchChunk,
    Source,
    Tender,
    Watchlist,
    WatchlistAlert,
)
from app.db.session import get_db
from app.schemas.api import (
    DepartmentOut,
    DocumentVersionOut,
    EntityDiffResponse,
    EntityLinkOut,
    GeoSummaryItem,
    GeoSummaryResponse,
    OfficialOut,
    PaginatedResponse,
    ProjectDetailOut,
    ProjectOut,
    SourceHealthOut,
    StateBorrowingAuctionItemOut,
    StateBorrowingYieldSummaryOut,
    StateDevolutionHistoryPoint,
    StateDevolutionSummaryOut,
    StateIntelligenceResponse,
    StateLiveSignalOut,
    StateWorkforceGroupOut,
    StateWorkforceSummaryOut,
    SystemSourcesResponse,
    TenderDetailOut,
    TenderOut,
)
from services.connectors.provenance import (
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    classify_signal_provenance,
    classify_tender_provenance,
    classify_workforce_collection_provenance,
)
from services.diff_engine.diff_calculator import compute_version_diff

from app.api.v1.documents import documents_router
from app.api.v1.developer import developer_router
from app.api.v1.finance import finance_router
from app.api.v1.intelligence import intelligence_router
from app.api.v1.scrapers import scrapers_router
from app.api.v1.contractors import contractors_router
from app.api.v1.districts import districts_router
from app.api.v1.workforce import workforce_router

api_v1_router = APIRouter()
api_v1_router.include_router(intelligence_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(developer_router)
api_v1_router.include_router(finance_router)
api_v1_router.include_router(workforce_router)
api_v1_router.include_router(scrapers_router)
api_v1_router.include_router(contractors_router)
api_v1_router.include_router(districts_router)


@api_v1_router.get("/tenders", response_model=PaginatedResponse[TenderOut], tags=["tenders"])
async def list_tenders(
    q: str | None = Query(default=None, description="Search title or official reference number"),
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    status: str | None = Query(default=None),
    department_id: uuid.UUID | None = Query(default=None),
    min_value: Decimal | None = Query(default=None, ge=0),
    max_value: Decimal | None = Query(default=None, ge=0),
    include_samples: bool | None = Query(default=None, description="Include SAMPLE tenders (ignored in production)"),
    sort: Literal["newest", "value_desc", "closing_soon"] = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TenderOut]:
    show_samples = settings.samples_allowed if include_samples is None else (include_samples and settings.samples_allowed)
    stmt = (
        select(Tender, Department.name.label("dept_name"), Source.source_code.label("source_code"))
        .outerjoin(Department, Tender.department_id == Department.department_id)
        .outerjoin(Source, Tender.source_id == Source.source_id)
    )
    count_stmt = select(func.count(Tender.tender_id)).outerjoin(Source, Tender.source_id == Source.source_id)

    filters = []
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(or_(Tender.title.ilike(pattern), Tender.official_ref_no.ilike(pattern)))
    if state:
        filters.append(Tender.state.ilike(state.strip()))
    if district:
        filters.append(Tender.district.ilike(district.strip()))
    if status:
        filters.append(Tender.status == status.strip().upper())
    if department_id:
        filters.append(Tender.department_id == department_id)
    if min_value is not None:
        filters.append(Tender.estimated_value_inr >= min_value)
    if max_value is not None:
        filters.append(Tender.estimated_value_inr <= max_value)
    if not show_samples:
        filters.append(or_(Source.source_code.is_(None), ~Source.source_code.ilike("%sample%")))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    if sort == "value_desc":
        stmt = stmt.order_by(Tender.estimated_value_inr.desc().nullslast(), Tender.created_at.desc())
    elif sort == "closing_soon":
        stmt = stmt.order_by(Tender.bid_close_date.asc().nullslast(), Tender.created_at.desc())
    else:
        stmt = stmt.order_by(Tender.created_at.desc())

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()

    items = [
        TenderOut(
            tender_id=t.tender_id,
            official_ref_no=t.official_ref_no,
            title=t.title,
            department_id=t.department_id,
            department_name=dept_name,
            source_id=t.source_id,
            estimated_value_inr=t.estimated_value_inr,
            bid_open_date=t.bid_open_date,
            bid_close_date=t.bid_close_date,
            status=t.status,
            state=t.state,
            district=t.district,
            created_at=t.created_at,
            data_provenance=classify_tender_provenance(source_code=source_code),
        )
        for t, dept_name, source_code in rows
    ]
    return PaginatedResponse[TenderOut](total=total, page=page, page_size=page_size, items=items)


@api_v1_router.get("/tenders/{tender_id}", response_model=TenderDetailOut, tags=["tenders"])
async def get_tender_detail(tender_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> TenderDetailOut:
    row = (
        await db.execute(
            select(Tender, Department.name.label("dept_name"), Source.source_code.label("source_code"))
            .outerjoin(Department, Tender.department_id == Department.department_id)
            .outerjoin(Source, Tender.source_id == Source.source_id)
            .where(Tender.tender_id == tender_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Tender not found")

    t, dept_name, source_code = row
    tender_prov = classify_tender_provenance(source_code=source_code)
    if tender_prov == PROVENANCE_SAMPLE and not settings.samples_allowed:
        raise HTTPException(status_code=404, detail="Tender not found")
    diff_resp = await get_entity_diffs(tender_id, db=db)

    return TenderDetailOut(
        tender_id=t.tender_id,
        official_ref_no=t.official_ref_no,
        title=t.title,
        department_id=t.department_id,
        department_name=dept_name,
        source_id=t.source_id,
        estimated_value_inr=t.estimated_value_inr,
        bid_open_date=t.bid_open_date,
        bid_close_date=t.bid_close_date,
        status=t.status,
        state=t.state,
        district=t.district,
        created_at=t.created_at,
        data_provenance=tender_prov,
        versions=diff_resp.versions,
        links=diff_resp.links,
    )


@api_v1_router.get("/projects", response_model=PaginatedResponse[ProjectOut], tags=["projects"])
async def list_projects(
    q: str | None = Query(default=None, description="Search project name or official code"),
    sector: str | None = Query(default=None),
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    status: str | None = Query(default=None),
    min_budget: Decimal | None = Query(default=None, ge=0),
    max_budget: Decimal | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ProjectOut]:
    stmt = select(Project, Department.name.label("dept_name")).outerjoin(
        Department, Project.department_id == Department.department_id
    )
    count_stmt = select(func.count(Project.project_id))

    filters = []
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(or_(Project.name.ilike(pattern), Project.official_project_code.ilike(pattern)))
    if sector:
        filters.append(Project.sector.ilike(f"%{sector.strip()}%"))
    if state:
        filters.append(Project.state.ilike(state.strip()))
    if district:
        filters.append(Project.district.ilike(district.strip()))
    if status:
        filters.append(Project.status == status.strip().upper())
    if min_budget is not None:
        filters.append(Project.sanctioned_budget_inr >= min_budget)
    if max_budget is not None:
        filters.append(Project.sanctioned_budget_inr <= max_budget)

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    stmt = stmt.order_by(Project.sanctioned_budget_inr.desc().nullslast(), Project.created_at.desc())
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()

    items = [
        ProjectOut(
            project_id=p.project_id,
            official_project_code=p.official_project_code,
            name=p.name,
            sector=p.sector,
            department_id=p.department_id,
            department_name=dept_name,
            state=p.state,
            district=p.district,
            sanctioned_budget_inr=p.sanctioned_budget_inr,
            start_date=p.start_date,
            expected_completion=p.expected_completion,
            status=p.status,
            created_at=p.created_at,
        )
        for p, dept_name in rows
    ]
    return PaginatedResponse[ProjectOut](total=total, page=page, page_size=page_size, items=items)


@api_v1_router.get("/projects/{project_id}", response_model=ProjectDetailOut, tags=["projects"])
async def get_project_detail(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> ProjectDetailOut:
    row = (
        await db.execute(
            select(Project, Department.name.label("dept_name"))
            .outerjoin(Department, Project.department_id == Department.department_id)
            .where(Project.project_id == project_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found")

    p, dept_name = row
    diff_resp = await get_entity_diffs(project_id, db=db)

    return ProjectDetailOut(
        project_id=p.project_id,
        official_project_code=p.official_project_code,
        name=p.name,
        sector=p.sector,
        department_id=p.department_id,
        department_name=dept_name,
        state=p.state,
        district=p.district,
        sanctioned_budget_inr=p.sanctioned_budget_inr,
        start_date=p.start_date,
        expected_completion=p.expected_completion,
        status=p.status,
        created_at=p.created_at,
        versions=diff_resp.versions,
        links=diff_resp.links,
    )


@api_v1_router.get("/directory", response_model=PaginatedResponse[OfficialOut], tags=["directory"])
async def list_official_directory(
    q: str | None = Query(default=None, description="Search officer name, designation, or department"),
    jurisdiction: str | None = Query(default=None),
    designation: str | None = Query(default=None),
    department_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[OfficialOut]:
    stmt = select(OfficialDirectory, Department.name.label("dept_name")).join(
        Department, OfficialDirectory.department_id == Department.department_id
    )
    count_stmt = select(func.count(OfficialDirectory.record_id)).join(
        Department, OfficialDirectory.department_id == Department.department_id
    )

    filters = []
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                OfficialDirectory.officer_name.ilike(pattern),
                OfficialDirectory.designation.ilike(pattern),
                Department.name.ilike(pattern),
            )
        )
    if jurisdiction:
        filters.append(OfficialDirectory.jurisdiction.ilike(f"%{jurisdiction.strip()}%"))
    if designation:
        filters.append(OfficialDirectory.designation.ilike(f"%{designation.strip()}%"))
    if department_id:
        filters.append(OfficialDirectory.department_id == department_id)

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    stmt = stmt.order_by(OfficialDirectory.designation.asc(), OfficialDirectory.officer_name.asc().nullslast())
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()

    items = [
        OfficialOut(
            record_id=o.record_id,
            department_id=o.department_id,
            department_name=dept_name,
            designation=o.designation,
            officer_name=o.officer_name,
            office_email=o.office_email,
            jurisdiction=o.jurisdiction,
            sanctioned_strength=o.sanctioned_strength,
            filled_strength=o.filled_strength,
            source_doc_id=o.source_doc_id,
            as_of_date=o.as_of_date,
        )
        for o, dept_name in rows
    ]
    return PaginatedResponse[OfficialOut](total=total, page=page, page_size=page_size, items=items)


@api_v1_router.get("/departments", response_model=PaginatedResponse[DepartmentOut], tags=["directory"])
async def list_departments(
    q: str | None = Query(default=None),
    level: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DepartmentOut]:
    stmt = select(Department)
    count_stmt = select(func.count(Department.department_id))

    filters = []
    if q:
        filters.append(Department.name.ilike(f"%{q.strip()}%"))
    if level:
        filters.append(Department.level == level.strip().upper())

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.order_by(Department.name.asc()).offset((page - 1) * page_size).limit(page_size))).scalars().all()

    return PaginatedResponse[DepartmentOut](
        total=total,
        page=page,
        page_size=page_size,
        items=[DepartmentOut.model_validate(d) for d in rows],
    )


@api_v1_router.get("/geo/summary", response_model=GeoSummaryResponse, tags=["geo"])
async def get_geo_summary(
    level: Literal["state", "district"] = Query(default="state"),
    db: AsyncSession = Depends(get_db),
) -> GeoSummaryResponse:
    cache_key = f"govconnect:v1:geo_summary:{level}"
    cached = await cache_get_json(cache_key)
    if cached is not None:
        return GeoSummaryResponse(**{**cached, "cached": True})

    t_col = Tender.state if level == "state" else Tender.district
    p_col = Project.state if level == "state" else Project.district

    tender_aggs = (
        await db.execute(
            select(
                t_col.label("region"),
                func.count(Tender.tender_id).label("cnt"),
                func.coalesce(func.sum(Tender.estimated_value_inr), 0).label("total_val"),
            ).group_by(t_col)
        )
    ).all()

    project_aggs = (
        await db.execute(
            select(
                p_col.label("region"),
                func.count(Project.project_id).label("cnt"),
                func.coalesce(func.sum(Project.sanctioned_budget_inr), 0).label("total_val"),
            ).group_by(p_col)
        )
    ).all()

    merged: dict[str, dict[str, Decimal | int]] = {}
    for region, cnt, total_val in tender_aggs:
        name = str(region).strip() if region else "Unspecified"
        entry = merged.setdefault(
            name or "Unspecified",
            {
                "tender_count": 0,
                "tender_total_value_inr": Decimal("0"),
                "project_count": 0,
                "project_total_budget_inr": Decimal("0"),
            },
        )
        entry["tender_count"] = int(entry["tender_count"]) + int(cnt or 0)
        entry["tender_total_value_inr"] = Decimal(str(entry["tender_total_value_inr"])) + Decimal(str(total_val or 0))
    for region, cnt, total_val in project_aggs:
        name = str(region).strip() if region else "Unspecified"
        entry = merged.setdefault(
            name or "Unspecified",
            {
                "tender_count": 0,
                "tender_total_value_inr": Decimal("0"),
                "project_count": 0,
                "project_total_budget_inr": Decimal("0"),
            },
        )
        entry["project_count"] = int(entry["project_count"]) + int(cnt or 0)
        entry["project_total_budget_inr"] = Decimal(str(entry["project_total_budget_inr"])) + Decimal(str(total_val or 0))

    items = [
        GeoSummaryItem(
            region=region,
            tender_count=int(vals["tender_count"]),
            tender_total_value_inr=Decimal(str(vals["tender_total_value_inr"])),
            project_count=int(vals["project_count"]),
            project_total_budget_inr=Decimal(str(vals["project_total_budget_inr"])),
        )
        for region, vals in sorted(
            merged.items(),
            key=lambda kv: (int(kv[1]["tender_count"]) + int(kv[1]["project_count"]), kv[0]),
            reverse=True,
        )
    ]

    response = GeoSummaryResponse(level=level, cached=False, regions=items)
    await cache_set_json(cache_key, response.model_dump(mode="json"), ttl_seconds=300)
    return response




@api_v1_router.get(
    "/geo/states/{state_name}/intelligence",
    response_model=StateIntelligenceResponse,
    tags=["geo"],
)
async def get_state_intelligence(
    state_name: str,
    fy: str = Query(default="FY2026-27"),
    compare_fy: str = Query(default="FY2025-26"),
    db: AsyncSession = Depends(get_db),
) -> StateIntelligenceResponse:
    """Unified State Intelligence View combining Phase 7.2 FC Devolution, Phase 8 Workforce, Projects/Tenders & Phase 9.2 Live Signals."""
    clean_state = state_name.strip()
    if not clean_state:
        raise HTTPException(status_code=400, detail="State name is required")

    selected_fy = fy.strip().upper()
    if not selected_fy.startswith("FY"):
        selected_fy = f"FY{selected_fy}"
    cmp_fy = compare_fy.strip().upper()
    if cmp_fy and not cmp_fy.startswith("FY"):
        cmp_fy = f"FY{cmp_fy}"

    # 1. Phase 7.2 Finance Commission Devolution (current FY, compare FY, 10-year history)
    fc_rows = (
        await db.execute(
            select(StateFiscalTransfer)
            .where(StateFiscalTransfer.state.ilike(clean_state))
            .order_by(StateFiscalTransfer.fiscal_year.asc())
        )
    ).scalars().all()

    fc_out: StateDevolutionSummaryOut | None = None
    if fc_rows:
        by_fy = {r.fiscal_year: r for r in fc_rows}
        cur_fc = by_fy.get(selected_fy) or fc_rows[-1]
        cmp_fc = by_fy.get(cmp_fy) if cmp_fy != cur_fc.fiscal_year else None
        pct_chg: float | None = None
        if cmp_fc and cmp_fc.total_transfer_inr > 0:
            pct_chg = round(
                float((cur_fc.total_transfer_inr - cmp_fc.total_transfer_inr) / cmp_fc.total_transfer_inr * 100), 2
            )
        fc_out = StateDevolutionSummaryOut(
            fiscal_year=cur_fc.fiscal_year,
            compare_fy=cmp_fc.fiscal_year if cmp_fc else None,
            fc_cycle=cur_fc.fc_cycle,
            devolution_share_pct=cur_fc.devolution_share_pct,
            compare_devolution_share_pct=cmp_fc.devolution_share_pct if cmp_fc else None,
            share_shift_pp=round(cur_fc.devolution_share_pct - cmp_fc.devolution_share_pct, 2) if cmp_fc else None,
            tax_devolution_inr=cur_fc.tax_devolution_inr,
            fc_grants_inr=cur_fc.fc_grants_inr,
            capex_loan_inr=cur_fc.capex_loan_inr,
            total_transfer_inr=cur_fc.total_transfer_inr,
            compare_total_transfer_inr=cmp_fc.total_transfer_inr if cmp_fc else None,
            pct_change=pct_chg,
            history=[
                StateDevolutionHistoryPoint(
                    fiscal_year=r.fiscal_year,
                    fc_cycle=r.fc_cycle,
                    devolution_share_pct=r.devolution_share_pct,
                    tax_devolution_inr=r.tax_devolution_inr,
                    fc_grants_inr=r.fc_grants_inr,
                    capex_loan_inr=r.capex_loan_inr,
                    total_transfer_inr=r.total_transfer_inr,
                )
                for r in fc_rows
            ],
        )

    # 2. Phase 8 State Workforce Vacancies
    wf_rows = (
        await db.execute(
            select(WorkforceStrength)
            .where(
                WorkforceStrength.ministry_or_state.ilike(f"%{clean_state}%"),
                WorkforceStrength.fiscal_year == selected_fy,
            )
            .order_by(WorkforceStrength.service_group.asc())
        )
    ).scalars().all()
    if not wf_rows:
        latest_wf_fy = (
            await db.execute(
                select(WorkforceStrength.fiscal_year)
                .where(WorkforceStrength.ministry_or_state.ilike(f"%{clean_state}%"))
                .order_by(WorkforceStrength.fiscal_year.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest_wf_fy:
            wf_rows = (
                await db.execute(
                    select(WorkforceStrength)
                    .where(
                        WorkforceStrength.ministry_or_state.ilike(f"%{clean_state}%"),
                        WorkforceStrength.fiscal_year == latest_wf_fy,
                    )
                    .order_by(WorkforceStrength.service_group.asc())
                )
            ).scalars().all()

    wf_out: StateWorkforceSummaryOut | None = None
    if wf_rows:
        tot_sanc = sum(w.sanctioned_strength for w in wf_rows)
        tot_fill = sum(w.filled_strength for w in wf_rows)
        tot_vac = sum(w.vacant_strength for w in wf_rows)
        tot_pay = sum((w.pay_and_allowances_inr or Decimal("0") for w in wf_rows), Decimal("0"))
        grp_map: dict[str, dict[str, int]] = {}
        for w in wf_rows:
            g = grp_map.setdefault(w.service_group, {"s": 0, "f": 0, "v": 0})
            g["s"] += w.sanctioned_strength
            g["f"] += w.filled_strength
            g["v"] += w.vacant_strength
        wf_out = StateWorkforceSummaryOut(
            fiscal_year=wf_rows[0].fiscal_year,
            entity_level=wf_rows[0].entity_level,
            ministry_or_state=wf_rows[0].ministry_or_state,
            total_sanctioned=tot_sanc,
            total_filled=tot_fill,
            total_vacant=tot_vac,
            vacancy_rate_pct=round((tot_vac / tot_sanc) * 100.0, 2) if tot_sanc else 0.0,
            pay_and_allowances_inr=tot_pay if tot_pay > 0 else None,
            groups=[
                StateWorkforceGroupOut(
                    service_group=grp,
                    sanctioned_strength=vals["s"],
                    filled_strength=vals["f"],
                    vacant_strength=vals["v"],
                    vacancy_rate_pct=round((vals["v"] / vals["s"]) * 100.0, 2) if vals["s"] else 0.0,
                )
                for grp, vals in sorted(grp_map.items())
            ],
        )

    # 3. Tenders for this state (excluding SAMPLE tenders in production)
    t_filters = [Tender.state.ilike(clean_state)]
    if not settings.samples_allowed:
        t_filters.append(or_(Source.source_code.is_(None), ~Source.source_code.ilike("%sample%")))
    t_agg = (
        await db.execute(
            select(
                func.count(Tender.tender_id),
                func.coalesce(func.sum(Tender.estimated_value_inr), 0),
            )
            .outerjoin(Source, Tender.source_id == Source.source_id)
            .where(*t_filters)
        )
    ).one()
    t_rows = (
        await db.execute(
            select(Tender, Department.name.label("dept_name"), Source.source_code.label("source_code"))
            .outerjoin(Department, Tender.department_id == Department.department_id)
            .outerjoin(Source, Tender.source_id == Source.source_id)
            .where(*t_filters)
            .order_by(Tender.estimated_value_inr.desc().nullslast(), Tender.created_at.desc())
            .limit(8)
        )
    ).all()
    tenders_out = [
        TenderOut(
            tender_id=t.tender_id,
            official_ref_no=t.official_ref_no,
            title=t.title,
            department_id=t.department_id,
            department_name=dept_name,
            source_id=t.source_id,
            estimated_value_inr=t.estimated_value_inr,
            bid_open_date=t.bid_open_date,
            bid_close_date=t.bid_close_date,
            status=t.status,
            state=t.state,
            district=t.district,
            created_at=t.created_at,
            data_provenance=classify_tender_provenance(source_code=source_code),
        )
        for t, dept_name, source_code in t_rows
    ]

    # 4. Projects for this state
    p_agg = (
        await db.execute(
            select(
                func.count(Project.project_id),
                func.coalesce(func.sum(Project.sanctioned_budget_inr), 0),
            ).where(Project.state.ilike(clean_state))
        )
    ).one()
    p_rows = (
        await db.execute(
            select(Project, Department.name.label("dept_name"))
            .outerjoin(Department, Project.department_id == Department.department_id)
            .where(Project.state.ilike(clean_state))
            .order_by(Project.sanctioned_budget_inr.desc().nullslast(), Project.created_at.desc())
            .limit(8)
        )
    ).all()
    projects_out = [
        ProjectOut(
            project_id=p.project_id,
            official_project_code=p.official_project_code,
            name=p.name,
            sector=p.sector,
            department_id=p.department_id,
            department_name=dept_name,
            state=p.state,
            district=p.district,
            sanctioned_budget_inr=p.sanctioned_budget_inr,
            start_date=p.start_date,
            expected_completion=p.expected_completion,
            status=p.status,
            created_at=p.created_at,
        )
        for p, dept_name in p_rows
    ]

    # 5. Phase 9.2 Live Scraped Signals for this state (excluding SAMPLE signals in production)
    sig_filter = or_(
        ScrapedSignal.state.ilike(f"%{clean_state}%"),
        ScrapedSignal.title.ilike(f"%{clean_state}%"),
        ScrapedSignal.summary.ilike(f"%{clean_state}%"),
    )
    sig_rows_all = (
        await db.execute(
            select(ScrapedSignal)
            .where(sig_filter)
            .order_by(desc(ScrapedSignal.published_at).nullslast(), desc(ScrapedSignal.scraped_at))
            .limit(40)
        )
    ).scalars().all()
    filtered_sigs = [
        (s, classify_signal_provenance(s.raw_metadata_json, external_id=s.external_id))
        for s in sig_rows_all
    ]
    if not settings.samples_allowed:
        filtered_sigs = [(s, prov) for s, prov in filtered_sigs if prov != PROVENANCE_SAMPLE]
    sig_count = len(filtered_sigs)
    signals_out = [
        StateLiveSignalOut(
            signal_id=s.signal_id,
            scraper_code=s.scraper_code,
            signal_type=s.signal_type,
            title=s.title,
            title_en=(s.raw_metadata_json or {}).get("title_en"),
            title_hi=(s.raw_metadata_json or {}).get("title_hi"),
            summary=s.summary,
            ministry_or_agency=s.ministry_or_agency,
            amount_inr=s.amount_inr,
            severity_or_tag=s.severity_or_tag,
            published_at=s.published_at,
            scraped_at=s.scraped_at,
            source_url=s.source_url,
            data_provenance=prov,
        )
        for s, prov in filtered_sigs[:10]
    ]

    # 6. Phase 10.4 Live RBI Weekly SDL Borrowing Yields for this state
    y_stmt = (
        select(SovereignYieldAuction)
        .where(
            SovereignYieldAuction.instrument_category == "SDL",
            SovereignYieldAuction.state.ilike(clean_state),
        )
        .order_by(
            SovereignYieldAuction.auction_date.desc().nullslast(),
            SovereignYieldAuction.created_at.desc(),
        )
        .limit(12)
    )
    if not settings.samples_allowed:
        y_stmt = y_stmt.where(SovereignYieldAuction.data_provenance != PROVENANCE_SAMPLE)
    y_rows = (await db.execute(y_stmt)).scalars().all()
    borrowing_yields_out: StateBorrowingYieldSummaryOut | None = None
    if y_rows:
        y_yields = [r.cut_off_yield_pct for r in y_rows if r.cut_off_yield_pct is not None]
        y_spreads = [r.spread_over_gsec_bps for r in y_rows if r.spread_over_gsec_bps is not None]
        y_bench = next((r.benchmark_gsec_10y_yield_pct for r in y_rows if r.benchmark_gsec_10y_yield_pct is not None), None)
        y_prov = (
            PROVENANCE_OFFICIAL
            if any(r.data_provenance == PROVENANCE_OFFICIAL for r in y_rows)
            else y_rows[0].data_provenance
        )
        borrowing_yields_out = StateBorrowingYieldSummaryOut(
            auction_count=len(y_rows),
            total_sdl_raised_inr=sum((r.accepted_amount_inr or Decimal("0") for r in y_rows), Decimal("0")),
            latest_cut_off_yield_pct=y_yields[0] if y_yields else None,
            avg_cut_off_yield_pct=round(sum(y_yields) / len(y_yields), 4) if y_yields else None,
            benchmark_10y_gsec_yield_pct=y_bench,
            latest_spread_bps=y_spreads[0] if y_spreads else None,
            avg_spread_bps=round(sum(y_spreads) / len(y_spreads), 1) if y_spreads else None,
            latest_auction_date=next((r.auction_date for r in y_rows if r.auction_date is not None), None),
            data_provenance=y_prov,
            recent_auctions=[
                StateBorrowingAuctionItemOut(
                    auction_ref_no=r.auction_ref_no,
                    security_name=r.security_name,
                    auction_date=r.auction_date,
                    tenor_years=r.tenor_years,
                    accepted_amount_inr=r.accepted_amount_inr,
                    cut_off_yield_pct=r.cut_off_yield_pct,
                    spread_over_gsec_bps=r.spread_over_gsec_bps,
                    bid_cover_ratio=r.bid_cover_ratio,
                    source_url=r.source_url,
                    data_provenance=r.data_provenance,
                )
                for r in y_rows[:6]
            ],
        )

    canonical_state = fc_rows[0].state if fc_rows else clean_state
    return StateIntelligenceResponse(
        state=canonical_state,
        fiscal_year=selected_fy,
        fc_devolution=fc_out,
        workforce=wf_out,
        tender_count=int(t_agg[0] or 0),
        tender_total_value_inr=Decimal(str(t_agg[1] or 0)),
        tenders=tenders_out,
        project_count=int(p_agg[0] or 0),
        project_total_budget_inr=Decimal(str(p_agg[1] or 0)),
        projects=projects_out,
        signals_count=sig_count,
        signals=signals_out,
        workforce_provenance=classify_workforce_collection_provenance(wf_rows),
        borrowing_yields=borrowing_yields_out,
    )


@api_v1_router.get("/entities/{entity_id}/diffs", response_model=EntityDiffResponse, tags=["diffs"])
async def get_entity_diffs(
    entity_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> EntityDiffResponse:
    ver_rows = (
        await db.execute(
            select(DocumentVersion, RawDocument.source_url, RawDocument.s3_key)
            .join(RawDocument, DocumentVersion.doc_id == RawDocument.doc_id)
            .where(DocumentVersion.parent_entity_id == entity_id)
            .order_by(DocumentVersion.version_num.asc())
        )
    ).all()

    link_rows = (
        await db.execute(
            select(EntityLink).where(
                or_(EntityLink.from_id == entity_id, EntityLink.to_id == entity_id)
            )
        )
    ).scalars().all()

    versions_out: list[DocumentVersionOut] = []
    prev_extracted: dict | None = None
    for ver, source_url, s3_key in ver_rows:
        diff_summary = ver.diff_summary_json
        if diff_summary is None and prev_extracted is not None:
            diff_summary = compute_version_diff(prev_extracted, ver.extracted_json or {})
        versions_out.append(
            DocumentVersionOut(
                version_id=ver.version_id,
                parent_entity_type=ver.parent_entity_type,
                parent_entity_id=ver.parent_entity_id,
                version_num=ver.version_num,
                doc_id=ver.doc_id,
                source_url=source_url,
                s3_key=s3_key,
                extracted_json=ver.extracted_json or {},
                diff_summary_json=diff_summary,
                published_at=ver.published_at,
            )
        )
        prev_extracted = ver.extracted_json or {}

    return EntityDiffResponse(
        entity_id=entity_id,
        version_count=len(versions_out),
        versions=versions_out,
        links=[EntityLinkOut.model_validate(lk) for lk in link_rows],
    )


@api_v1_router.get("/system/sources", response_model=SystemSourcesResponse, tags=["system"])
async def get_system_sources(db: AsyncSession = Depends(get_db)) -> SystemSourcesResponse:
    cache_key = "govconnect:v1:system_sources"
    cached = await cache_get_json(cache_key)
    if cached is not None:
        return SystemSourcesResponse(**{**cached, "cached": True})

    sources = (await db.execute(select(Source).order_by(Source.source_code.asc()))).scalars().all()

    table_counts: dict[str, int] = {}
    for name, model in (
        ("sources", Source),
        ("geo_regions", GeoRegion),
        ("departments", Department),
        ("raw_documents", RawDocument),
        ("tenders", Tender),
        ("document_versions", DocumentVersion),
        ("projects", Project),
        ("official_directory", OfficialDirectory),
        ("ogd_records", OgdRecord),
        ("entity_links", EntityLink),
        ("search_chunks", SearchChunk),
        ("watchlists", Watchlist),
        ("watchlist_alerts", WatchlistAlert),
        ("issue_reports", IssueReport),
        ("api_keys", ApiKey),
        ("webhook_deliveries", WebhookDelivery),
        ("pipeline_runs", PipelineRun),
        ("fiscal_flows", FiscalFlow),
        ("public_debt_instruments", PublicDebtInstrument),
        ("disbursement_tranches", DisbursementTranche),
        ("state_fiscal_transfers", StateFiscalTransfer),
        ("workforce_strength", WorkforceStrength),
        ("pay_pension_outflows", PayPensionOutflow),
        ("public_posting_circulars", PublicPostingCircular),
        ("scraped_signals", ScrapedSignal),
        ("scraper_runs", ScraperRun),
        ("contractors", Contractor),
        ("contract_awards", ContractAward),
        ("debarment_orders", DebarmentOrder),
        ("district_works", DistrictWork),
        ("environmental_clearances", EnvironmentalClearance),
        ("land_gazette_notices", LandGazetteNotice),
        ("sovereign_yield_auctions", SovereignYieldAuction),
    ):
        cnt = (await db.execute(select(func.count()).select_from(model))).scalar_one()
        table_counts[name] = int(cnt or 0)

    response = SystemSourcesResponse(
        cached=False,
        table_counts=table_counts,
        sources=[SourceHealthOut.model_validate(s) for s in sources],
    )
    await cache_set_json(cache_key, response.model_dump(mode="json"), ttl_seconds=120)
    return response
