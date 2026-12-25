"""Pydantic v2 schemas for GovConnect Phase 7 & 7.2: Deep Public Money Flow (10-Year + Low-Level Drill-Down + Comparisons)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FiscalFlowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    flow_id: uuid.UUID
    fiscal_year: str
    period: str
    estimate_type: str
    flow_stage: str
    category: str
    sub_category: str | None = None
    method: str
    state: str | None = None
    flow_code: str | None = None
    parent_flow_code: str | None = None
    depth_level: int = 1
    demand_no: str | None = None
    major_head_code: str | None = None
    ministry_name: str | None = None
    account_type: str | None = None
    amount_inr: Decimal
    budget_estimate_inr: Decimal | None = None
    revised_estimate_inr: Decimal | None = None
    actual_inr: Decimal | None = None
    share_pct: float | None = None
    notes: str | None = None
    source_doc_id: uuid.UUID | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"


class FlowGraphLink(BaseModel):
    source_node: str
    target_node: str
    stage: str
    method: str
    flow_code: str | None = None
    depth_level: int = 1
    amount_inr: Decimal
    share_pct: float | None = None
    notes: str | None = None


class MoneyFlowOverviewResponse(BaseModel):
    fiscal_year: str
    estimate_type: str
    available_fiscal_years: list[str]
    total_earnings_inr: Decimal
    total_borrowings_inr: Decimal
    total_expenditure_inr: Decimal
    capital_expenditure_inr: Decimal
    interest_payments_inr: Decimal
    transfers_to_states_inr: Decimal
    debt_to_gdp_pct: float
    fiscal_deficit_gdp_pct: float
    earnings_breakdown: list[FiscalFlowOut] = Field(default_factory=list)
    borrowing_breakdown: list[FiscalFlowOut] = Field(default_factory=list)
    expenditure_breakdown: list[FiscalFlowOut] = Field(default_factory=list)
    flow_links: list[FlowGraphLink] = Field(default_factory=list)
    source_doc_id: uuid.UUID | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"
    cga_actuals: "CgaMonthlyActualsResponse | None" = None


class QuarterlyTimelinePoint(BaseModel):
    period: str
    earnings_inr: Decimal
    borrowings_inr: Decimal
    expenditure_inr: Decimal
    capex_inr: Decimal


class MoneyFlowTimelineResponse(BaseModel):
    fiscal_year: str
    points: list[QuarterlyTimelinePoint] = Field(default_factory=list)


class PublicDebtInstrumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    instrument_id: uuid.UUID
    fiscal_year: str
    instrument_code: str
    lender_or_market: str
    instrument_type: str
    principal_inr: Decimal
    interest_rate_pct: float | None = None
    maturity_year: int | None = None
    purpose: str | None = None
    linked_project_id: uuid.UUID | None = None
    source_doc_id: uuid.UUID | None = None


class DisbursementTrancheOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tranche_id: uuid.UUID
    fiscal_year: str
    scheme_or_program: str
    disbursement_method: str
    state: str | None = None
    release_quarter: str
    sanctioned_inr: Decimal
    released_inr: Decimal
    utilized_inr: Decimal
    utilization_pct: float
    beneficiary_or_scope: str | None = None
    source_doc_id: uuid.UUID | None = None


class MethodAggregateOut(BaseModel):
    method: str
    flow_count: int
    total_amount_inr: Decimal
    share_pct: float


class MoneyFlowMethodsResponse(BaseModel):
    fiscal_year: str
    methods: list[MethodAggregateOut] = Field(default_factory=list)
    tranches: list[DisbursementTrancheOut] = Field(default_factory=list)


# ── Phase 7.2: 10-Year History, Low-Level Drill-Down & Interactive Comparisons ──


class HistoryYearPoint(BaseModel):
    fiscal_year: str
    estimate_type: str
    total_expenditure_inr: Decimal
    revenue_expenditure_inr: Decimal
    capital_expenditure_inr: Decimal
    total_earnings_inr: Decimal
    total_borrowings_inr: Decimal
    interest_payments_inr: Decimal
    transfers_to_states_inr: Decimal
    fiscal_deficit_gdp_pct: float
    debt_to_gdp_pct: float
    capex_share_pct: float
    interest_to_exp_pct: float


class MoneyFlowHistoryResponse(BaseModel):
    years_count: int
    start_fy: str
    end_fy: str
    series: list[HistoryYearPoint] = Field(default_factory=list)
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"


class FlowComparisonItem(BaseModel):
    flow_code: str
    parent_flow_code: str | None = None
    depth_level: int
    flow_stage: str
    category: str
    sub_category: str | None = None
    ministry_name: str | None = None
    demand_no: str | None = None
    major_head_code: str | None = None
    account_type: str | None = None
    method: str
    base_amount_inr: Decimal
    compare_amount_inr: Decimal
    delta_inr: Decimal
    pct_change: float | None = None
    cagr_pct: float | None = None
    base_share_pct: float | None = None
    compare_share_pct: float | None = None
    share_shift_pp: float | None = None
    budget_estimate_inr: Decimal | None = None
    revised_estimate_inr: Decimal | None = None
    actual_inr: Decimal | None = None
    be_to_re_slippage_pct: float | None = None


class MoneyFlowComparisonResponse(BaseModel):
    base_fy: str
    compare_fy: str
    years_apart: int
    depth_level: int
    base_total_expenditure_inr: Decimal
    compare_total_expenditure_inr: Decimal
    total_expenditure_delta_inr: Decimal
    total_expenditure_pct_change: float | None = None
    base_capex_inr: Decimal
    compare_capex_inr: Decimal
    capex_pct_change: float | None = None
    base_deficit_gdp_pct: float
    compare_deficit_gdp_pct: float
    items: list[FlowComparisonItem] = Field(default_factory=list)


class DrilldownNodeOut(BaseModel):
    flow_code: str
    parent_flow_code: str | None = None
    depth_level: int
    flow_stage: str
    category: str
    sub_category: str | None = None
    ministry_name: str | None = None
    demand_no: str | None = None
    major_head_code: str | None = None
    account_type: str | None = None
    method: str
    amount_inr: Decimal
    budget_estimate_inr: Decimal | None = None
    revised_estimate_inr: Decimal | None = None
    actual_inr: Decimal | None = None
    be_vs_re_pct: float | None = None
    share_pct: float | None = None
    notes: str | None = None
    child_count: int = 0
    children: list["DrilldownNodeOut"] = Field(default_factory=list)


DrilldownNodeOut.model_rebuild()


class MoneyFlowDrilldownResponse(BaseModel):
    fiscal_year: str
    estimate_type: str
    total_nodes: int
    ministries: list[str] = Field(default_factory=list)
    roots: list[DrilldownNodeOut] = Field(default_factory=list)


class StateTransferComparisonOut(BaseModel):
    state: str
    fc_cycle: str
    devolution_share_pct: float
    compare_devolution_share_pct: float | None = None
    share_shift_pp: float | None = None
    tax_devolution_inr: Decimal
    fc_grants_inr: Decimal
    capex_loan_inr: Decimal
    total_transfer_inr: Decimal
    compare_total_transfer_inr: Decimal | None = None
    delta_inr: Decimal | None = None
    pct_change: float | None = None


class StateTransfersResponse(BaseModel):
    fiscal_year: str
    compare_fy: str | None = None
    fc_cycle: str
    total_devolution_inr: Decimal
    total_grants_inr: Decimal
    total_capex_loans_inr: Decimal
    grand_total_inr: Decimal
    states: list[StateTransferComparisonOut] = Field(default_factory=list)
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"


class CgaMonthlyActualItem(BaseModel):
    flow_code: str | None = None
    flow_stage: str
    category: str
    sub_category: str | None = None
    period: str
    budget_estimate_inr: Decimal | None = None
    actual_inr: Decimal
    pct_of_be: float | None = None
    notes: str | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"


class CgaMonthlyActualsResponse(BaseModel):
    fiscal_year: str
    latest_period: str | None = None
    source_url: str | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"
    items: list[CgaMonthlyActualItem] = Field(default_factory=list)

MoneyFlowOverviewResponse.model_rebuild()


# ── Phase 10.4: Live RBI Weekly SDL & G-Sec Borrowing Yields ──


class SovereignYieldAuctionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    auction_id: uuid.UUID
    auction_ref_no: str
    instrument_category: str
    security_name: str
    state: str | None = None
    fiscal_year: str
    auction_date: date | None = None
    maturity_year: int | None = None
    tenor_years: int | None = None
    is_reissue: bool = False
    notified_amount_inr: Decimal | None = None
    accepted_amount_inr: Decimal | None = None
    cut_off_yield_pct: float | None = None
    weighted_avg_yield_pct: float | None = None
    cut_off_price_inr: float | None = None
    benchmark_gsec_10y_yield_pct: float | None = None
    spread_over_gsec_bps: float | None = None
    bid_cover_ratio: float | None = None
    source_url: str | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"


class StateYieldSummaryItem(BaseModel):
    state: str
    latest_auction_date: date | None = None
    auction_count: int = 0
    total_accepted_inr: Decimal = Decimal("0")
    latest_cut_off_yield_pct: float | None = None
    avg_cut_off_yield_pct: float | None = None
    latest_spread_bps: float | None = None
    avg_spread_bps: float | None = None
    avg_tenor_years: float | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"


class BorrowingYieldsResponse(BaseModel):
    fiscal_year: str | None = None
    benchmark_10y_gsec_yield_pct: float | None = None
    latest_auction_date: date | None = None
    total_auctions: int = 0
    total_sdl_accepted_inr: Decimal = Decimal("0")
    total_gsec_accepted_inr: Decimal = Decimal("0")
    avg_sdl_yield_pct: float | None = None
    avg_sdl_spread_bps: float | None = None
    source_url: str = "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx"
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"
    state_rankings: list[StateYieldSummaryItem] = Field(default_factory=list)
    recent_auctions: list[SovereignYieldAuctionOut] = Field(default_factory=list)
