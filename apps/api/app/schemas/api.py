"""Pydantic v2 response schemas for GovConnect API v1."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    total: int
    page: int
    page_size: int
    items: list[T]


class TenderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tender_id: uuid.UUID
    official_ref_no: str
    title: str
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    source_id: uuid.UUID
    estimated_value_inr: Decimal | None = None
    bid_open_date: datetime | None = None
    bid_close_date: datetime | None = None
    status: str
    state: str | None = None
    district: str | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"
    created_at: datetime | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: uuid.UUID
    official_project_code: str | None = None
    name: str
    sector: str
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    state: str | None = None
    district: str | None = None
    sanctioned_budget_inr: Decimal | None = None
    start_date: date | None = None
    expected_completion: date | None = None
    status: str
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"
    created_at: datetime | None = None


class OfficialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    record_id: uuid.UUID
    department_id: uuid.UUID
    department_name: str | None = None
    designation: str
    officer_name: str | None = None
    office_email: str | None = None
    jurisdiction: str | None = None
    sanctioned_strength: int | None = None
    filled_strength: int | None = None
    cadre_service: str | None = None
    batch_year: int | None = None
    service_group: str | None = None
    posting_type: str | None = None
    office_landline: str | None = None
    ministry_or_state: str | None = None
    source_doc_id: uuid.UUID
    as_of_date: date | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    department_id: uuid.UUID
    name: str
    ministry_or_state: str
    level: str
    official_url: str | None = None


class EntityLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    link_id: uuid.UUID
    from_type: str
    from_id: uuid.UUID
    to_type: str
    to_id: uuid.UUID
    relation_type: str
    confidence_score: float


class DocumentVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version_id: uuid.UUID
    parent_entity_type: str
    parent_entity_id: uuid.UUID
    version_num: int
    doc_id: uuid.UUID
    source_url: str | None = None
    s3_key: str | None = None
    extracted_json: dict[str, Any]
    diff_summary_json: dict[str, Any] | None = None
    published_at: datetime | None = None


class EntityDiffResponse(BaseModel):
    entity_id: uuid.UUID
    version_count: int
    versions: list[DocumentVersionOut]
    links: list[EntityLinkOut]


class TenderDetailOut(TenderOut):
    versions: list[DocumentVersionOut] = []
    links: list[EntityLinkOut] = []


class ProjectDetailOut(ProjectOut):
    versions: list[DocumentVersionOut] = []
    links: list[EntityLinkOut] = []


class GeoSummaryItem(BaseModel):
    region: str
    tender_count: int
    tender_total_value_inr: Decimal
    project_count: int
    project_total_budget_inr: Decimal


class GeoSummaryResponse(BaseModel):
    level: str
    cached: bool = False
    regions: list[GeoSummaryItem]


class SourceHealthOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_id: uuid.UUID
    source_code: str
    portal_name: str
    base_url: str
    tier: str
    polling_cron: str
    health_status: str
    last_success_at: datetime | None = None


class SystemSourcesResponse(BaseModel):
    cached: bool = False
    table_counts: dict[str, int]
    sources: list[SourceHealthOut]


class StateDevolutionHistoryPoint(BaseModel):
    fiscal_year: str
    fc_cycle: str
    devolution_share_pct: float
    tax_devolution_inr: Decimal
    fc_grants_inr: Decimal
    capex_loan_inr: Decimal
    total_transfer_inr: Decimal


class StateDevolutionSummaryOut(BaseModel):
    fiscal_year: str
    compare_fy: str | None = None
    fc_cycle: str
    devolution_share_pct: float
    compare_devolution_share_pct: float | None = None
    share_shift_pp: float | None = None
    tax_devolution_inr: Decimal
    fc_grants_inr: Decimal
    capex_loan_inr: Decimal
    total_transfer_inr: Decimal
    compare_total_transfer_inr: Decimal | None = None
    pct_change: float | None = None
    history: list[StateDevolutionHistoryPoint] = []


class StateWorkforceGroupOut(BaseModel):
    service_group: str
    sanctioned_strength: int
    filled_strength: int
    vacant_strength: int
    vacancy_rate_pct: float


class StateWorkforceSummaryOut(BaseModel):
    fiscal_year: str
    entity_level: str
    ministry_or_state: str
    total_sanctioned: int
    total_filled: int
    total_vacant: int
    vacancy_rate_pct: float
    pay_and_allowances_inr: Decimal | None = None
    groups: list[StateWorkforceGroupOut] = []


class StateLiveSignalOut(BaseModel):
    signal_id: uuid.UUID
    scraper_code: str
    signal_type: str
    title: str
    title_en: str | None = None
    title_hi: str | None = None
    summary: str | None = None
    ministry_or_agency: str | None = None
    amount_inr: Decimal | None = None
    severity_or_tag: str
    published_at: datetime | None = None
    scraped_at: datetime
    source_url: str
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"


class StateBorrowingAuctionItemOut(BaseModel):
    auction_ref_no: str
    security_name: str
    auction_date: date | None = None
    tenor_years: int | None = None
    accepted_amount_inr: Decimal | None = None
    cut_off_yield_pct: float | None = None
    spread_over_gsec_bps: float | None = None
    bid_cover_ratio: float | None = None
    source_url: str | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"


class StateBorrowingYieldSummaryOut(BaseModel):
    auction_count: int = 0
    total_sdl_raised_inr: Decimal = Decimal("0")
    latest_cut_off_yield_pct: float | None = None
    avg_cut_off_yield_pct: float | None = None
    benchmark_10y_gsec_yield_pct: float | None = None
    latest_spread_bps: float | None = None
    avg_spread_bps: float | None = None
    latest_auction_date: date | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"
    recent_auctions: list[StateBorrowingAuctionItemOut] = []


class StateIntelligenceResponse(BaseModel):
    state: str
    fiscal_year: str
    fc_devolution: StateDevolutionSummaryOut | None = None
    workforce: StateWorkforceSummaryOut | None = None
    tender_count: int = 0
    tender_total_value_inr: Decimal = Decimal("0")
    tenders: list[TenderOut] = []
    project_count: int = 0
    project_total_budget_inr: Decimal = Decimal("0")
    projects: list[ProjectOut] = []
    signals_count: int = 0
    signals: list[StateLiveSignalOut] = []
    borrowing_yields: StateBorrowingYieldSummaryOut | None = None
