"""Pydantic v2 response schemas for GovConnect Phase 8: Public Employee & Workforce Strength Intelligence."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


class GroupStrengthSummary(BaseModel):
    service_group: str
    sanctioned_strength: int
    filled_strength: int
    vacant_strength: int
    vacancy_rate_pct: float
    pay_and_allowances_inr: Decimal


class WorkforceStrengthOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    strength_id: uuid.UUID
    fiscal_year: str
    entity_level: str
    ministry_or_state: str
    department_name: str
    demand_no: str | None = None
    service_group: str
    sanctioned_strength: int
    filled_strength: int
    vacant_strength: int
    vacancy_rate_pct: float
    pay_and_allowances_inr: Decimal | None = None
    as_of_date: date | None = None
    notes: str | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"


class PayPensionOutflowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    outflow_id: uuid.UUID
    fiscal_year: str
    component_type: str
    ministry_or_head: str
    major_head_code: str | None = None
    linked_flow_code: str | None = None
    linked_flow_category: str | None = None
    linked_flow_amount_inr: Decimal | None = None
    amount_inr: Decimal
    revenue_expenditure_inr: Decimal
    share_of_rev_exp_pct: float
    headcount_covered: int | None = None
    per_capita_annual_inr: Decimal | None = None
    estimate_type: str
    notes: str | None = None
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"


class PayPensionTrendPoint(BaseModel):
    fiscal_year: str
    estimate_type: str
    pay_and_allowances_inr: Decimal
    civil_pension_inr: Decimal
    defence_pension_inr: Decimal
    railway_pension_inr: Decimal
    total_pay_pension_inr: Decimal
    revenue_expenditure_inr: Decimal
    share_of_rev_exp_pct: float


class PayPensionResponse(BaseModel):
    fiscal_year: str
    available_fiscal_years: list[str]
    total_pay_and_allowances_inr: Decimal
    total_pensions_inr: Decimal
    combined_establishment_inr: Decimal
    revenue_expenditure_inr: Decimal
    combined_share_of_rev_exp_pct: float
    components: list[PayPensionOutflowOut]
    trend: list[PayPensionTrendPoint]
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"


class PostingCircularOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    circular_id: uuid.UUID
    order_ref_no: str
    title: str
    circular_type: str
    cadre_service: str
    officer_name: str
    batch_year: int | None = None
    from_designation: str | None = None
    from_department: str | None = None
    to_designation: str
    to_department: str
    ministry_or_state: str
    effective_date: date
    official_record_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    source_url: str | None = None
    entity_links_count: int = 0
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"


class NodalOfficerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    record_id: uuid.UUID
    department_id: uuid.UUID
    department_name: str | None = None
    ministry_or_state: str | None = None
    designation: str
    officer_name: str | None = None
    cadre_service: str | None = None
    batch_year: int | None = None
    service_group: str | None = None
    posting_type: str | None = None
    office_email: str | None = None
    office_landline: str | None = None
    jurisdiction: str | None = None
    as_of_date: date | None = None
    entity_links_count: int = 0


class WorkforceOverviewResponse(BaseModel):
    fiscal_year: str
    entity_level: str
    available_fiscal_years: list[str]
    total_sanctioned: int
    total_filled: int
    total_vacant: int
    overall_vacancy_rate_pct: float
    total_pay_and_allowances_inr: Decimal
    total_pensions_inr: Decimal
    combined_share_of_rev_exp_pct: float
    total_posting_circulars: int
    total_nodal_officers: int
    group_breakdown: list[GroupStrengthSummary]
    top_vacant_entities: list[WorkforceStrengthOut]
    top_filled_entities: list[WorkforceStrengthOut]
    official_disclosures_count: int = 0
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "ESTIMATE"


class WorkforceComparisonItem(BaseModel):
    ministry_or_state: str
    department_name: str
    entity_level: str
    sanctioned_a: int
    sanctioned_b: int
    sanctioned_delta: int
    filled_a: int
    filled_b: int
    filled_delta: int
    vacant_a: int
    vacant_b: int
    vacant_delta: int
    vacancy_rate_a_pct: float
    vacancy_rate_b_pct: float
    vacancy_rate_delta_pp: float
    pay_a_inr: Decimal
    pay_b_inr: Decimal
    pay_growth_pct: float | None = None


class WorkforceComparisonResponse(BaseModel):
    fy_a: str
    fy_b: str
    entity_level: str
    total_sanctioned_a: int
    total_sanctioned_b: int
    total_filled_a: int
    total_filled_b: int
    total_vacant_a: int
    total_vacant_b: int
    vacancy_rate_a_pct: float
    vacancy_rate_b_pct: float
    items: list[WorkforceComparisonItem]
