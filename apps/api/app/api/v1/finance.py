"""GovConnect Phase 7 & 7.2 API Routes: Deep Public Money Flow (10-Year + Low-Level Drill-Down + Comparisons)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import distinct, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.developer import serialize_records_to_csv
from app.core.config import settings
from app.db.models import (
    DisbursementTranche,
    FiscalFlow,
    PublicDebtInstrument,
    SovereignYieldAuction,
    StateFiscalTransfer,
)
from app.db.session import get_db
from services.connectors.provenance import (
    PROVENANCE_ESTIMATE,
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    classify_fiscal_collection_provenance,
    classify_fiscal_flow_provenance,
)
from app.schemas.finance import (
    CgaMonthlyActualItem,
    BorrowingYieldsResponse,
    CgaMonthlyActualsResponse,
    DisbursementTrancheOut,
    DrilldownNodeOut,
    FiscalFlowOut,
    FlowComparisonItem,
    FlowGraphLink,
    HistoryYearPoint,
    MethodAggregateOut,
    MoneyFlowComparisonResponse,
    MoneyFlowDrilldownResponse,
    MoneyFlowHistoryResponse,
    MoneyFlowMethodsResponse,
    MoneyFlowOverviewResponse,
    MoneyFlowTimelineResponse,
    PublicDebtInstrumentOut,
    QuarterlyTimelinePoint,
    StateTransferComparisonOut,
    SovereignYieldAuctionOut,
    StateTransfersResponse,
    StateYieldSummaryItem,
)
from services.connectors.wave5.money_flow_connector import (
    CRORE,
    FISCAL_YEAR_HEADLINES,
)

finance_router = APIRouter()


def normalize_fy(fy: str | None, default: str = "FY2026-27") -> str:
    """Accept both 'FY2026-27' and '2026-27' cleanly."""
    if not fy:
        return default
    raw = fy.strip().upper()
    if raw.startswith("FY"):
        return raw
    if len(raw) == 7 and "-" in raw:
        return f"FY{raw}"
    return raw


def _fy_start_year(fy: str) -> int:
    try:
        return int(fy.replace("FY", "")[:4])
    except Exception:
        return 2026


def _safe_pct(new_val: Decimal, old_val: Decimal) -> float | None:
    if old_val == 0:
        return None
    return round(float((new_val - old_val) / old_val * 100), 2)


def _safe_cagr(new_val: Decimal, old_val: Decimal, years: int) -> float | None:
    if years <= 0 or old_val <= 0 or new_val <= 0:
        return None
    ratio = float(new_val) / float(old_val)
    return round((ratio ** (1.0 / years) - 1.0) * 100, 2)


@finance_router.get("/finance/overview", response_model=MoneyFlowOverviewResponse, tags=["finance"])
async def get_money_flow_overview(
    fy: str | None = Query(default=None, description="Fiscal year (e.g. FY2026-27)"),
    fiscal_year: str | None = Query(default=None, description="Alias for fy (e.g. 2026-27 or FY2026-27)"),
    db: AsyncSession = Depends(get_db),
) -> MoneyFlowOverviewResponse:
    """Return Level-1 Earning -> Borrowing -> Expenditure overview and Follow-the-Rupee flow graph."""
    requested_fy = normalize_fy(fy or fiscal_year, default="FY2026-27")
    fy_rows = (
        await db.execute(select(distinct(FiscalFlow.fiscal_year)).order_by(FiscalFlow.fiscal_year.desc()))
    ).scalars().all()
    available_fys = list(fy_rows) if fy_rows else list(FISCAL_YEAR_HEADLINES.keys())
    selected_fy = requested_fy if requested_fy in available_fys else available_fys[0]

    annual_rows = (
        await db.execute(
            select(FiscalFlow)
            .where(
                FiscalFlow.fiscal_year == selected_fy,
                FiscalFlow.period == "ANNUAL",
                FiscalFlow.depth_level == 1,
            )
            .order_by(FiscalFlow.amount_inr.desc())
        )
    ).scalars().all()

    def _to_flow_out(r: FiscalFlow) -> FiscalFlowOut:
        out = FiscalFlowOut.model_validate(r)
        out.data_provenance = classify_fiscal_flow_provenance(estimate_type=r.estimate_type, notes=r.notes)
        return out

    earnings = [_to_flow_out(r) for r in annual_rows if r.flow_stage == "EARNING"]
    borrowings = [_to_flow_out(r) for r in annual_rows if r.flow_stage == "BORROWING"]
    expenditures = [_to_flow_out(r) for r in annual_rows if r.flow_stage == "EXPENDITURE"]

    cga_rows = (
        await db.execute(
            select(FiscalFlow)
            .where(
                FiscalFlow.fiscal_year == selected_fy,
                FiscalFlow.estimate_type == "CGA_MONTHLY_ACTUAL",
            )
            .order_by(FiscalFlow.created_at.desc(), FiscalFlow.amount_inr.desc())
        )
    ).scalars().all()
    cga_summary: CgaMonthlyActualsResponse | None = None
    if cga_rows:
        latest_period = cga_rows[0].period
        latest_cga = [r for r in cga_rows if r.period == latest_period]
        cga_summary = CgaMonthlyActualsResponse(
            fiscal_year=selected_fy,
            latest_period=latest_period,
            source_url="https://cga.nic.in/MonthlyReport/Published/",
            data_provenance=PROVENANCE_OFFICIAL,
            items=[
                CgaMonthlyActualItem(
                    flow_code=r.flow_code,
                    flow_stage=r.flow_stage,
                    category=r.category,
                    sub_category=r.sub_category,
                    period=r.period,
                    budget_estimate_inr=r.budget_estimate_inr,
                    actual_inr=r.actual_inr if r.actual_inr is not None else r.amount_inr,
                    pct_of_be=r.share_pct,
                    notes=r.notes,
                    data_provenance=PROVENANCE_OFFICIAL,
                )
                for r in latest_cga
            ],
        )

    total_earnings = sum((r.amount_inr for r in earnings), Decimal("0"))
    total_borrowings = sum((r.amount_inr for r in borrowings), Decimal("0"))

    meta = FISCAL_YEAR_HEADLINES.get(selected_fy, {})
    total_expenditure = (
        Decimal(meta["total_expenditure_cr"]) * CRORE
        if "total_expenditure_cr" in meta
        else sum((r.amount_inr for r in expenditures), Decimal("0"))
    )
    capex = Decimal(meta.get("capital_expenditure_cr", 0)) * CRORE
    interest = Decimal(meta.get("interest_payments_cr", 0)) * CRORE
    state_transfers = Decimal(meta.get("transfers_to_states_cr", 0)) * CRORE
    estimate_type = annual_rows[0].estimate_type if annual_rows else meta.get("estimate_type", "BUDGET_ESTIMATE")
    source_doc_id = annual_rows[0].source_doc_id if annual_rows else None

    flow_links: list[FlowGraphLink] = []
    for item in earnings:
        flow_links.append(
            FlowGraphLink(
                source_node=item.category,
                target_node="Consolidated Fund of India",
                stage="EARNING",
                method=item.method,
                flow_code=item.flow_code,
                depth_level=1,
                amount_inr=item.amount_inr,
                share_pct=item.share_pct,
                notes=item.notes,
            )
        )
    for item in borrowings:
        flow_links.append(
            FlowGraphLink(
                source_node=item.category,
                target_node="Consolidated Fund of India",
                stage="BORROWING",
                method=item.method,
                flow_code=item.flow_code,
                depth_level=1,
                amount_inr=item.amount_inr,
                share_pct=item.share_pct,
                notes=item.notes,
            )
        )
    for item in expenditures:
        flow_links.append(
            FlowGraphLink(
                source_node="Consolidated Fund of India",
                target_node=item.category,
                stage="EXPENDITURE",
                method=item.method,
                flow_code=item.flow_code,
                depth_level=1,
                amount_inr=item.amount_inr,
                share_pct=item.share_pct,
                notes=item.notes,
            )
        )

    return MoneyFlowOverviewResponse(
        fiscal_year=selected_fy,
        estimate_type=estimate_type,
        available_fiscal_years=available_fys,
        total_earnings_inr=total_earnings,
        total_borrowings_inr=total_borrowings,
        total_expenditure_inr=total_expenditure,
        capital_expenditure_inr=capex,
        interest_payments_inr=interest,
        transfers_to_states_inr=state_transfers,
        debt_to_gdp_pct=float(meta.get("debt_to_gdp_pct", 55.6)),
        fiscal_deficit_gdp_pct=float(meta.get("fiscal_deficit_gdp_pct", 4.3)),
        earnings_breakdown=earnings,
        borrowing_breakdown=borrowings,
        expenditure_breakdown=expenditures,
        flow_links=flow_links,
        source_doc_id=source_doc_id,
        data_provenance=classify_fiscal_collection_provenance(annual_rows, has_cga_actuals=bool(cga_rows)),
        cga_actuals=cga_summary,
    )


@finance_router.get("/finance/history", response_model=MoneyFlowHistoryResponse, tags=["finance"])
async def get_money_flow_history() -> MoneyFlowHistoryResponse:
    """Return 10-year Union Budget historical macro trajectory (FY2017-18 to FY2026-27)."""
    ordered_fys = sorted(FISCAL_YEAR_HEADLINES.keys())
    series: list[HistoryYearPoint] = []
    for fy in ordered_fys:
        h = FISCAL_YEAR_HEADLINES[fy]
        tot_exp = Decimal(h["total_expenditure_cr"]) * CRORE
        rev_exp = Decimal(h["revenue_expenditure_cr"]) * CRORE
        capex = Decimal(h["capital_expenditure_cr"]) * CRORE
        fd = Decimal(h["fiscal_deficit_cr"]) * CRORE
        interest = Decimal(h["interest_payments_cr"]) * CRORE
        transfers = Decimal(h["transfers_to_states_cr"]) * CRORE
        earnings = max(Decimal("0"), tot_exp - fd)
        series.append(
            HistoryYearPoint(
                fiscal_year=fy,
                estimate_type=h["estimate_type"],
                total_expenditure_inr=tot_exp,
                revenue_expenditure_inr=rev_exp,
                capital_expenditure_inr=capex,
                total_earnings_inr=earnings,
                total_borrowings_inr=fd,
                interest_payments_inr=interest,
                transfers_to_states_inr=transfers,
                fiscal_deficit_gdp_pct=float(h["fiscal_deficit_gdp_pct"]),
                debt_to_gdp_pct=float(h["debt_to_gdp_pct"]),
                capex_share_pct=round(float(capex / tot_exp * 100), 2) if tot_exp > 0 else 0.0,
                interest_to_exp_pct=round(float(interest / tot_exp * 100), 2) if tot_exp > 0 else 0.0,
            )
        )
    return MoneyFlowHistoryResponse(
        years_count=len(series),
        start_fy=ordered_fys[0],
        end_fy=ordered_fys[-1],
        series=series,
    )


@finance_router.get("/finance/drilldown", response_model=MoneyFlowDrilldownResponse, tags=["finance"])
async def get_money_flow_drilldown(
    fy: str | None = Query(default=None),
    fiscal_year: str | None = Query(default=None),
    ministry: str | None = Query(default=None, description="Filter by ministry name"),
    account_type: str | None = Query(default=None, description="Filter by REVENUE, CAPITAL, LOANS_AND_ADVANCES"),
    parent_code: str | None = Query(default=None, description="Return subtree rooted at a specific flow_code"),
    db: AsyncSession = Depends(get_db),
) -> MoneyFlowDrilldownResponse:
    """Return 3-level low-level accounting hierarchy (Pool -> Ministry/Demand -> Major Head/Scheme)."""
    selected_fy = normalize_fy(fy or fiscal_year, default="FY2026-27")
    rows = (
        await db.execute(
            select(FiscalFlow)
            .where(FiscalFlow.fiscal_year == selected_fy, FiscalFlow.period == "ANNUAL")
            .order_by(FiscalFlow.depth_level.asc(), FiscalFlow.amount_inr.desc())
        )
    ).scalars().all()

    nodes_by_code: dict[str, DrilldownNodeOut] = {}
    ministries_set: set[str] = set()

    for r in rows:
        code = r.flow_code or f"FLOW.{r.flow_id}"
        if r.depth_level == 2 and r.ministry_name:
            ministries_set.add(r.ministry_name)
        be_vs_re = None
        if r.budget_estimate_inr and r.revised_estimate_inr and r.budget_estimate_inr > 0:
            be_vs_re = round(
                float((r.revised_estimate_inr - r.budget_estimate_inr) / r.budget_estimate_inr * 100), 2
            )
        nodes_by_code[code] = DrilldownNodeOut(
            flow_code=code,
            parent_flow_code=r.parent_flow_code,
            depth_level=r.depth_level,
            flow_stage=r.flow_stage,
            category=r.category,
            sub_category=r.sub_category,
            ministry_name=r.ministry_name,
            demand_no=r.demand_no,
            major_head_code=r.major_head_code,
            account_type=r.account_type,
            method=r.method,
            amount_inr=r.amount_inr,
            budget_estimate_inr=r.budget_estimate_inr,
            revised_estimate_inr=r.revised_estimate_inr,
            actual_inr=r.actual_inr,
            be_vs_re_pct=be_vs_re,
            share_pct=r.share_pct,
            notes=r.notes,
        )

    roots: list[DrilldownNodeOut] = []
    for _code, node in nodes_by_code.items():
        if node.parent_flow_code and node.parent_flow_code in nodes_by_code:
            nodes_by_code[node.parent_flow_code].children.append(node)
        elif node.depth_level == 1:
            roots.append(node)

    # Sort children descending by amount & set child_count
    for node in nodes_by_code.values():
        node.children.sort(key=lambda c: c.amount_inr, reverse=True)
        node.child_count = len(node.children)

    if parent_code and parent_code in nodes_by_code:
        roots = [nodes_by_code[parent_code]]

    if ministry:
        m_low = ministry.strip().lower()
        roots = [
            n
            for n in nodes_by_code.values()
            if n.depth_level == 2 and n.ministry_name and m_low in n.ministry_name.lower()
        ]
    elif account_type:
        at_up = account_type.strip().upper()
        roots = [
            n
            for n in nodes_by_code.values()
            if n.depth_level == 3 and (n.account_type or "").upper() == at_up
        ]

    roots.sort(key=lambda n: n.amount_inr, reverse=True)
    meta = FISCAL_YEAR_HEADLINES.get(selected_fy, {})
    return MoneyFlowDrilldownResponse(
        fiscal_year=selected_fy,
        estimate_type=rows[0].estimate_type if rows else meta.get("estimate_type", "BUDGET_ESTIMATE"),
        total_nodes=len(nodes_by_code),
        ministries=sorted(ministries_set),
        roots=roots,
    )


@finance_router.get("/finance/compare", response_model=MoneyFlowComparisonResponse, tags=["finance"])
async def compare_money_flows(
    base_fy: str = Query(default="FY2017-18", description="Baseline fiscal year"),
    compare_fy: str = Query(default="FY2026-27", description="Target fiscal year"),
    depth_level: int = Query(default=2, ge=1, le=3, description="1=Macro Pools, 2=Ministries/Demands, 3=Major Heads/Schemes"),
    flow_stage: str | None = Query(default=None, description="Optional filter: EARNING, BORROWING, EXPENDITURE"),
    db: AsyncSession = Depends(get_db),
) -> MoneyFlowComparisonResponse:
    """Interactive side-by-side comparison of public money flows between any two fiscal years."""
    b_fy = normalize_fy(base_fy, default="FY2017-18")
    c_fy = normalize_fy(compare_fy, default="FY2026-27")
    years_apart = abs(_fy_start_year(c_fy) - _fy_start_year(b_fy))

    stmt = select(FiscalFlow).where(
        FiscalFlow.fiscal_year.in_((b_fy, c_fy)),
        FiscalFlow.period == "ANNUAL",
        FiscalFlow.depth_level == depth_level,
    )
    if flow_stage:
        stmt = stmt.where(FiscalFlow.flow_stage == flow_stage.strip().upper())

    rows = (await db.execute(stmt)).scalars().all()

    by_code_base: dict[str, FiscalFlow] = {}
    by_code_cmp: dict[str, FiscalFlow] = {}
    for r in rows:
        key = r.flow_code or f"{r.flow_stage}:{r.category}"
        if r.fiscal_year == b_fy:
            by_code_base[key] = r
        elif r.fiscal_year == c_fy:
            by_code_cmp[key] = r

    all_keys = sorted(set(by_code_base.keys()) | set(by_code_cmp.keys()))
    items: list[FlowComparisonItem] = []
    for key in all_keys:
        b = by_code_base.get(key)
        c = by_code_cmp.get(key)
        ref = c or b
        assert ref is not None
        b_amt = b.amount_inr if b else Decimal("0")
        c_amt = c.amount_inr if c else Decimal("0")
        delta = c_amt - b_amt
        b_share = b.share_pct if b else None
        c_share = c.share_pct if c else None
        share_shift = (
            round(c_share - b_share, 2)
            if (b_share is not None and c_share is not None)
            else None
        )
        be_re_slip = None
        if ref.budget_estimate_inr and ref.revised_estimate_inr and ref.budget_estimate_inr > 0:
            be_re_slip = round(
                float((ref.revised_estimate_inr - ref.budget_estimate_inr) / ref.budget_estimate_inr * 100), 2
            )
        items.append(
            FlowComparisonItem(
                flow_code=key,
                parent_flow_code=ref.parent_flow_code,
                depth_level=ref.depth_level,
                flow_stage=ref.flow_stage,
                category=ref.category,
                sub_category=ref.sub_category,
                ministry_name=ref.ministry_name,
                demand_no=ref.demand_no,
                major_head_code=ref.major_head_code,
                account_type=ref.account_type,
                method=ref.method,
                base_amount_inr=b_amt,
                compare_amount_inr=c_amt,
                delta_inr=delta,
                pct_change=_safe_pct(c_amt, b_amt),
                cagr_pct=_safe_cagr(c_amt, b_amt, years_apart),
                base_share_pct=b_share,
                compare_share_pct=c_share,
                share_shift_pp=share_shift,
                budget_estimate_inr=ref.budget_estimate_inr,
                revised_estimate_inr=ref.revised_estimate_inr,
                actual_inr=ref.actual_inr,
                be_to_re_slippage_pct=be_re_slip,
            )
        )

    items.sort(key=lambda x: x.compare_amount_inr, reverse=True)

    b_meta = FISCAL_YEAR_HEADLINES.get(b_fy, FISCAL_YEAR_HEADLINES["FY2017-18"])
    c_meta = FISCAL_YEAR_HEADLINES.get(c_fy, FISCAL_YEAR_HEADLINES["FY2026-27"])
    b_tot = Decimal(b_meta["total_expenditure_cr"]) * CRORE
    c_tot = Decimal(c_meta["total_expenditure_cr"]) * CRORE
    b_cap = Decimal(b_meta["capital_expenditure_cr"]) * CRORE
    c_cap = Decimal(c_meta["capital_expenditure_cr"]) * CRORE

    return MoneyFlowComparisonResponse(
        base_fy=b_fy,
        compare_fy=c_fy,
        years_apart=years_apart,
        depth_level=depth_level,
        base_total_expenditure_inr=b_tot,
        compare_total_expenditure_inr=c_tot,
        total_expenditure_delta_inr=c_tot - b_tot,
        total_expenditure_pct_change=_safe_pct(c_tot, b_tot),
        base_capex_inr=b_cap,
        compare_capex_inr=c_cap,
        capex_pct_change=_safe_pct(c_cap, b_cap),
        base_deficit_gdp_pct=float(b_meta["fiscal_deficit_gdp_pct"]),
        compare_deficit_gdp_pct=float(c_meta["fiscal_deficit_gdp_pct"]),
        items=items,
    )


@finance_router.get("/finance/states", response_model=StateTransfersResponse, tags=["finance"])
async def get_state_fiscal_transfers(
    fy: str | None = Query(default=None),
    fiscal_year: str | None = Query(default=None),
    compare_fy: str | None = Query(default="FY2025-26", description="Optional baseline FY to compute 15th vs 16th FC shift"),
    db: AsyncSession = Depends(get_db),
) -> StateTransfersResponse:
    """Return all 28 States' Tax Devolution, FC Grants & 50-Yr Capex Loans with optional year comparison."""
    selected_fy = normalize_fy(fy or fiscal_year, default="FY2026-27")
    cmp_fy = normalize_fy(compare_fy) if compare_fy else None

    target_rows = (
        await db.execute(
            select(StateFiscalTransfer)
            .where(StateFiscalTransfer.fiscal_year == selected_fy)
            .order_by(StateFiscalTransfer.total_transfer_inr.desc())
        )
    ).scalars().all()

    cmp_map: dict[str, StateFiscalTransfer] = {}
    if cmp_fy and cmp_fy != selected_fy:
        cmp_rows = (
            await db.execute(
                select(StateFiscalTransfer).where(StateFiscalTransfer.fiscal_year == cmp_fy)
            )
        ).scalars().all()
        cmp_map = {r.state: r for r in cmp_rows}

    states_out: list[StateTransferComparisonOut] = []
    tot_dev = Decimal("0")
    tot_grants = Decimal("0")
    tot_capex = Decimal("0")
    grand_tot = Decimal("0")

    for r in target_rows:
        tot_dev += r.tax_devolution_inr
        tot_grants += r.fc_grants_inr
        tot_capex += r.capex_loan_inr
        grand_tot += r.total_transfer_inr
        c = cmp_map.get(r.state)
        states_out.append(
            StateTransferComparisonOut(
                state=r.state,
                fc_cycle=r.fc_cycle,
                devolution_share_pct=r.devolution_share_pct,
                compare_devolution_share_pct=c.devolution_share_pct if c else None,
                share_shift_pp=round(r.devolution_share_pct - c.devolution_share_pct, 2) if c else None,
                tax_devolution_inr=r.tax_devolution_inr,
                fc_grants_inr=r.fc_grants_inr,
                capex_loan_inr=r.capex_loan_inr,
                total_transfer_inr=r.total_transfer_inr,
                compare_total_transfer_inr=c.total_transfer_inr if c else None,
                delta_inr=(r.total_transfer_inr - c.total_transfer_inr) if c else None,
                pct_change=_safe_pct(r.total_transfer_inr, c.total_transfer_inr) if c else None,
            )
        )

    fc_cycle = target_rows[0].fc_cycle if target_rows else FISCAL_YEAR_HEADLINES.get(selected_fy, {}).get("fc_cycle", "16TH_FC")
    return StateTransfersResponse(
        fiscal_year=selected_fy,
        compare_fy=cmp_fy if cmp_map else None,
        fc_cycle=fc_cycle,
        total_devolution_inr=tot_dev,
        total_grants_inr=tot_grants,
        total_capex_loans_inr=tot_capex,
        grand_total_inr=grand_tot,
        states=states_out,
    )


@finance_router.get("/finance/timeline", response_model=MoneyFlowTimelineResponse, tags=["finance"])
async def get_money_flow_timeline(
    fy: str | None = Query(default=None),
    fiscal_year: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> MoneyFlowTimelineResponse:
    """Return quarterly ('When') receipts, borrowing, total spend, and capital expenditure."""
    selected_fy = normalize_fy(fy or fiscal_year, default="FY2026-27")
    rows = (
        await db.execute(
            select(FiscalFlow).where(
                FiscalFlow.fiscal_year == selected_fy,
                FiscalFlow.period.in_(("Q1", "Q2", "Q3", "Q4")),
            )
        )
    ).scalars().all()

    buckets: dict[str, dict[str, Decimal]] = {
        q: {
            "EARNING": Decimal("0"),
            "BORROWING": Decimal("0"),
            "EXPENDITURE": Decimal("0"),
            "ALLOCATION": Decimal("0"),
        }
        for q in ("Q1", "Q2", "Q3", "Q4")
    }
    for r in rows:
        if r.period in buckets and r.flow_stage in buckets[r.period]:
            buckets[r.period][r.flow_stage] += r.amount_inr

    points = [
        QuarterlyTimelinePoint(
            period=q,
            earnings_inr=buckets[q]["EARNING"],
            borrowings_inr=buckets[q]["BORROWING"],
            expenditure_inr=buckets[q]["EXPENDITURE"],
            capex_inr=buckets[q]["ALLOCATION"],
        )
        for q in ("Q1", "Q2", "Q3", "Q4")
    ]
    return MoneyFlowTimelineResponse(fiscal_year=selected_fy, points=points)


@finance_router.get("/finance/loans", response_model=list[PublicDebtInstrumentOut], tags=["finance"])
async def list_public_debt_instruments(
    fy: str | None = Query(default=None),
    fiscal_year: str | None = Query(default=None),
    instrument_type: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[PublicDebtInstrumentOut]:
    """List domestic market loans (G-Secs, NSSF, T-Bills, Green Bonds) and external sovereign loans."""
    selected_fy = normalize_fy(fy or fiscal_year, default="") if (fy or fiscal_year) else None
    stmt = select(PublicDebtInstrument).order_by(PublicDebtInstrument.principal_inr.desc())
    if selected_fy:
        stmt = stmt.where(PublicDebtInstrument.fiscal_year == selected_fy)
    if instrument_type:
        stmt = stmt.where(PublicDebtInstrument.instrument_type == instrument_type.strip().upper())
    rows = (await db.execute(stmt)).scalars().all()
    return [PublicDebtInstrumentOut.model_validate(r) for r in rows]


@finance_router.get("/finance/methods", response_model=MoneyFlowMethodsResponse, tags=["finance"])
async def get_disbursement_methods(
    fy: str | None = Query(default=None),
    fiscal_year: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> MoneyFlowMethodsResponse:
    """Return 'How' money moves: spend split by disbursement method + scheme release/utilization tranches."""
    selected_fy = normalize_fy(fy or fiscal_year, default="FY2026-27")
    exp_rows = (
        await db.execute(
            select(FiscalFlow).where(
                FiscalFlow.fiscal_year == selected_fy,
                FiscalFlow.period == "ANNUAL",
                FiscalFlow.flow_stage == "EXPENDITURE",
                FiscalFlow.depth_level == 1,
            )
        )
    ).scalars().all()

    by_method: dict[str, list[Decimal]] = {}
    for r in exp_rows:
        by_method.setdefault(r.method, []).append(r.amount_inr)

    grand_total = sum((r.amount_inr for r in exp_rows), Decimal("0"))
    methods = []
    for method, amounts in sorted(by_method.items(), key=lambda kv: sum(kv[1]), reverse=True):
        subtotal = sum(amounts, Decimal("0"))
        pct = round(float(subtotal / grand_total * 100), 1) if grand_total > 0 else 0.0
        methods.append(
            MethodAggregateOut(
                method=method,
                flow_count=len(amounts),
                total_amount_inr=subtotal,
                share_pct=pct,
            )
        )

    tranche_rows = (
        await db.execute(
            select(DisbursementTranche)
            .where(DisbursementTranche.fiscal_year == selected_fy)
            .order_by(DisbursementTranche.sanctioned_inr.desc())
        )
    ).scalars().all()

    tranches = [
        DisbursementTrancheOut(
            tranche_id=t.tranche_id,
            fiscal_year=t.fiscal_year,
            scheme_or_program=t.scheme_or_program,
            disbursement_method=t.disbursement_method,
            state=t.state,
            release_quarter=t.release_quarter,
            sanctioned_inr=t.sanctioned_inr,
            released_inr=t.released_inr,
            utilized_inr=t.utilized_inr,
            utilization_pct=round(float(t.utilized_inr / t.sanctioned_inr * 100), 1)
            if t.sanctioned_inr > 0
            else 0.0,
            beneficiary_or_scope=t.beneficiary_or_scope,
            source_doc_id=t.source_doc_id,
        )
        for t in tranche_rows
    ]
    return MoneyFlowMethodsResponse(fiscal_year=selected_fy, methods=methods, tranches=tranches)


@finance_router.get("/exports/finance", tags=["exports"])
async def export_fiscal_flows(
    format: Literal["json", "csv"] = Query(default="csv"),
    fy: str | None = Query(default=None),
    fiscal_year: str | None = Query(default=None),
    period: str | None = Query(default="ANNUAL"),
    depth_level: int | None = Query(default=None, ge=1, le=3),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export normalized 10-year deep public money flow records in CSV or JSON."""
    selected_fy = normalize_fy(fy or fiscal_year, default="") if (fy or fiscal_year) else None
    stmt = select(FiscalFlow).order_by(
        FiscalFlow.fiscal_year.desc(),
        FiscalFlow.depth_level.asc(),
        FiscalFlow.flow_stage.asc(),
        FiscalFlow.amount_inr.desc(),
    )
    if selected_fy:
        stmt = stmt.where(FiscalFlow.fiscal_year == selected_fy)
    if period:
        stmt = stmt.where(FiscalFlow.period == period.upper())
    if depth_level is not None:
        stmt = stmt.where(FiscalFlow.depth_level == depth_level)
    rows = (await db.execute(stmt)).scalars().all()

    records = [
        {
            "fiscal_year": r.fiscal_year,
            "period": r.period,
            "depth_level": r.depth_level,
            "flow_code": r.flow_code,
            "parent_flow_code": r.parent_flow_code,
            "estimate_type": r.estimate_type,
            "flow_stage": r.flow_stage,
            "ministry_name": r.ministry_name,
            "demand_no": r.demand_no,
            "major_head_code": r.major_head_code,
            "account_type": r.account_type,
            "category": r.category,
            "sub_category": r.sub_category,
            "method": r.method,
            "state": r.state,
            "amount_inr": str(r.amount_inr),
            "budget_estimate_inr": str(r.budget_estimate_inr) if r.budget_estimate_inr is not None else "",
            "revised_estimate_inr": str(r.revised_estimate_inr) if r.revised_estimate_inr is not None else "",
            "actual_inr": str(r.actual_inr) if r.actual_inr is not None else "",
            "share_pct": r.share_pct,
            "notes": r.notes,
        }
        for r in rows
    ]
    if format == "csv":
        fields = [
            "fiscal_year",
            "period",
            "depth_level",
            "flow_code",
            "parent_flow_code",
            "estimate_type",
            "flow_stage",
            "ministry_name",
            "demand_no",
            "major_head_code",
            "account_type",
            "category",
            "sub_category",
            "method",
            "state",
            "amount_inr",
            "budget_estimate_inr",
            "revised_estimate_inr",
            "actual_inr",
            "share_pct",
            "notes",
        ]
        return Response(
            content=serialize_records_to_csv(records, fields),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="govconnect_deep_money_flow_10yr.csv"'},
        )
    return JSONResponse(content={"count": len(records), "items": records})


@finance_router.get("/finance/cga-actuals", response_model=CgaMonthlyActualsResponse, tags=["finance"])
async def get_cga_monthly_actuals(
    fy: str | None = Query(default=None, description="Fiscal year (e.g. FY2026-27)"),
    fiscal_year: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> CgaMonthlyActualsResponse:
    """Return Phase 10.1 live CGA Monthly Accounts actuals (Receipts, Capex Burn vs BE, Fiscal Deficit)."""
    selected_fy = normalize_fy(fy or fiscal_year, default="FY2026-27")
    rows = (
        await db.execute(
            select(FiscalFlow)
            .where(
                FiscalFlow.fiscal_year == selected_fy,
                FiscalFlow.estimate_type == "CGA_MONTHLY_ACTUAL",
            )
            .order_by(FiscalFlow.created_at.desc(), FiscalFlow.amount_inr.desc())
        )
    ).scalars().all()
    if not rows:
        return CgaMonthlyActualsResponse(
            fiscal_year=selected_fy,
            latest_period=None,
            source_url="https://cga.nic.in/MonthlyReport/Published/",
            data_provenance=PROVENANCE_ESTIMATE,
            items=[],
        )
    latest_period = rows[0].period
    latest_rows = [r for r in rows if r.period == latest_period]
    return CgaMonthlyActualsResponse(
        fiscal_year=selected_fy,
        latest_period=latest_period,
        source_url="https://cga.nic.in/MonthlyReport/Published/",
        data_provenance=PROVENANCE_OFFICIAL,
        items=[
            CgaMonthlyActualItem(
                flow_code=r.flow_code,
                flow_stage=r.flow_stage,
                category=r.category,
                sub_category=r.sub_category,
                period=r.period,
                budget_estimate_inr=r.budget_estimate_inr,
                actual_inr=r.actual_inr if r.actual_inr is not None else r.amount_inr,
                pct_of_be=r.share_pct,
                notes=r.notes,
                data_provenance=PROVENANCE_OFFICIAL,
            )
            for r in latest_rows
        ],
    )


@finance_router.get("/finance/borrowing-yields", response_model=BorrowingYieldsResponse, tags=["finance"])
async def get_borrowing_yields(
    fy: str | None = Query(default=None, description="Optional fiscal year filter (e.g. FY2026-27)"),
    fiscal_year: str | None = Query(default=None),
    state: str | None = Query(default=None, description="Optional Indian state filter"),
    instrument_category: str | None = Query(default=None, description="Filter: SDL, GSEC, TBILL"),
    limit: int = Query(default=60, ge=1, le=250),
    db: AsyncSession = Depends(get_db),
) -> BorrowingYieldsResponse:
    """Return Phase 10.4 RBI weekly SDL & G-Sec borrowing yields, 10Y G-Sec benchmark, and state spread rankings."""
    selected_fy = normalize_fy(fy or fiscal_year, default="") if (fy or fiscal_year) else None
    stmt = select(SovereignYieldAuction).order_by(
        SovereignYieldAuction.auction_date.desc().nullslast(),
        SovereignYieldAuction.created_at.desc(),
    )
    if selected_fy:
        stmt = stmt.where(SovereignYieldAuction.fiscal_year == selected_fy)
    if state:
        stmt = stmt.where(SovereignYieldAuction.state.ilike(f"%{state.strip()}%"))
    if instrument_category:
        stmt = stmt.where(SovereignYieldAuction.instrument_category == instrument_category.strip().upper())
    if not settings.samples_allowed:
        stmt = stmt.where(SovereignYieldAuction.data_provenance != PROVENANCE_SAMPLE)

    rows = (await db.execute(stmt.limit(limit * 4))).scalars().all()
    if not rows:
        return BorrowingYieldsResponse(
            fiscal_year=selected_fy,
            data_provenance=PROVENANCE_ESTIMATE,
            state_rankings=[],
            recent_auctions=[],
        )

    sdl_rows = [r for r in rows if r.instrument_category == "SDL"]
    gsec_rows = [r for r in rows if r.instrument_category == "GSEC"]

    # Benchmark 10Y G-Sec yield from latest GSEC or embedded benchmark field
    benchmark: float | None = None
    for r in gsec_rows:
        if r.cut_off_yield_pct is not None and (r.tenor_years is None or 7 <= r.tenor_years <= 13):
            benchmark = r.cut_off_yield_pct
            break
    if benchmark is None:
        for r in rows:
            if r.benchmark_gsec_10y_yield_pct is not None:
                benchmark = r.benchmark_gsec_10y_yield_pct
                break

    latest_date = next((r.auction_date for r in rows if r.auction_date is not None), None)
    total_sdl_acc = sum((r.accepted_amount_inr or Decimal("0") for r in sdl_rows), Decimal("0"))
    total_gsec_acc = sum((r.accepted_amount_inr or Decimal("0") for r in gsec_rows), Decimal("0"))

    sdl_yields = [r.cut_off_yield_pct for r in sdl_rows if r.cut_off_yield_pct is not None]
    sdl_spreads = [r.spread_over_gsec_bps for r in sdl_rows if r.spread_over_gsec_bps is not None]
    avg_sdl_yield = round(sum(sdl_yields) / len(sdl_yields), 4) if sdl_yields else None
    avg_sdl_spread = round(sum(sdl_spreads) / len(sdl_spreads), 1) if sdl_spreads else None

    # Build state-by-state SDL yield & spread rankings
    by_state: dict[str, list[SovereignYieldAuction]] = {}
    for r in sdl_rows:
        if r.state:
            by_state.setdefault(r.state, []).append(r)

    state_rankings: list[StateYieldSummaryItem] = []
    for st_name, st_rows in by_state.items():
        st_yields = [r.cut_off_yield_pct for r in st_rows if r.cut_off_yield_pct is not None]
        st_spreads = [r.spread_over_gsec_bps for r in st_rows if r.spread_over_gsec_bps is not None]
        st_tenors = [r.tenor_years for r in st_rows if r.tenor_years is not None]
        st_prov = (
            PROVENANCE_OFFICIAL
            if any(r.data_provenance == PROVENANCE_OFFICIAL for r in st_rows)
            else st_rows[0].data_provenance
        )
        state_rankings.append(
            StateYieldSummaryItem(
                state=st_name,
                latest_auction_date=next((r.auction_date for r in st_rows if r.auction_date is not None), None),
                auction_count=len(st_rows),
                total_accepted_inr=sum((r.accepted_amount_inr or Decimal("0") for r in st_rows), Decimal("0")),
                latest_cut_off_yield_pct=st_yields[0] if st_yields else None,
                avg_cut_off_yield_pct=round(sum(st_yields) / len(st_yields), 4) if st_yields else None,
                latest_spread_bps=st_spreads[0] if st_spreads else None,
                avg_spread_bps=round(sum(st_spreads) / len(st_spreads), 1) if st_spreads else None,
                avg_tenor_years=round(sum(st_tenors) / len(st_tenors), 1) if st_tenors else None,
                data_provenance=st_prov,
            )
        )
    state_rankings.sort(
        key=lambda x: (x.latest_spread_bps if x.latest_spread_bps is not None else -9999.0, float(x.total_accepted_inr)),
        reverse=True,
    )

    overall_prov = (
        PROVENANCE_OFFICIAL
        if any(r.data_provenance == PROVENANCE_OFFICIAL for r in rows)
        else rows[0].data_provenance
    )
    return BorrowingYieldsResponse(
        fiscal_year=selected_fy or rows[0].fiscal_year,
        benchmark_10y_gsec_yield_pct=benchmark,
        latest_auction_date=latest_date,
        total_auctions=len(rows),
        total_sdl_accepted_inr=total_sdl_acc,
        total_gsec_accepted_inr=total_gsec_acc,
        avg_sdl_yield_pct=avg_sdl_yield,
        avg_sdl_spread_bps=avg_sdl_spread,
        data_provenance=overall_prov,
        state_rankings=state_rankings,
        recent_auctions=[SovereignYieldAuctionOut.model_validate(r) for r in rows[:limit]],
    )


@finance_router.get("/exports/borrowing-yields", tags=["exports"])
async def export_borrowing_yields(
    format: Literal["json", "csv"] = Query(default="csv"),
    fy: str | None = Query(default=None),
    state: str | None = Query(default=None),
    instrument_category: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export Phase 10.4 RBI weekly SDL & G-Sec borrowing yield auctions in CSV or JSON."""
    selected_fy = normalize_fy(fy, default="") if fy else None
    stmt = select(SovereignYieldAuction).order_by(
        SovereignYieldAuction.auction_date.desc().nullslast(),
        SovereignYieldAuction.state.asc().nullslast(),
    )
    if selected_fy:
        stmt = stmt.where(SovereignYieldAuction.fiscal_year == selected_fy)
    if state:
        stmt = stmt.where(SovereignYieldAuction.state.ilike(f"%{state.strip()}%"))
    if instrument_category:
        stmt = stmt.where(SovereignYieldAuction.instrument_category == instrument_category.strip().upper())
    if not settings.samples_allowed:
        stmt = stmt.where(SovereignYieldAuction.data_provenance != PROVENANCE_SAMPLE)

    rows = (await db.execute(stmt)).scalars().all()
    records = [
        {
            "auction_ref_no": r.auction_ref_no,
            "instrument_category": r.instrument_category,
            "security_name": r.security_name,
            "state": r.state or "",
            "fiscal_year": r.fiscal_year,
            "auction_date": r.auction_date.isoformat() if r.auction_date else "",
            "maturity_year": r.maturity_year or "",
            "tenor_years": r.tenor_years or "",
            "notified_amount_inr": str(r.notified_amount_inr) if r.notified_amount_inr is not None else "",
            "accepted_amount_inr": str(r.accepted_amount_inr) if r.accepted_amount_inr is not None else "",
            "cut_off_yield_pct": r.cut_off_yield_pct if r.cut_off_yield_pct is not None else "",
            "weighted_avg_yield_pct": r.weighted_avg_yield_pct if r.weighted_avg_yield_pct is not None else "",
            "benchmark_gsec_10y_yield_pct": r.benchmark_gsec_10y_yield_pct if r.benchmark_gsec_10y_yield_pct is not None else "",
            "spread_over_gsec_bps": r.spread_over_gsec_bps if r.spread_over_gsec_bps is not None else "",
            "bid_cover_ratio": r.bid_cover_ratio if r.bid_cover_ratio is not None else "",
            "data_provenance": r.data_provenance,
            "source_url": r.source_url or "",
        }
        for r in rows
    ]
    if format == "csv":
        fields = [
            "auction_ref_no",
            "instrument_category",
            "security_name",
            "state",
            "fiscal_year",
            "auction_date",
            "maturity_year",
            "tenor_years",
            "notified_amount_inr",
            "accepted_amount_inr",
            "cut_off_yield_pct",
            "weighted_avg_yield_pct",
            "benchmark_gsec_10y_yield_pct",
            "spread_over_gsec_bps",
            "bid_cover_ratio",
            "data_provenance",
            "source_url",
        ]
        return Response(
            content=serialize_records_to_csv(records, fields),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="govconnect_rbi_sdl_gsec_yields.csv"'},
        )
    return JSONResponse(content={"count": len(records), "items": records})
