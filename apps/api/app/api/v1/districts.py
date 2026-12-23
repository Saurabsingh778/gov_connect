"""Phase 10.3 FastAPI v1 routes for District Drill-Down & Environmental/Land Clearances."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import enforce_optional_key_scope
from app.core.config import settings
from app.db.models import (
    DistrictWork,
    EnvironmentalClearance,
    GeoRegion,
    LandGazetteNotice,
    Project,
    Tender,
)
from app.db.session import get_db
from app.schemas.districts import (
    BottleneckPipelineItem,
    BottleneckPipelineResponse,
    ClearancesListResponse,
    DistrictClearanceOverviewResponse,
    DistrictSummaryItem,
    DistrictWorkOut,
    DistrictWorksListResponse,
    EnvironmentalClearanceOut,
    LandGazetteNoticeOut,
    LandGazettesListResponse,
    StateDistrictDrilldownResponse,
)
from services.scrapers.districts_clearances import compute_bottleneck_pipeline

districts_router = APIRouter(tags=["districts", "clearances"])


def _provenance_clause(model: Any) -> list[Any]:
    if not settings.samples_allowed:
        return [model.data_provenance != "SAMPLE"]
    return []


@districts_router.get(
    "/districts/overview",
    response_model=DistrictClearanceOverviewResponse,
)
async def get_districts_overview(
    db: AsyncSession = Depends(get_db),
) -> DistrictClearanceOverviewResponse:
    """Platform-wide KPIs for 780+ LGD Districts, PMGSY/MPLADS/eGramSwaraj works, PARIVESH & NHAI 3A/3D."""
    total_lgd_districts = int(
        (await db.execute(select(func.count()).select_from(GeoRegion).where(GeoRegion.level == "DISTRICT"))).scalar_one() or 0
    )

    works = (await db.execute(select(DistrictWork).where(*_provenance_clause(DistrictWork)))).scalars().all()
    clearances = (
        await db.execute(select(EnvironmentalClearance).where(*_provenance_clause(EnvironmentalClearance)))
    ).scalars().all()
    notices = (
        await db.execute(select(LandGazetteNotice).where(*_provenance_clause(LandGazetteNotice)))
    ).scalars().all()

    scheme_counts: dict[str, int] = {}
    dist_set: set[tuple[str, str]] = set()
    total_sanc = Decimal("0")
    utils: list[float] = []
    official_cnt = 0
    sample_cnt = 0

    for w in works:
        scheme_counts[w.scheme] = scheme_counts.get(w.scheme, 0) + 1
        dist_set.add((w.state.lower(), w.district.lower()))
        if w.sanctioned_amount_inr:
            total_sanc += w.sanctioned_amount_inr
        if w.utilization_pct is not None:
            utils.append(w.utilization_pct)
        if w.data_provenance == "OFFICIAL":
            official_cnt += 1
        elif w.data_provenance == "SAMPLE":
            sample_cnt += 1

    stage_counts: dict[str, int] = {}
    stalled_cnt = 0
    for c in clearances:
        stage_counts[c.stage] = stage_counts.get(c.stage, 0) + 1
        if c.is_stalled:
            stalled_cnt += 1
        if c.data_provenance == "OFFICIAL":
            official_cnt += 1
        elif c.data_provenance == "SAMPLE":
            sample_cnt += 1

    sec_3a = 0
    sec_3d = 0
    for n in notices:
        if n.section_type == "NH_ACT_3A":
            sec_3a += 1
        elif n.section_type == "NH_ACT_3D":
            sec_3d += 1
        if n.data_provenance == "OFFICIAL":
            official_cnt += 1
        elif n.data_provenance == "SAMPLE":
            sample_cnt += 1

    return DistrictClearanceOverviewResponse(
        total_lgd_districts=total_lgd_districts,
        districts_with_works=len(dist_set),
        total_district_works=len(works),
        total_works_sanctioned_inr=total_sanc,
        avg_utilization_pct=round(sum(utils) / len(utils), 1) if utils else None,
        total_clearances=len(clearances),
        stalled_clearances=stalled_cnt,
        total_land_gazettes=len(notices),
        section_3a_count=sec_3a,
        section_3d_count=sec_3d,
        official_records=official_cnt,
        sample_records=sample_cnt,
        scheme_breakdown=scheme_counts,
        stage_breakdown=stage_counts,
        generated_at=datetime.now(timezone.utc),
    )


@districts_router.get(
    "/districts/by-state/{state_name}",
    response_model=StateDistrictDrilldownResponse,
)
async def get_districts_by_state(
    state_name: str,
    q: str | None = Query(default=None),
    active_only: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> StateDistrictDrilldownResponse:
    """780+ District drill-down for a given state combining LGD districts with works, tenders, projects, clearances & land notices."""
    clean_state = state_name.strip()

    state_geo = (
        await db.execute(
            select(GeoRegion).where(GeoRegion.level == "STATE", GeoRegion.name.ilike(clean_state)).limit(1)
        )
    ).scalar_one_or_none()

    lgd_districts: list[GeoRegion] = []
    if state_geo is not None:
        lgd_districts = list(
            (
                await db.execute(
                    select(GeoRegion)
                    .where(GeoRegion.level == "DISTRICT", GeoRegion.state_lgd_code == state_geo.lgd_code)
                    .order_by(GeoRegion.name.asc())
                )
            ).scalars().all()
        )

    works = (
        await db.execute(
            select(DistrictWork).where(DistrictWork.state.ilike(clean_state), *_provenance_clause(DistrictWork))
        )
    ).scalars().all()
    clearances = (
        await db.execute(
            select(EnvironmentalClearance).where(
                EnvironmentalClearance.state.ilike(clean_state), *_provenance_clause(EnvironmentalClearance)
            )
        )
    ).scalars().all()
    notices = (
        await db.execute(
            select(LandGazetteNotice).where(
                LandGazetteNotice.state.ilike(clean_state), *_provenance_clause(LandGazetteNotice)
            )
        )
    ).scalars().all()
    tenders = (await db.execute(select(Tender).where(Tender.state.ilike(clean_state)))).scalars().all()
    projects = (await db.execute(select(Project).where(Project.state.ilike(clean_state)))).scalars().all()

    by_dist: dict[str, dict[str, Any]] = {}
    for reg in lgd_districts:
        key = reg.name.strip().lower()
        by_dist[key] = {
            "district": reg.name.strip(),
            "lgd_code": reg.lgd_code,
            "state": state_geo.name if state_geo else clean_state,
            "works_count": 0,
            "pmgsy_count": 0,
            "mplads_count": 0,
            "egramswaraj_count": 0,
            "sanctioned_works_inr": Decimal("0"),
            "expenditure_works_inr": Decimal("0"),
            "utils": [],
            "tenders_count": 0,
            "projects_count": 0,
            "clearances_count": 0,
            "stalled_clearances_count": 0,
            "land_gazettes_count": 0,
        }

    def _get_bucket(dist_name: str | None) -> dict[str, Any] | None:
        if not dist_name or not dist_name.strip():
            return None
        d = dist_name.strip()
        k = d.lower()
        if k not in by_dist:
            by_dist[k] = {
                "district": d,
                "lgd_code": None,
                "state": state_geo.name if state_geo else clean_state,
                "works_count": 0,
                "pmgsy_count": 0,
                "mplads_count": 0,
                "egramswaraj_count": 0,
                "sanctioned_works_inr": Decimal("0"),
                "expenditure_works_inr": Decimal("0"),
                "utils": [],
                "tenders_count": 0,
                "projects_count": 0,
                "clearances_count": 0,
                "stalled_clearances_count": 0,
                "land_gazettes_count": 0,
            }
        return by_dist[k]

    total_sanc = Decimal("0")
    for w in works:
        if w.sanctioned_amount_inr:
            total_sanc += w.sanctioned_amount_inr
        b = _get_bucket(w.district)
        if b:
            b["works_count"] += 1
            if w.scheme == "PMGSY":
                b["pmgsy_count"] += 1
            elif w.scheme == "MPLADS":
                b["mplads_count"] += 1
            elif w.scheme == "EGRAMSWARAJ":
                b["egramswaraj_count"] += 1
            if w.sanctioned_amount_inr:
                b["sanctioned_works_inr"] += w.sanctioned_amount_inr
            if w.expenditure_inr:
                b["expenditure_works_inr"] += w.expenditure_inr
            if w.utilization_pct is not None:
                b["utils"].append(w.utilization_pct)

    for c in clearances:
        b = _get_bucket(c.district)
        if b:
            b["clearances_count"] += 1
            if c.is_stalled:
                b["stalled_clearances_count"] += 1

    for n in notices:
        b = _get_bucket(n.district)
        if b:
            b["land_gazettes_count"] += 1

    for t in tenders:
        b = _get_bucket(t.district)
        if b:
            b["tenders_count"] += 1

    for p in projects:
        b = _get_bucket(p.district)
        if b:
            b["projects_count"] += 1

    items: list[DistrictSummaryItem] = []
    active_cnt = 0
    for b in by_dist.values():
        activity = (
            b["works_count"]
            + b["tenders_count"]
            + b["projects_count"]
            + b["clearances_count"]
            + b["land_gazettes_count"]
        )
        if activity > 0:
            active_cnt += 1
        if active_only and activity == 0:
            continue
        if q and q.strip().lower() not in b["district"].lower():
            continue
        utils = b["utils"]
        items.append(
            DistrictSummaryItem(
                district=b["district"],
                lgd_code=b["lgd_code"],
                state=b["state"],
                works_count=b["works_count"],
                pmgsy_count=b["pmgsy_count"],
                mplads_count=b["mplads_count"],
                egramswaraj_count=b["egramswaraj_count"],
                sanctioned_works_inr=b["sanctioned_works_inr"],
                expenditure_works_inr=b["expenditure_works_inr"],
                avg_utilization_pct=round(sum(utils) / len(utils), 1) if utils else None,
                tenders_count=b["tenders_count"],
                projects_count=b["projects_count"],
                clearances_count=b["clearances_count"],
                stalled_clearances_count=b["stalled_clearances_count"],
                land_gazettes_count=b["land_gazettes_count"],
            )
        )

    items.sort(
        key=lambda d: (
            -(d.works_count + d.clearances_count + d.land_gazettes_count + d.tenders_count + d.projects_count),
            -float(d.sanctioned_works_inr),
            d.district.lower(),
        )
    )

    return StateDistrictDrilldownResponse(
        state=state_geo.name if state_geo else clean_state,
        total_lgd_districts=len(lgd_districts) or len(by_dist),
        active_districts=active_cnt,
        total_works=len(works),
        total_sanctioned_inr=total_sanc,
        total_clearances=len(clearances),
        stalled_clearances=sum(1 for c in clearances if c.is_stalled),
        total_land_gazettes=len(notices),
        districts=items,
    )


@districts_router.get(
    "/districts/works",
    response_model=DistrictWorksListResponse,
)
async def list_district_works(
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    scheme: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> DistrictWorksListResponse:
    """List PMGSY, MPLADS, and eGramSwaraj district-level public works."""
    stmt = select(DistrictWork).where(*_provenance_clause(DistrictWork))
    if state:
        stmt = stmt.where(DistrictWork.state.ilike(state.strip()))
    if district:
        stmt = stmt.where(DistrictWork.district.ilike(f"%{district.strip()}%"))
    if scheme:
        stmt = stmt.where(DistrictWork.scheme == scheme.strip().upper())
    if status:
        stmt = stmt.where(DistrictWork.status == status.strip().upper())
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                DistrictWork.title.ilike(pat),
                DistrictWork.district.ilike(pat),
                DistrictWork.work_ref_no.ilike(pat),
            )
        )
    rows = (await db.execute(stmt.order_by(DistrictWork.sanctioned_amount_inr.desc().nullslast()).limit(limit))).scalars().all()
    return DistrictWorksListResponse(
        total=len(rows),
        items=[DistrictWorkOut.model_validate(r) for r in rows],
    )


@districts_router.get(
    "/clearances",
    response_model=ClearancesListResponse,
)
async def list_clearances(
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    clearance_type: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    stalled_only: bool = Query(default=False),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> ClearancesListResponse:
    """List PARIVESH Environmental, Forest, CRZ, and Wildlife clearances with stall tracking."""
    stmt = select(EnvironmentalClearance).where(*_provenance_clause(EnvironmentalClearance))
    if state:
        stmt = stmt.where(EnvironmentalClearance.state.ilike(state.strip()))
    if district:
        stmt = stmt.where(EnvironmentalClearance.district.ilike(f"%{district.strip()}%"))
    if clearance_type:
        stmt = stmt.where(EnvironmentalClearance.clearance_type == clearance_type.strip().upper())
    if stage:
        stmt = stmt.where(EnvironmentalClearance.stage == stage.strip().upper())
    if stalled_only:
        stmt = stmt.where(EnvironmentalClearance.is_stalled.is_(True))
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                EnvironmentalClearance.project_name.ilike(pat),
                EnvironmentalClearance.proposal_no.ilike(pat),
                EnvironmentalClearance.highway_or_project_code.ilike(pat),
            )
        )
    rows = (
        await db.execute(
            stmt.order_by(
                EnvironmentalClearance.is_stalled.desc(),
                EnvironmentalClearance.stall_days.desc().nullslast(),
            ).limit(limit)
        )
    ).scalars().all()
    return ClearancesListResponse(
        total=len(rows),
        stalled_count=sum(1 for r in rows if r.is_stalled),
        items=[EnvironmentalClearanceOut.model_validate(r) for r in rows],
    )


@districts_router.get(
    "/clearances/land-gazettes",
    response_model=LandGazettesListResponse,
)
async def list_land_gazettes(
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    section_type: str | None = Query(default=None),
    highway_code: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> LandGazettesListResponse:
    """List NHAI / MoRTH Section 3A / 3D / 3G & RFCTLARR land acquisition gazette notices."""
    stmt = select(LandGazetteNotice).where(*_provenance_clause(LandGazetteNotice))
    if state:
        stmt = stmt.where(LandGazetteNotice.state.ilike(state.strip()))
    if district:
        stmt = stmt.where(LandGazetteNotice.district.ilike(f"%{district.strip()}%"))
    if section_type:
        stmt = stmt.where(LandGazetteNotice.section_type == section_type.strip().upper())
    if highway_code:
        stmt = stmt.where(LandGazetteNotice.highway_or_project_code.ilike(f"%{highway_code.strip()}%"))
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                LandGazetteNotice.title.ilike(pat),
                LandGazetteNotice.gazette_ref_no.ilike(pat),
                LandGazetteNotice.highway_or_project_code.ilike(pat),
            )
        )
    rows = (
        await db.execute(stmt.order_by(LandGazetteNotice.published_date.desc().nullslast()).limit(limit))
    ).scalars().all()
    return LandGazettesListResponse(
        total=len(rows),
        items=[LandGazetteNoticeOut.model_validate(r) for r in rows],
    )


@districts_router.get(
    "/clearances/bottlenecks",
    response_model=BottleneckPipelineResponse,
)
async def get_clearance_bottlenecks(
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> BottleneckPipelineResponse:
    """End-to-end Clearance Stage -> Land Gazette (3A/3D) -> CPPP Tender -> Capex Project bottleneck tracker."""
    c_stmt = select(EnvironmentalClearance).where(*_provenance_clause(EnvironmentalClearance))
    n_stmt = select(LandGazetteNotice).where(*_provenance_clause(LandGazetteNotice))
    t_stmt = select(Tender)
    p_stmt = select(Project)

    if state:
        st = state.strip()
        c_stmt = c_stmt.where(EnvironmentalClearance.state.ilike(st))
        n_stmt = n_stmt.where(LandGazetteNotice.state.ilike(st))
        t_stmt = t_stmt.where(Tender.state.ilike(st))
        p_stmt = p_stmt.where(Project.state.ilike(st))

    clrs = [
        {
            "proposal_no": c.proposal_no,
            "project_name": c.project_name,
            "highway_or_project_code": c.highway_or_project_code,
            "state": c.state,
            "district": c.district,
            "stage": c.stage,
            "is_stalled": c.is_stalled,
            "stall_days": c.stall_days,
            "project_cost_inr": c.project_cost_inr,
        }
        for c in (await db.execute(c_stmt)).scalars().all()
    ]
    notices = [
        {
            "gazette_ref_no": n.gazette_ref_no,
            "title": n.title,
            "section_type": n.section_type,
            "highway_or_project_code": n.highway_or_project_code,
            "state": n.state,
            "district": n.district,
        }
        for n in (await db.execute(n_stmt)).scalars().all()
    ]
    tenders = [
        {
            "official_ref_no": t.official_ref_no,
            "title": t.title,
            "state": t.state,
            "district": t.district,
        }
        for t in (await db.execute(t_stmt.limit(500))).scalars().all()
    ]
    projects = [
        {
            "official_project_code": p.official_project_code,
            "name": p.name,
            "state": p.state,
            "district": p.district,
            "status": p.status,
            "sanctioned_budget_inr": p.sanctioned_budget_inr,
        }
        for p in (await db.execute(p_stmt.limit(500))).scalars().all()
    ]

    raw_pipelines = compute_bottleneck_pipeline(clrs, notices, tenders, projects)
    if district:
        d_low = district.strip().lower()
        raw_pipelines = [p for p in raw_pipelines if d_low in str(p.get("district") or "").lower()]

    items = [BottleneckPipelineItem(**p) for p in raw_pipelines]
    return BottleneckPipelineResponse(
        total=len(items),
        stalled_count=sum(1 for it in items if it.bottleneck_stage in ("CLEARANCE_STALLED", "LAND_ACQUISITION_PENDING")),
        items=items,
    )


@districts_router.get("/exports/districts")
async def export_districts_and_clearances(
    request: Request,
    dataset: str = Query(default="works", pattern="^(works|clearances|land_gazettes)$"),
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    state: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Open Data CSV/JSON export for Phase 10.3 district works, PARIVESH clearances, and land gazettes."""
    await enforce_optional_key_scope(request, db, "read:exports")

    rows_data: list[dict[str, Any]] = []
    if dataset == "works":
        stmt = select(DistrictWork).where(*_provenance_clause(DistrictWork))
        if state:
            stmt = stmt.where(DistrictWork.state.ilike(state.strip()))
        for r in (await db.execute(stmt.limit(1000))).scalars().all():
            rows_data.append({
                "work_ref_no": r.work_ref_no,
                "scheme": r.scheme,
                "state": r.state,
                "district": r.district,
                "district_lgd_code": r.district_lgd_code or "",
                "title": r.title,
                "sector": r.sector,
                "sanctioned_amount_inr": str(r.sanctioned_amount_inr or ""),
                "expenditure_inr": str(r.expenditure_inr or ""),
                "utilization_pct": r.utilization_pct if r.utilization_pct is not None else "",
                "status": r.status,
                "data_provenance": r.data_provenance,
                "source_url": r.source_url or "",
            })
    elif dataset == "clearances":
        stmt = select(EnvironmentalClearance).where(*_provenance_clause(EnvironmentalClearance))
        if state:
            stmt = stmt.where(EnvironmentalClearance.state.ilike(state.strip()))
        for r in (await db.execute(stmt.limit(1000))).scalars().all():
            rows_data.append({
                "proposal_no": r.proposal_no,
                "clearance_type": r.clearance_type,
                "project_name": r.project_name,
                "highway_or_project_code": r.highway_or_project_code or "",
                "state": r.state,
                "district": r.district or "",
                "stage": r.stage,
                "is_stalled": r.is_stalled,
                "stall_days": r.stall_days if r.stall_days is not None else "",
                "forest_area_ha": r.forest_area_ha if r.forest_area_ha is not None else "",
                "data_provenance": r.data_provenance,
                "source_url": r.source_url or "",
            })
    else:
        stmt = select(LandGazetteNotice).where(*_provenance_clause(LandGazetteNotice))
        if state:
            stmt = stmt.where(LandGazetteNotice.state.ilike(state.strip()))
        for r in (await db.execute(stmt.limit(1000))).scalars().all():
            rows_data.append({
                "gazette_ref_no": r.gazette_ref_no,
                "section_type": r.section_type,
                "highway_or_project_code": r.highway_or_project_code or "",
                "title": r.title,
                "state": r.state,
                "district": r.district or "",
                "villages_count": r.villages_count if r.villages_count is not None else "",
                "land_area_ha": r.land_area_ha if r.land_area_ha is not None else "",
                "published_date": r.published_date.isoformat() if r.published_date else "",
                "data_provenance": r.data_provenance,
                "source_url": r.source_url or "",
            })

    if format == "json":
        return Response(
            content=json.dumps({"dataset": dataset, "count": len(rows_data), "items": rows_data}, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="govconnect_{dataset}.json"'},
        )

    buf = io.StringIO()
    if rows_data:
        writer = csv.DictWriter(buf, fieldnames=list(rows_data[0].keys()))
        writer.writeheader()
        writer.writerows(rows_data)
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="govconnect_{dataset}.csv"'},
    )
