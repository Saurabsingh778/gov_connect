"""Pydantic v2 response schemas for Phase 10.2 Contractor Award & Debarment Intelligence."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ContractorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    contractor_id: uuid.UUID
    canonical_name: str
    normalized_name: str
    registration_id: str | None = None
    entity_type: str
    headquarters_state: str | None = None
    primary_sector: str | None = None
    total_awards_count: int = 0
    total_award_value_inr: Decimal = Decimal("0.00")
    active_debarments_count: int = 0
    historical_debarments_count: int = 0
    risk_score: float = 0.0
    risk_level: str = "LOW"
    is_debarred: bool = False
    risk_flags: list[str] = Field(default_factory=list)
    single_bidder_awards: int = 0
    cag_audit_links: int = 0
    awarded_while_debarred: bool = False
    data_provenance: str = "OFFICIAL"
    updated_at: datetime


class ContractAwardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    award_id: uuid.UUID
    award_ref_no: str
    tender_ref_no: str | None = None
    tender_id: uuid.UUID | None = None
    contractor_id: uuid.UUID
    contractor_name: str | None = None
    ministry_or_agency: str | None = None
    title: str
    sector: str | None = None
    state: str | None = None
    award_value_inr: Decimal | None = None
    estimated_value_inr: Decimal | None = None
    bidder_count: int | None = None
    award_date: date | None = None
    completion_status: str = "AWARDED"
    portal_source: str = "cppp_award_of_contract"
    source_url: str | None = None
    data_provenance: str = "OFFICIAL"


class DebarmentOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    debarment_id: uuid.UUID
    order_ref_no: str
    contractor_id: uuid.UUID
    contractor_name: str | None = None
    issuing_authority: str
    reason_category: str
    reason_summary: str
    order_date: date | None = None
    debarment_start_date: date | None = None
    debarment_end_date: date | None = None
    is_active: bool = True
    severity: str = "HIGH"
    state: str | None = None
    portal_source: str = "debarment_watchlists"
    source_url: str | None = None
    data_provenance: str = "OFFICIAL"


class ContractorEntityLinkOut(BaseModel):
    link_id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    target_label: str
    relation_type: str
    confidence_score: float


class AgencyConcentrationOut(BaseModel):
    ministry_or_agency: str
    total_awards: int
    unique_contractors: int
    repeat_winners_count: int
    total_value_inr: Decimal
    top_contractor_id: str
    top_contractor_name: str
    top_contractor_share_pct: float
    hhi_score: float
    single_bidder_awards: int
    debarred_contractor_awards: int
    concentration_risk: str


class ContractorsOverviewResponse(BaseModel):
    total_contractors: int
    total_awards: int
    total_award_value_inr: Decimal
    active_debarments_count: int
    debarred_contractors_count: int
    high_or_critical_risk_count: int
    single_bidder_awards_count: int
    awarded_while_debarred_count: int
    data_provenance: str = "OFFICIAL"
    top_concentration_agencies: list[AgencyConcentrationOut] = Field(default_factory=list)
    recent_debarments: list[DebarmentOrderOut] = Field(default_factory=list)


class ContractorDetailOut(BaseModel):
    contractor: ContractorOut
    awards: list[ContractAwardOut] = Field(default_factory=list)
    debarments: list[DebarmentOrderOut] = Field(default_factory=list)
    entity_links: list[ContractorEntityLinkOut] = Field(default_factory=list)
