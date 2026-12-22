"""GovConnect Phase 8 API Routes: DPDP-Compliant Public Employee & Workforce Strength Intelligence."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.developer import serialize_records_to_csv
from app.api.v1.finance import normalize_fy
from app.db.models import (
    Department,
    EntityLink,
    FiscalFlow,
    OfficialDirectory,
    PayPensionOutflow,
    PublicPostingCircular,
    WorkforceStrength,
)
from app.db.session import get_db
from app.schemas.api import PaginatedResponse
from app.schemas.workforce import (
    GroupStrengthSummary,
    NodalOfficerOut,
    PayPensionOutflowOut,
    PayPensionResponse,
    PayPensionTrendPoint,
    PostingCircularOut,
    WorkforceComparisonItem,
    WorkforceComparisonResponse,
    WorkforceOverviewResponse,
    WorkforceStrengthOut,
)
from services.connectors.provenance import (
    PROVENANCE_OFFICIAL,
    classify_workforce_collection_provenance,
    classify_workforce_row_provenance,
)
from services.connectors.wave6.workforce_connector import WORKFORCE_FISCAL_YEARS

workforce_router = APIRouter()


@workforce_router.get("/workforce/overview", response_model=WorkforceOverviewResponse, tags=["workforce"])
async def get_workforce_overview(
    fy: str | None = Query(default=None, description="Fiscal year (e.g. FY2026-27)"),
    entity_level: Literal["ALL", "CENTRAL_MINISTRY", "STATE_CADRE"] = Query(default="CENTRAL_MINISTRY"),
    db: AsyncSession = Depends(get_db),
) -> WorkforceOverviewResponse:
    """Return sanctioned vs. filled vs. vacant KPIs, Group A/B/C breakdown, pay/pension share & top vacant ministries."""
    requested_fy = normalize_fy(fy, default="FY2026-27")
    fy_rows = (
        await db.execute(select(distinct(WorkforceStrength.fiscal_year)).order_by(WorkforceStrength.fiscal_year.desc()))
    ).scalars().all()
    available_fys = list(fy_rows) if fy_rows else list(reversed(WORKFORCE_FISCAL_YEARS))
    selected_fy = requested_fy if requested_fy in available_fys else available_fys[0]

    stmt = select(WorkforceStrength).where(WorkforceStrength.fiscal_year == selected_fy)
    if entity_level != "ALL":
        stmt = stmt.where(WorkforceStrength.entity_level == entity_level)
    rows = (await db.execute(stmt)).scalars().all()

    total_sanctioned = sum(r.sanctioned_strength for r in rows)
    total_filled = sum(r.filled_strength for r in rows)
    total_vacant = sum(r.vacant_strength for r in rows)
    overall_vac_pct = round((total_vacant / total_sanctioned) * 100.0, 2) if total_sanctioned else 0.0

    # Group A/B/C aggregation
    grp_map: dict[str, dict[str, Decimal | int]] = {}
    for r in rows:
        bucket = grp_map.setdefault(
            r.service_group,
            {"sanctioned": 0, "filled": 0, "vacant": 0, "pay": Decimal(0)},
        )
        bucket["sanctioned"] = int(bucket["sanctioned"]) + r.sanctioned_strength
        bucket["filled"] = int(bucket["filled"]) + r.filled_strength
        bucket["vacant"] = int(bucket["vacant"]) + r.vacant_strength
        bucket["pay"] = Decimal(str(bucket["pay"])) + (r.pay_and_allowances_inr or Decimal(0))

    group_breakdown = []
    for grp in ("GROUP_A", "GROUP_B", "GROUP_C"):
        if grp not in grp_map:
            continue
        b = grp_map[grp]
        sanc = int(b["sanctioned"])
        vac = int(b["vacant"])
        group_breakdown.append(
            GroupStrengthSummary(
                service_group=grp,
                sanctioned_strength=sanc,
                filled_strength=int(b["filled"]),
                vacant_strength=vac,
                vacancy_rate_pct=round((vac / sanc) * 100.0, 2) if sanc else 0.0,
                pay_and_allowances_inr=Decimal(str(b["pay"])),
            )
        )

    # Aggregate by ministry/state for top vacant & top filled cards
    entity_totals: dict[tuple[str, str, str], dict[str, object]] = {}
    for r in rows:
        key = (r.entity_level, r.ministry_or_state, r.department_name)
        item = entity_totals.setdefault(
            key,
            {
                "sample": r,
                "sanctioned": 0,
                "filled": 0,
                "vacant": 0,
                "pay": Decimal(0),
            },
        )
        item["sanctioned"] = int(item["sanctioned"]) + r.sanctioned_strength
        item["filled"] = int(item["filled"]) + r.filled_strength
        item["vacant"] = int(item["vacant"]) + r.vacant_strength
        item["pay"] = Decimal(str(item["pay"])) + (r.pay_and_allowances_inr or Decimal(0))

    aggregated_entities: list[WorkforceStrengthOut] = []
    for (_, ministry, dept_name), vals in entity_totals.items():
        sample: WorkforceStrength = vals["sample"]  # type: ignore[assignment]
        sanc = int(vals["sanctioned"])
        filled = int(vals["filled"])
        vac = int(vals["vacant"])
        aggregated_entities.append(
            WorkforceStrengthOut(
                strength_id=sample.strength_id,
                fiscal_year=selected_fy,
                entity_level=sample.entity_level,
                ministry_or_state=ministry,
                department_name=dept_name,
                demand_no=sample.demand_no,
                service_group="ALL",
                sanctioned_strength=sanc,
                filled_strength=filled,
                vacant_strength=vac,
                vacancy_rate_pct=round((vac / sanc) * 100.0, 2) if sanc else 0.0,
                pay_and_allowances_inr=Decimal(str(vals["pay"])),
                as_of_date=sample.as_of_date,
                notes=sample.notes,
                data_provenance=classify_workforce_row_provenance(notes=sample.notes),
            )
        )

    top_vacant = sorted(aggregated_entities, key=lambda x: x.vacant_strength, reverse=True)[:6]
    top_filled = sorted(aggregated_entities, key=lambda x: x.filled_strength, reverse=True)[:6]

    # Pay & Pension snapshot for the selected FY
    pp_rows = (
        await db.execute(select(PayPensionOutflow).where(PayPensionOutflow.fiscal_year == selected_fy))
    ).scalars().all()
    total_pay = sum(
        (p.amount_inr for p in pp_rows if p.component_type == "PAY_AND_ALLOWANCES"),
        Decimal(0),
    )
    total_pensions = sum(
        (p.amount_inr for p in pp_rows if p.component_type in ("CIVIL_PENSION", "DEFENCE_PENSION", "RAILWAY_PENSION")),
        Decimal(0),
    )
    rev_exp = pp_rows[0].revenue_expenditure_inr if pp_rows else Decimal(0)
    combined_share = round(float((total_pay + total_pensions) / rev_exp * Decimal(100)), 2) if rev_exp > 0 else 0.0

    total_circulars = int((await db.execute(select(func.count(PublicPostingCircular.circular_id)))).scalar_one() or 0)
    total_nodal = int(
        (
            await db.execute(
                select(func.count(OfficialDirectory.record_id)).where(OfficialDirectory.posting_type.is_not(None))
            )
        ).scalar_one()
        or 0
    )

    return WorkforceOverviewResponse(
        fiscal_year=selected_fy,
        entity_level=entity_level,
        available_fiscal_years=available_fys,
        total_sanctioned=total_sanctioned,
        total_filled=total_filled,
        total_vacant=total_vacant,
        overall_vacancy_rate_pct=overall_vac_pct,
        total_pay_and_allowances_inr=total_pay,
        total_pensions_inr=total_pensions,
        combined_share_of_rev_exp_pct=combined_share,
        total_posting_circulars=total_circulars,
        total_nodal_officers=total_nodal,
        group_breakdown=group_breakdown,
        top_vacant_entities=top_vacant,
        top_filled_entities=top_filled,
        official_disclosures_count=sum(
            1 for r in rows if classify_workforce_row_provenance(notes=r.notes) == PROVENANCE_OFFICIAL
        ),
        data_provenance=classify_workforce_collection_provenance(rows),
    )


@workforce_router.get("/workforce/strength", response_model=PaginatedResponse[WorkforceStrengthOut], tags=["workforce"])
async def list_workforce_strength(
    fy: str | None = Query(default="FY2026-27"),
    entity_level: str | None = Query(default=None, description="CENTRAL_MINISTRY or STATE_CADRE"),
    ministry_or_state: str | None = Query(default=None),
    service_group: str | None = Query(default=None, description="GROUP_A, GROUP_B, GROUP_C"),
    q: str | None = Query(default=None),
    sort: Literal["sanctioned_desc", "vacant_desc", "vacancy_rate_desc", "name_asc"] = Query(default="sanctioned_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[WorkforceStrengthOut]:
    """Filterable & sortable Sanctioned vs. Filled vs. Vacant establishment ledger."""
    stmt = select(WorkforceStrength)
    count_stmt = select(func.count(WorkforceStrength.strength_id))

    filters = []
    if fy:
        filters.append(WorkforceStrength.fiscal_year == normalize_fy(fy))
    if entity_level and entity_level.upper() != "ALL":
        filters.append(WorkforceStrength.entity_level == entity_level.strip().upper())
    if ministry_or_state:
        filters.append(WorkforceStrength.ministry_or_state.ilike(f"%{ministry_or_state.strip()}%"))
    if service_group and service_group.upper() != "ALL":
        filters.append(WorkforceStrength.service_group == service_group.strip().upper())
    if q:
        pat = f"%{q.strip()}%"
        filters.append(
            or_(
                WorkforceStrength.ministry_or_state.ilike(pat),
                WorkforceStrength.department_name.ilike(pat),
                WorkforceStrength.demand_no.ilike(pat),
            )
        )

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    if sort == "vacant_desc":
        stmt = stmt.order_by(WorkforceStrength.vacant_strength.desc())
    elif sort == "vacancy_rate_desc":
        stmt = stmt.order_by(WorkforceStrength.vacancy_rate_pct.desc())
    elif sort == "name_asc":
        stmt = stmt.order_by(WorkforceStrength.ministry_or_state.asc(), WorkforceStrength.service_group.asc())
    else:
        stmt = stmt.order_by(WorkforceStrength.sanctioned_strength.desc())

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return PaginatedResponse[WorkforceStrengthOut](
        total=total,
        page=page,
        page_size=page_size,
        items=[
            WorkforceStrengthOut.model_validate(r).model_copy(
                update={"data_provenance": classify_workforce_row_provenance(notes=r.notes)}
            )
            for r in rows
        ],
    )


@workforce_router.get("/workforce/pay-pension", response_model=PayPensionResponse, tags=["workforce"])
async def get_pay_pension_outflows(
    fy: str | None = Query(default="FY2026-27"),
    db: AsyncSession = Depends(get_db),
) -> PayPensionResponse:
    """Return Pay & Pension outflows linked directly to Phase 7 fiscal_flows + 10-year revenue-expenditure share trend."""
    requested_fy = normalize_fy(fy, default="FY2026-27")
    all_rows = (
        await db.execute(select(PayPensionOutflow).order_by(PayPensionOutflow.fiscal_year.asc()))
    ).scalars().all()

    available_fys = sorted({r.fiscal_year for r in all_rows}, reverse=True)
    selected_fy = requested_fy if requested_fy in available_fys else (available_fys[0] if available_fys else requested_fy)

    # Fetch matching Phase 7 FiscalFlow rows for live cross-reference
    fy_flows = (
        await db.execute(
            select(FiscalFlow).where(
                FiscalFlow.fiscal_year == selected_fy,
                FiscalFlow.period == "ANNUAL",
            )
        )
    ).scalars().all()
    flow_by_code = {f.flow_code: f for f in fy_flows if f.flow_code}

    selected_rows = [r for r in all_rows if r.fiscal_year == selected_fy]
    components: list[PayPensionOutflowOut] = []
    for r in selected_rows:
        linked = flow_by_code.get(r.linked_flow_code) if r.linked_flow_code else None
        components.append(
            PayPensionOutflowOut(
                outflow_id=r.outflow_id,
                fiscal_year=r.fiscal_year,
                component_type=r.component_type,
                ministry_or_head=r.ministry_or_head,
                major_head_code=r.major_head_code,
                linked_flow_code=r.linked_flow_code,
                linked_flow_category=linked.category if linked else None,
                linked_flow_amount_inr=linked.amount_inr if linked else None,
                amount_inr=r.amount_inr,
                revenue_expenditure_inr=r.revenue_expenditure_inr,
                share_of_rev_exp_pct=r.share_of_rev_exp_pct,
                headcount_covered=r.headcount_covered,
                per_capita_annual_inr=r.per_capita_annual_inr,
                estimate_type=r.estimate_type,
                notes=r.notes,
            )
        )

    total_pay = sum((r.amount_inr for r in selected_rows if r.component_type == "PAY_AND_ALLOWANCES"), Decimal(0))
    total_pensions = sum(
        (r.amount_inr for r in selected_rows if r.component_type in ("CIVIL_PENSION", "DEFENCE_PENSION", "RAILWAY_PENSION")),
        Decimal(0),
    )
    rev_exp = selected_rows[0].revenue_expenditure_inr if selected_rows else Decimal(0)
    combined = total_pay + total_pensions
    combined_share = round(float(combined / rev_exp * Decimal(100)), 2) if rev_exp > 0 else 0.0

    # Build 10-year trend
    by_fy: dict[str, list[PayPensionOutflow]] = defaultdict(list)
    for r in all_rows:
        by_fy[r.fiscal_year].append(r)

    trend: list[PayPensionTrendPoint] = []
    for yr in sorted(by_fy.keys()):
        yr_rows = by_fy[yr]
        p_pay = sum((r.amount_inr for r in yr_rows if r.component_type == "PAY_AND_ALLOWANCES"), Decimal(0))
        p_civ = sum((r.amount_inr for r in yr_rows if r.component_type == "CIVIL_PENSION"), Decimal(0))
        p_def = sum((r.amount_inr for r in yr_rows if r.component_type == "DEFENCE_PENSION"), Decimal(0))
        p_rail = sum((r.amount_inr for r in yr_rows if r.component_type == "RAILWAY_PENSION"), Decimal(0))
        tot = p_pay + p_civ + p_def + p_rail
        rev = yr_rows[0].revenue_expenditure_inr if yr_rows else Decimal(0)
        sh = round(float(tot / rev * Decimal(100)), 2) if rev > 0 else 0.0
        trend.append(
            PayPensionTrendPoint(
                fiscal_year=yr,
                estimate_type=yr_rows[0].estimate_type,
                pay_and_allowances_inr=p_pay,
                civil_pension_inr=p_civ,
                defence_pension_inr=p_def,
                railway_pension_inr=p_rail,
                total_pay_pension_inr=tot,
                revenue_expenditure_inr=rev,
                share_of_rev_exp_pct=sh,
            )
        )

    return PayPensionResponse(
        fiscal_year=selected_fy,
        available_fiscal_years=available_fys,
        total_pay_and_allowances_inr=total_pay,
        total_pensions_inr=total_pensions,
        combined_establishment_inr=combined,
        revenue_expenditure_inr=rev_exp,
        combined_share_of_rev_exp_pct=combined_share,
        components=components,
        trend=trend,
    )


@workforce_router.get("/workforce/circulars", response_model=PaginatedResponse[PostingCircularOut], tags=["workforce"])
async def list_posting_circulars(
    cadre_service: str | None = Query(default=None),
    circular_type: str | None = Query(default=None),
    ministry_or_state: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PostingCircularOut]:
    """List DPDP-compliant Public Transfer/Posting Circulars & PSU Board Disclosures with entity_links counts."""
    stmt = select(PublicPostingCircular)
    count_stmt = select(func.count(PublicPostingCircular.circular_id))

    filters = []
    if cadre_service and cadre_service.upper() != "ALL":
        filters.append(PublicPostingCircular.cadre_service == cadre_service.strip().upper())
    if circular_type and circular_type.upper() != "ALL":
        filters.append(PublicPostingCircular.circular_type == circular_type.strip().upper())
    if ministry_or_state:
        filters.append(PublicPostingCircular.ministry_or_state.ilike(f"%{ministry_or_state.strip()}%"))
    if q:
        pat = f"%{q.strip()}%"
        filters.append(
            or_(
                PublicPostingCircular.title.ilike(pat),
                PublicPostingCircular.order_ref_no.ilike(pat),
                PublicPostingCircular.officer_name.ilike(pat),
                PublicPostingCircular.to_designation.ilike(pat),
                PublicPostingCircular.ministry_or_state.ilike(pat),
            )
        )

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (
        await db.execute(
            stmt.order_by(PublicPostingCircular.effective_date.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()

    circular_ids = [r.circular_id for r in rows]
    link_counts: dict = {}
    if circular_ids:
        link_rows = (
            await db.execute(
                select(EntityLink.from_id, func.count(EntityLink.link_id))
                .where(EntityLink.from_type == "POSTING_CIRCULAR", EntityLink.from_id.in_(circular_ids))
                .group_by(EntityLink.from_id)
            )
        ).all()
        link_counts = {fid: int(cnt) for fid, cnt in link_rows}

    items = [
        PostingCircularOut(
            circular_id=r.circular_id,
            order_ref_no=r.order_ref_no,
            title=r.title,
            circular_type=r.circular_type,
            cadre_service=r.cadre_service,
            officer_name=r.officer_name,
            batch_year=r.batch_year,
            from_designation=r.from_designation,
            from_department=r.from_department,
            to_designation=r.to_designation,
            to_department=r.to_department,
            ministry_or_state=r.ministry_or_state,
            effective_date=r.effective_date,
            official_record_id=r.official_record_id,
            department_id=r.department_id,
            source_url=r.source_url,
            entity_links_count=link_counts.get(r.circular_id, 0),
        )
        for r in rows
    ]
    return PaginatedResponse[PostingCircularOut](total=total, page=page, page_size=page_size, items=items)


@workforce_router.get("/workforce/nodal-officers", response_model=PaginatedResponse[NodalOfficerOut], tags=["workforce"])
async def list_nodal_officers(
    cadre_service: str | None = Query(default=None),
    posting_type: str | None = Query(default=None),
    ministry_or_state: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[NodalOfficerOut]:
    """List DPDP-compliant Nodal Officers, Civil Lists (IAS/IPS/IFoS/IRS) & PSU Board Directories."""
    stmt = (
        select(OfficialDirectory, Department.name.label("dept_name"))
        .join(Department, OfficialDirectory.department_id == Department.department_id)
    )
    count_stmt = select(func.count(OfficialDirectory.record_id))

    filters = [OfficialDirectory.posting_type.is_not(None)]
    if cadre_service and cadre_service.upper() != "ALL":
        filters.append(OfficialDirectory.cadre_service == cadre_service.strip().upper())
    if posting_type and posting_type.upper() != "ALL":
        filters.append(OfficialDirectory.posting_type == posting_type.strip().upper())
    if ministry_or_state:
        filters.append(OfficialDirectory.ministry_or_state.ilike(f"%{ministry_or_state.strip()}%"))
    if q:
        pat = f"%{q.strip()}%"
        filters.append(
            or_(
                OfficialDirectory.officer_name.ilike(pat),
                OfficialDirectory.designation.ilike(pat),
                OfficialDirectory.ministry_or_state.ilike(pat),
                OfficialDirectory.office_email.ilike(pat),
            )
        )

    stmt = stmt.where(*filters)
    count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (
        await db.execute(
            stmt.order_by(OfficialDirectory.cadre_service.asc(), OfficialDirectory.designation.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    rec_ids = [o.record_id for o, _ in rows]
    link_counts: dict = {}
    if rec_ids:
        link_rows = (
            await db.execute(
                select(EntityLink.from_id, func.count(EntityLink.link_id))
                .where(EntityLink.from_id.in_(rec_ids))
                .group_by(EntityLink.from_id)
            )
        ).all()
        link_counts = {fid: int(cnt) for fid, cnt in link_rows}

    items = [
        NodalOfficerOut(
            record_id=o.record_id,
            department_id=o.department_id,
            department_name=dept_name,
            ministry_or_state=o.ministry_or_state,
            designation=o.designation,
            officer_name=o.officer_name,
            cadre_service=o.cadre_service,
            batch_year=o.batch_year,
            service_group=o.service_group,
            posting_type=o.posting_type,
            office_email=o.office_email,
            office_landline=o.office_landline,
            jurisdiction=o.jurisdiction,
            as_of_date=o.as_of_date,
            entity_links_count=link_counts.get(o.record_id, 0),
        )
        for o, dept_name in rows
    ]
    return PaginatedResponse[NodalOfficerOut](total=total, page=page, page_size=page_size, items=items)


@workforce_router.get("/workforce/compare", response_model=WorkforceComparisonResponse, tags=["workforce"])
async def compare_workforce_years(
    fy_a: str = Query(default="FY2022-23"),
    fy_b: str = Query(default="FY2026-27"),
    entity_level: Literal["ALL", "CENTRAL_MINISTRY", "STATE_CADRE"] = Query(default="CENTRAL_MINISTRY"),
    db: AsyncSession = Depends(get_db),
) -> WorkforceComparisonResponse:
    """Compare sanctioned, filled, vacant strength & pay bill between any two fiscal years."""
    norm_a = normalize_fy(fy_a, default="FY2022-23")
    norm_b = normalize_fy(fy_b, default="FY2026-27")

    stmt = select(WorkforceStrength).where(WorkforceStrength.fiscal_year.in_([norm_a, norm_b]))
    if entity_level != "ALL":
        stmt = stmt.where(WorkforceStrength.entity_level == entity_level)
    rows = (await db.execute(stmt)).scalars().all()

    agg: dict[tuple[str, str, str], dict[str, dict[str, Decimal | int]]] = {}
    for r in rows:
        key = (r.entity_level, r.ministry_or_state, r.department_name)
        slot = agg.setdefault(
            key,
            {
                norm_a: {"s": 0, "f": 0, "v": 0, "p": Decimal(0)},
                norm_b: {"s": 0, "f": 0, "v": 0, "p": Decimal(0)},
            },
        )
        yr_slot = slot[r.fiscal_year]
        yr_slot["s"] = int(yr_slot["s"]) + r.sanctioned_strength
        yr_slot["f"] = int(yr_slot["f"]) + r.filled_strength
        yr_slot["v"] = int(yr_slot["v"]) + r.vacant_strength
        yr_slot["p"] = Decimal(str(yr_slot["p"])) + (r.pay_and_allowances_inr or Decimal(0))

    items: list[WorkforceComparisonItem] = []
    tot_sa = tot_sb = tot_fa = tot_fb = tot_va = tot_vb = 0
    for (lvl, ministry, dept), slots in agg.items():
        sa, fa, va, pa = int(slots[norm_a]["s"]), int(slots[norm_a]["f"]), int(slots[norm_a]["v"]), Decimal(str(slots[norm_a]["p"]))
        sb, fb, vb, pb = int(slots[norm_b]["s"]), int(slots[norm_b]["f"]), int(slots[norm_b]["v"]), Decimal(str(slots[norm_b]["p"]))
        tot_sa += sa
        tot_sb += sb
        tot_fa += fa
        tot_fb += fb
        tot_va += va
        tot_vb += vb

        vr_a = round((va / sa) * 100.0, 2) if sa else 0.0
        vr_b = round((vb / sb) * 100.0, 2) if sb else 0.0
        pay_growth = round(float((pb - pa) / pa * Decimal(100)), 2) if pa > 0 else None

        items.append(
            WorkforceComparisonItem(
                ministry_or_state=ministry,
                department_name=dept,
                entity_level=lvl,
                sanctioned_a=sa,
                sanctioned_b=sb,
                sanctioned_delta=sb - sa,
                filled_a=fa,
                filled_b=fb,
                filled_delta=fb - fa,
                vacant_a=va,
                vacant_b=vb,
                vacant_delta=vb - va,
                vacancy_rate_a_pct=vr_a,
                vacancy_rate_b_pct=vr_b,
                vacancy_rate_delta_pp=round(vr_b - vr_a, 2),
                pay_a_inr=pa,
                pay_b_inr=pb,
                pay_growth_pct=pay_growth,
            )
        )

    items.sort(key=lambda x: x.sanctioned_b, reverse=True)
    return WorkforceComparisonResponse(
        fy_a=norm_a,
        fy_b=norm_b,
        entity_level=entity_level,
        total_sanctioned_a=tot_sa,
        total_sanctioned_b=tot_sb,
        total_filled_a=tot_fa,
        total_filled_b=tot_fb,
        total_vacant_a=tot_va,
        total_vacant_b=tot_vb,
        vacancy_rate_a_pct=round((tot_va / tot_sa) * 100.0, 2) if tot_sa else 0.0,
        vacancy_rate_b_pct=round((tot_vb / tot_sb) * 100.0, 2) if tot_sb else 0.0,
        items=items,
    )


@workforce_router.get("/exports/workforce", tags=["exports"])
async def export_workforce_data(
    format: Literal["json", "csv"] = Query(default="csv"),
    dataset: Literal["strength", "pay_pension", "circulars"] = Query(default="strength"),
    fy: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Open Data bulk export for Phase 8 DPDP-compliant Workforce datasets."""
    if dataset == "pay_pension":
        stmt = select(PayPensionOutflow).order_by(PayPensionOutflow.fiscal_year.desc(), PayPensionOutflow.component_type.asc())
        if fy:
            stmt = stmt.where(PayPensionOutflow.fiscal_year == normalize_fy(fy))
        rows = (await db.execute(stmt)).scalars().all()
        records = [
            {
                "fiscal_year": r.fiscal_year,
                "component_type": r.component_type,
                "ministry_or_head": r.ministry_or_head,
                "major_head_code": r.major_head_code,
                "linked_flow_code": r.linked_flow_code,
                "amount_inr": str(r.amount_inr),
                "revenue_expenditure_inr": str(r.revenue_expenditure_inr),
                "share_of_rev_exp_pct": r.share_of_rev_exp_pct,
                "headcount_covered": r.headcount_covered,
                "per_capita_annual_inr": str(r.per_capita_annual_inr) if r.per_capita_annual_inr is not None else "",
                "estimate_type": r.estimate_type,
            }
            for r in rows
        ]
    elif dataset == "circulars":
        rows = (
            await db.execute(select(PublicPostingCircular).order_by(PublicPostingCircular.effective_date.desc()))
        ).scalars().all()
        records = [
            {
                "order_ref_no": r.order_ref_no,
                "circular_type": r.circular_type,
                "cadre_service": r.cadre_service,
                "officer_name": r.officer_name,
                "batch_year": r.batch_year,
                "from_designation": r.from_designation or "",
                "to_designation": r.to_designation,
                "to_department": r.to_department,
                "ministry_or_state": r.ministry_or_state,
                "effective_date": r.effective_date.isoformat(),
                "source_url": r.source_url or "",
            }
            for r in rows
        ]
    else:
        stmt = select(WorkforceStrength).order_by(
            WorkforceStrength.fiscal_year.desc(),
            WorkforceStrength.sanctioned_strength.desc(),
        )
        if fy:
            stmt = stmt.where(WorkforceStrength.fiscal_year == normalize_fy(fy))
        rows = (await db.execute(stmt)).scalars().all()
        records = [
            {
                "fiscal_year": r.fiscal_year,
                "entity_level": r.entity_level,
                "ministry_or_state": r.ministry_or_state,
                "department_name": r.department_name,
                "demand_no": r.demand_no or "",
                "service_group": r.service_group,
                "sanctioned_strength": r.sanctioned_strength,
                "filled_strength": r.filled_strength,
                "vacant_strength": r.vacant_strength,
                "vacancy_rate_pct": r.vacancy_rate_pct,
                "pay_and_allowances_inr": str(r.pay_and_allowances_inr) if r.pay_and_allowances_inr is not None else "",
            }
            for r in rows
        ]

    if format == "json":
        return JSONResponse(content={"dataset": dataset, "count": len(records), "records": records})

    csv_body = serialize_records_to_csv(records)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="govconnect_workforce_{dataset}.csv"'},
    )
