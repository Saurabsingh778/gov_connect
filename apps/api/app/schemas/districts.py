"""Pydantic schemas for Phase 10.3: District Drill-Down & Environmental/Land Clearances."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DataProvenance = Literal["OFFICIAL", "ESTIMATE", "SAMPLE"]


class DistrictWorkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    work_id: uuid.UUID
    work_ref_no: str
    scheme: str
    state: str
    district: str
    district_lgd_code: str | None = None
    block_or_constituency: str | None = None
    title: str
    sector: str
    implementing_agency: str | None = None
    contractor_name: str | None = None
    sanctioned_amount_inr: Decimal | None = None
    expenditure_inr: Decimal | None = None
    utilization_pct: float | None = None
    physical_length_km: float | None = None
    status: str
    sanctioned_year: str | None = None
    completion_date: date | None = None
    portal_source: str
    source_url: str | None = None
    data_provenance: DataProvenance = "OFFICIAL"


class EnvironmentalClearanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    clearance_id: uuid.UUID
    proposal_no: str
    clearance_type: str
    project_name: str
    proponent_name: str | None = None
    highway_or_project_code: str | None = None
    state: str
    district: str | None = None
    sector: str
    stage: str
    is_stalled: bool
    stall_days: int | None = None
    forest_area_ha: float | None = None
    project_cost_inr: Decimal | None = None
    applied_date: date | None = None
    decision_date: date | None = None
    portal_source: str
    source_url: str | None = None
    data_provenance: DataProvenance = "OFFICIAL"


class LandGazetteNoticeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    notice_id: uuid.UUID
    gazette_ref_no: str
    section_type: str
    highway_or_project_code: str | None = None
    title: str
    issuing_authority: str
    state: str
    district: str | None = None
    villages_count: int | None = None
    land_area_ha: float | None = None
    published_date: date | None = None
    portal_source: str
    source_url: str | None = None
    data_provenance: DataProvenance = "OFFICIAL"


class DistrictSummaryItem(BaseModel):
    district: str
    lgd_code: str | None = None
    state: str
    works_count: int = 0
    pmgsy_count: int = 0
    mplads_count: int = 0
    egramswaraj_count: int = 0
    sanctioned_works_inr: Decimal = Decimal("0")
    expenditure_works_inr: Decimal = Decimal("0")
    avg_utilization_pct: float | None = None
    tenders_count: int = 0
    projects_count: int = 0
    clearances_count: int = 0
    stalled_clearances_count: int = 0
    land_gazettes_count: int = 0


class StateDistrictDrilldownResponse(BaseModel):
    state: str
    total_lgd_districts: int
    active_districts: int
    total_works: int
    total_sanctioned_inr: Decimal
    total_clearances: int
    stalled_clearances: int
    total_land_gazettes: int
    districts: list[DistrictSummaryItem] = Field(default_factory=list)


class BottleneckPipelineItem(BaseModel):
    pipeline_key: str
    corridor_or_label: str
    highway_or_project_code: str | None = None
    state: str
    district: str | None = None
    bottleneck_stage: str
    severity: str
    bottleneck_summary: str
    clearance_count: int = 0
    stalled_clearance_count: int = 0
    land_gazette_count: int = 0
    has_section_3a: bool = False
    has_section_3d: bool = False
    linked_tender_count: int = 0
    linked_project_count: int = 0
    estimated_capex_inr: Decimal | None = None
    latest_clearance_stage: str | None = None
    latest_gazette_section: str | None = None


class BottleneckPipelineResponse(BaseModel):
    total: int
    stalled_count: int
    items: list[BottleneckPipelineItem] = Field(default_factory=list)


class DistrictClearanceOverviewResponse(BaseModel):
    total_lgd_districts: int
    districts_with_works: int
    total_district_works: int
    total_works_sanctioned_inr: Decimal
    avg_utilization_pct: float | None = None
    total_clearances: int
    stalled_clearances: int
    total_land_gazettes: int
    section_3a_count: int
    section_3d_count: int
    official_records: int
    sample_records: int
    scheme_breakdown: dict[str, int] = Field(default_factory=dict)
    stage_breakdown: dict[str, int] = Field(default_factory=dict)
    generated_at: datetime


class DistrictWorksListResponse(BaseModel):
    total: int
    items: list[DistrictWorkOut] = Field(default_factory=list)


class ClearancesListResponse(BaseModel):
    total: int
    stalled_count: int
    items: list[EnvironmentalClearanceOut] = Field(default_factory=list)


class LandGazettesListResponse(BaseModel):
    total: int
    items: list[LandGazetteNoticeOut] = Field(default_factory=list)
