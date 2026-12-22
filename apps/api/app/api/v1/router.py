"""GovConnect API v1 Routes.

Provides fast paginated search & multi-facet filtering, geospatial aggregations,
entity version history & diffs, and source health / freshness monitoring.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_get_json, cache_set_json
from app.db.models import (
    ApiKey,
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
    SystemSourcesResponse,
    TenderDetailOut,
    TenderOut,
)
from services.diff_engine.diff_calculator import compute_version_diff

from app.api.v1.documents import documents_router
from app.api.v1.developer import developer_router
from app.api.v1.finance import finance_router
from app.api.v1.intelligence import intelligence_router
from app.api.v1.scrapers import scrapers_router
from app.api.v1.workforce import workforce_router

api_v1_router = APIRouter()
api_v1_router.include_router(intelligence_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(developer_router)
api_v1_router.include_router(finance_router)
api_v1_router.include_router(workforce_router)
api_v1_router.include_router(scrapers_router)


@api_v1_router.get("/tenders", response_model=PaginatedResponse[TenderOut], tags=["tenders"])
async def list_tenders(
    q: str | None = Query(default=None, description="Search title or official reference number"),
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    status: str | None = Query(default=None),
    department_id: uuid.UUID | None = Query(default=None),
    min_value: Decimal | None = Query(default=None, ge=0),
    max_value: Decimal | None = Query(default=None, ge=0),
    sort: Literal["newest", "value_desc", "closing_soon"] = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TenderOut]:
    stmt = select(Tender, Department.name.label("dept_name")).outerjoin(
        Department, Tender.department_id == Department.department_id
    )
    count_stmt = select(func.count(Tender.tender_id))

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
        )
        for t, dept_name in rows
    ]
    return PaginatedResponse[TenderOut](total=total, page=page, page_size=page_size, items=items)


@api_v1_router.get("/tenders/{tender_id}", response_model=TenderDetailOut, tags=["tenders"])
async def get_tender_detail(tender_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> TenderDetailOut:
    row = (
        await db.execute(
            select(Tender, Department.name.label("dept_name"))
            .outerjoin(Department, Tender.department_id == Department.department_id)
            .where(Tender.tender_id == tender_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Tender not found")

    t, dept_name = row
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
