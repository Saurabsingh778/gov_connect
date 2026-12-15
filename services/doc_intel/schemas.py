"""Canonical Pydantic v2 extraction schemas for GovConnect."""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, HttpUrl, field_validator

from services.doc_intel.pii_scrubber import is_allowed_official_email


class ProvenanceRef(BaseModel):
    source_code: str = Field(..., min_length=2, max_length=100)
    source_url: HttpUrl
    raw_doc_sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    page_number: int | None = Field(default=None, ge=1)
    captured_at: datetime


class TenderStatus(str, Enum):
    OPEN = "OPEN"
    EXTENDED = "EXTENDED"
    CLOSED = "CLOSED"
    AWARDED = "AWARDED"
    CANCELLED = "CANCELLED"


class ExtractedTender(BaseModel):
    official_ref_no: str = Field(..., min_length=3, max_length=160)
    title: str = Field(..., min_length=5)
    department_name: str = Field(..., min_length=2)
    state: str | None = None
    district: str | None = None
    estimated_value_inr: Decimal | None = Field(default=None, ge=0)
    emd_amount_inr: Decimal | None = Field(default=None, ge=0)
    bid_open_date: datetime | None = None
    bid_close_date: datetime | None = None
    status: TenderStatus = TenderStatus.OPEN
    version_num: int = Field(default=1, ge=1)
    is_corrigendum: bool = False
    parent_ref_no: str | None = None
    provenance: ProvenanceRef

    @field_validator("bid_close_date")
    @classmethod
    def validate_close_after_open(cls, v: datetime | None, info) -> datetime | None:
        open_dt = info.data.get("bid_open_date")
        if v is not None and open_dt is not None and v < open_dt:
            raise ValueError("bid_close_date cannot be earlier than bid_open_date")
        return v


class ExtractedProject(BaseModel):
    official_project_code: str | None = None
    name: str = Field(..., min_length=3)
    sector: str = Field(..., min_length=2)
    department_name: str = Field(..., min_length=2)
    state: str | None = None
    district: str | None = None
    sanctioned_budget_inr: Decimal | None = Field(default=None, ge=0)
    start_date: date | None = None
    expected_completion: date | None = None
    status: str = "PLANNED"
    provenance: ProvenanceRef


class ExtractedOfficialRecord(BaseModel):
    department_name: str = Field(..., min_length=2)
    designation: str = Field(..., min_length=2)
    officer_name: str | None = None
    office_email: str | None = None
    jurisdiction: str | None = None
    sanctioned_strength: int | None = Field(default=None, ge=0)
    filled_strength: int | None = Field(default=None, ge=0)
    as_of_date: date | None = None
    provenance: ProvenanceRef

    @field_validator("office_email")
    @classmethod
    def enforce_official_email_only(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not is_allowed_official_email(v):
            raise ValueError("Only official government/public-sector email domains are permitted")
        return v.strip().lower()
