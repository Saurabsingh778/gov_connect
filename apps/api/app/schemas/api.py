"""Pydantic v2 response schemas for GovConnect API v1."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generic, TypeVar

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
