import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Source(Base):
    __tablename__ = "sources"

    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    portal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    tier: Mapped[str] = mapped_column(String(32), nullable=False, default="TIER_2_DAILY")
    polling_cron: Mapped[str] = mapped_column(String(64), nullable=False, default="0 2 * * *")
    health_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class GeoRegion(Base):
    """Canonical Local Government Directory (LGD) geography spine."""

    __tablename__ = "geo_regions"

    region_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lgd_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # STATE, DISTRICT, SUBDISTRICT
    parent_lgd_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    state_lgd_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    aliases_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("level", "lgd_code", name="uq_geo_regions_level_lgd"),
    )


class RawDocument(Base):
    __tablename__ = "raw_documents"

    doc_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.source_id", ondelete="RESTRICT"), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    s3_key: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    extractor_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v0.2.0")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("source_id", "sha256_hash", name="uq_raw_documents_source_hash"),
    )


class Department(Base):
    __tablename__ = "departments"

    department_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    ministry_or_state: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    level: Mapped[str] = mapped_column(String(32), nullable=False)  # CENTRAL, STATE, PSU, MUNICIPAL
    parent_dept_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    official_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("name", "level", name="uq_departments_name_level"),
    )


class Tender(Base):
    __tablename__ = "tenders"

    tender_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    official_ref_no: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True, index=True)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.source_id"), nullable=False, index=True)
    estimated_value_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    bid_open_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bid_close_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN", index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    district: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    geom: Mapped[Any | None] = mapped_column(Geometry(geometry_type="POINT", srid=4326), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("source_id", "official_ref_no", name="uq_tenders_source_ref"),
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"

    version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    parent_entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    parent_entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    version_num: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    doc_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("raw_documents.doc_id", ondelete="RESTRICT"), nullable=False)
    extracted_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    diff_summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("parent_entity_id", "version_num", name="uq_doc_versions_entity_ver"),
    )


class Project(Base):
    __tablename__ = "projects"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    official_project_code: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    sector: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    district: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    sanctioned_budget_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expected_completion: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PLANNED", index=True)
    geom: Mapped[Any | None] = mapped_column(Geometry(geometry_type="POINT", srid=4326), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class OfficialDirectory(Base):
    __tablename__ = "official_directory"

    record_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.department_id"), nullable=False, index=True)
    designation: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    officer_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    office_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    jurisdiction: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sanctioned_strength: Mapped[int | None] = mapped_column(Integer, nullable=True)
    filled_strength: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cadre_service: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    batch_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    service_group: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    posting_type: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    office_landline: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ministry_or_state: Mapped[str | None] = mapped_column(String(180), nullable=True, index=True)
    source_doc_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=False)
    as_of_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class OgdRecord(Base):
    """Flexible structured store for any data.gov.in OGD API resource."""

    __tablename__ = "ogd_records"

    ogd_record_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource_title: Mapped[str] = mapped_column(String(300), nullable=False)
    sector: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    district: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    source_doc_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("resource_id", "record_hash", name="uq_ogd_records_resource_hash"),
    )


class EntityLink(Base):
    __tablename__ = "entity_links"

    link_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    from_type: Mapped[str] = mapped_column(String(32), nullable=False)
    from_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    to_type: Mapped[str] = mapped_column(String(32), nullable=False)
    to_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_entity_links_from", "from_type", "from_id"),
        Index("ix_entity_links_to", "to_type", "to_id"),
        UniqueConstraint("from_type", "from_id", "to_type", "to_id", "relation_type", name="uq_entity_links_edge"),
    )


class Watchlist(Base):
    __tablename__ = "watchlists"

    watchlist_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    filter_query_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    alert_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="IN_APP")
    frequency: Mapped[str] = mapped_column(String(32), nullable=False, default="DAILY")
    last_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SearchChunk(Base):
    """Phase 5 hybrid semantic + full-text search index chunk."""

    __tablename__ = "search_chunks"

    chunk_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    embedding_json: Mapped[list[float]] = mapped_column(JSONB, nullable=False, default=list)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", name="uq_search_chunks_entity"),
    )


class WatchlistAlert(Base):
    """Deduplicated alert generated when a live tender or project matches a user watchlist."""

    __tablename__ = "watchlist_alerts"

    alert_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    watchlist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("watchlists.watchlist_id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    entity_title: Mapped[str] = mapped_column(Text, nullable=False)
    match_reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("watchlist_id", "entity_type", "entity_id", name="uq_watchlist_alerts_match"),
    )


class IssueReport(Base):
    """Human-in-the-loop data/OCR inaccuracy flag queue."""

    __tablename__ = "issue_reports"

    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    issue_category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ApiKey(Base):
    """Phase 6 scoped developer API keys (only SHA-256 hash is persisted)."""

    __tablename__ = "api_keys"

    key_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    scopes_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, nullable=False, default=600)
    owner_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class WebhookDelivery(Base):
    """Phase 6 outbound HMAC-signed webhook delivery audit log for watchlist alerts."""

    __tablename__ = "webhook_deliveries"

    delivery_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    watchlist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("watchlists.watchlist_id", ondelete="CASCADE"), nullable=False, index=True
    )
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("watchlist_alerts.alert_id", ondelete="SET NULL"), nullable=True
    )
    target_url: Mapped[str] = mapped_column(Text, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, default="watchlist.alert")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    signature_header: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PipelineRun(Base):
    """Phase 6 tiered background scheduler execution ledger."""

    __tablename__ = "pipeline_runs"

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    tier: Mapped[str] = mapped_column(String(32), nullable=False, default="TIER_2_DAILY")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="RUNNING", index=True)
    records_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FiscalFlow(Base):
    """Phase 7 public money flow ledger (Earning -> Borrowing -> Allocation -> Expenditure)."""

    __tablename__ = "fiscal_flows"

    flow_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fiscal_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # e.g. FY2026-27
    period: Mapped[str] = mapped_column(String(16), nullable=False, default="ANNUAL", index=True)  # ANNUAL, Q1..Q4
    estimate_type: Mapped[str] = mapped_column(String(24), nullable=False, default="BUDGET_ESTIMATE")
    flow_stage: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # EARNING, BORROWING, ALLOCATION, EXPENDITURE
    category: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    sub_category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    method: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # DIRECT_TAX, GST, SOVEREIGN_BOND, DBT_PFMS, etc.
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    flow_code: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    parent_flow_code: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    depth_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1, index=True)
    demand_no: Mapped[str | None] = mapped_column(String(32), nullable=True)
    major_head_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    ministry_name: Mapped[str | None] = mapped_column(String(180), nullable=True, index=True)
    account_type: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    budget_estimate_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    revised_estimate_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    actual_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    share_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "fiscal_year",
            "period",
            "estimate_type",
            "flow_stage",
            "category",
            "method",
            name="uq_fiscal_flows_key",
        ),
    )


class PublicDebtInstrument(Base):
    """Phase 7 domestic and external sovereign borrowing/loan instruments."""

    __tablename__ = "public_debt_instruments"

    instrument_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fiscal_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    instrument_code: Mapped[str] = mapped_column(String(80), nullable=False)
    lender_or_market: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    instrument_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # DOMESTIC_GSEC, NSSF, TBILL, MULTILATERAL_LOAN, STATE_CAPEX_LOAN
    principal_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    interest_rate_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    maturity_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    linked_project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.project_id"), nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("fiscal_year", "instrument_code", name="uq_public_debt_fy_code"),
    )


class DisbursementTranche(Base):
    """Phase 7 scheme/program fund release & utilization ledger (How & When money reaches ground)."""

    __tablename__ = "disbursement_tranches"

    tranche_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fiscal_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    scheme_or_program: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    disbursement_method: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    release_quarter: Mapped[str] = mapped_column(String(16), nullable=False, default="FULL_YEAR")
    sanctioned_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    released_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    utilized_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    beneficiary_or_scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("fiscal_year", "scheme_or_program", "release_quarter", name="uq_tranche_fy_scheme_qtr"),
    )


class StateFiscalTransfer(Base):
    """Phase 7.2 state-wise Central Tax Devolution, Finance Commission Grants & 50-Yr Capex Loans (10-Year Series)."""

    __tablename__ = "state_fiscal_transfers"

    transfer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fiscal_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    fc_cycle: Mapped[str] = mapped_column(String(24), nullable=False)  # 14TH_FC, 15TH_FC, 16TH_FC
    devolution_share_pct: Mapped[float] = mapped_column(Float, nullable=False)
    tax_devolution_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    fc_grants_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    capex_loan_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False, default=Decimal("0"))
    total_transfer_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("fiscal_year", "state", name="uq_state_fiscal_transfer_fy_state"),
    )


class WorkforceStrength(Base):
    """Phase 8 Sanctioned vs. Filled vs. Vacant Strength by Ministry/Department/State & Group (DoE PRU & Union Budget)."""

    __tablename__ = "workforce_strength"

    strength_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fiscal_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    entity_level: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # CENTRAL_MINISTRY, STATE_CADRE, PSU_CPSE
    ministry_or_state: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    department_name: Mapped[str] = mapped_column(String(220), nullable=False)
    demand_no: Mapped[str | None] = mapped_column(String(32), nullable=True)
    service_group: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # GROUP_A, GROUP_B, GROUP_C, TOTAL
    sanctioned_strength: Mapped[int] = mapped_column(Integer, nullable=False)
    filled_strength: Mapped[int] = mapped_column(Integer, nullable=False)
    vacant_strength: Mapped[int] = mapped_column(Integer, nullable=False)
    vacancy_rate_pct: Mapped[float] = mapped_column(Float, nullable=False)
    pay_and_allowances_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    as_of_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "fiscal_year",
            "entity_level",
            "ministry_or_state",
            "department_name",
            "service_group",
            name="uq_workforce_strength_key",
        ),
    )


class PayPensionOutflow(Base):
    """Phase 8 Pay & Pension Outflow Ledger directly linked to Phase 7 fiscal_flows."""

    __tablename__ = "pay_pension_outflows"

    outflow_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fiscal_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    component_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    ministry_or_head: Mapped[str] = mapped_column(String(180), nullable=False)
    major_head_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    linked_flow_code: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    revenue_expenditure_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    share_of_rev_exp_pct: Mapped[float] = mapped_column(Float, nullable=False)
    headcount_covered: Mapped[int | None] = mapped_column(Integer, nullable=True)
    per_capita_annual_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    estimate_type: Mapped[str] = mapped_column(String(24), nullable=False, default="BUDGET_ESTIMATE")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "fiscal_year",
            "component_type",
            "ministry_or_head",
            name="uq_pay_pension_outflow_key",
        ),
    )


class PublicPostingCircular(Base):
    """Phase 8 DPDP-compliant Public Transfer/Posting Circulars & PSU Board Disclosures linked into entity_links."""

    __tablename__ = "public_posting_circulars"

    circular_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_ref_no: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    circular_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    cadre_service: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    officer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    batch_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    from_designation: Mapped[str | None] = mapped_column(String(220), nullable=True)
    from_department: Mapped[str | None] = mapped_column(String(220), nullable=True)
    to_designation: Mapped[str] = mapped_column(String(220), nullable=False)
    to_department: Mapped[str] = mapped_column(String(220), nullable=False)
    ministry_or_state: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    official_record_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("official_directory.record_id"), nullable=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ScrapedSignal(Base):
    """Phase 9 live civic intelligence signal scraped from official Indian government portals (PIB, RBI, CAG, DoPT/PESB)."""

    __tablename__ = "scraped_signals"

    signal_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scraper_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    signal_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    ministry_or_agency: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    severity_or_tag: Mapped[str] = mapped_column(String(32), nullable=False, default="ROUTINE", index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("scraper_code", "external_id", name="uq_scraped_signals_scraper_ext"),
    )


class ScraperRun(Base):
    """Phase 9 Mission Control execution ledger for live & scheduled civic scrapers."""

    __tablename__ = "scraper_runs"

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scraper_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(24), nullable=False, default="LIVE_HTTP")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="SUCCESS", index=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    items_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    items_new: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    items_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    entity_links_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Contractor(Base):
    """Phase 10.2 canonical public-procurement contractor entity (DPDP-safe corporate record)."""

    __tablename__ = "contractors"

    contractor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    canonical_name: Mapped[str] = mapped_column(String(240), unique=True, nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(240), unique=True, nullable=False, index=True)
    registration_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, default="PRIVATE_LTD")
    headquarters_state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    primary_sector: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    total_awards_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_award_value_inr: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False, default=Decimal("0.00"))
    active_debarments_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    historical_debarments_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, index=True)
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False, default="LOW", index=True)
    is_debarred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    data_provenance: Mapped[str] = mapped_column(String(24), nullable=False, default="OFFICIAL", index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ContractAward(Base):
    """Phase 10.2 Award of Contract (AOC) ledger linking Tenders, Departments, and Contractors."""

    __tablename__ = "contract_awards"

    award_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    award_ref_no: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    tender_ref_no: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    tender_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tenders.tender_id"), nullable=True, index=True)
    contractor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contractors.contractor_id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True, index=True)
    ministry_or_agency: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    sector: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    award_value_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    estimated_value_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    bidder_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    award_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    completion_status: Mapped[str] = mapped_column(String(32), nullable=False, default="AWARDED", index=True)
    portal_source: Mapped[str] = mapped_column(String(80), nullable=False, default="cppp_award_of_contract", index=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    data_provenance: Mapped[str] = mapped_column(String(24), nullable=False, default="OFFICIAL", index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DebarmentOrder(Base):
    """Phase 10.2 Debarment / Blacklist / Suspension Orders (CPPP, GeM, NHAI, Indian Railways)."""

    __tablename__ = "debarment_orders"

    debarment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_ref_no: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    contractor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contractors.contractor_id", ondelete="CASCADE"), nullable=False, index=True
    )
    issuing_authority: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    reason_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reason_summary: Mapped[str] = mapped_column(Text, nullable=False)
    order_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    debarment_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    debarment_end_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="HIGH", index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    portal_source: Mapped[str] = mapped_column(String(80), nullable=False, default="debarment_watchlists", index=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    data_provenance: Mapped[str] = mapped_column(String(24), nullable=False, default="OFFICIAL", index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DistrictWork(Base):
    """Phase 10.3 District-Level Public Works (PMGSY omms.nic.in, MPLADS mplads.gov.in, eGramSwaraj)."""

    __tablename__ = "district_works"

    work_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    work_ref_no: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    scheme: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # PMGSY, MPLADS, EGRAMSWARAJ
    state: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    district: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    district_lgd_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    block_or_constituency: Mapped[str | None] = mapped_column(String(200), nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    sector: Mapped[str] = mapped_column(String(120), nullable=False, default="Rural Infrastructure", index=True)
    implementing_agency: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contractor_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    sanctioned_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    expenditure_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    utilization_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    physical_length_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="IN_PROGRESS", index=True)
    sanctioned_year: Mapped[str | None] = mapped_column(String(16), nullable=True)
    completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    portal_source: Mapped[str] = mapped_column(String(80), nullable=False, default="district_works_portals", index=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    data_provenance: Mapped[str] = mapped_column(String(24), nullable=False, default="OFFICIAL", index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class EnvironmentalClearance(Base):
    """Phase 10.3 PARIVESH Environmental, Forest, CRZ & Wildlife Clearances (parivesh.nic.in)."""

    __tablename__ = "environmental_clearances"

    clearance_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    proposal_no: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    clearance_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # EC, FC, CRZ, WILDLIFE
    project_name: Mapped[str] = mapped_column(Text, nullable=False)
    proponent_name: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)
    highway_or_project_code: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    district: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    sector: Mapped[str] = mapped_column(String(120), nullable=False, default="Infrastructure", index=True)
    stage: Mapped[str] = mapped_column(String(64), nullable=False, default="APPLIED", index=True)
    is_stalled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    stall_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    forest_area_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    project_cost_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    applied_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    decision_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    portal_source: Mapped[str] = mapped_column(String(80), nullable=False, default="parivesh_clearances", index=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    data_provenance: Mapped[str] = mapped_column(String(24), nullable=False, default="OFFICIAL", index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class LandGazetteNotice(Base):
    """Phase 10.3 NHAI / MoRTH Section 3A, 3D, 3G & RFCTLARR Land Acquisition Gazette Notices (egazette.gov.in)."""

    __tablename__ = "land_gazette_notices"

    notice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    gazette_ref_no: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    section_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # NH_ACT_3A, NH_ACT_3D, NH_ACT_3G, RFCTLARR_11, RFCTLARR_19
    highway_or_project_code: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    issuing_authority: Mapped[str] = mapped_column(String(255), nullable=False, default="Ministry of Road Transport and Highways (MoRTH)", index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    district: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    villages_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    land_area_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    published_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    portal_source: Mapped[str] = mapped_column(String(80), nullable=False, default="nhai_land_gazettes", index=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    data_provenance: Mapped[str] = mapped_column(String(24), nullable=False, default="OFFICIAL", index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SovereignYieldAuction(Base):
    """Phase 10.4 RBI Weekly State Development Loan (SDL / SGS) & G-Sec Borrowing Yield Auctions."""

    __tablename__ = "sovereign_yield_auctions"

    auction_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    auction_ref_no: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    instrument_category: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # SDL, GSEC, TBILL
    security_name: Mapped[str] = mapped_column(String(200), nullable=False)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    fiscal_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    auction_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    maturity_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    tenor_years: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    is_reissue: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notified_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    accepted_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    cut_off_yield_pct: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    weighted_avg_yield_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    cut_off_price_inr: Mapped[float | None] = mapped_column(Float, nullable=True)
    benchmark_gsec_10y_yield_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    spread_over_gsec_bps: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    bid_cover_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    portal_source: Mapped[str] = mapped_column(String(80), nullable=False, default="rbi_sdl_gsec_yields", index=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_doc_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.doc_id"), nullable=True)
    data_provenance: Mapped[str] = mapped_column(String(24), nullable=False, default="OFFICIAL", index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ProofDocument(Base):
    """Phase 10.4b verified official proof document (PDF, CSV, TXT, XLSX, DOCX, XML) harvested from scraped portals."""

    __tablename__ = "proof_documents"

    proof_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    signal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scraped_signals.signal_id", ondelete="CASCADE"), nullable=False, index=True
    )
    raw_doc_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("raw_documents.doc_id"), nullable=True, index=True
    )
    scraper_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    document_url: Mapped[str] = mapped_column(Text, nullable=False)
    document_url_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    document_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False, default="PDF", index=True)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False, default="application/pdf")
    discovery_method: Mapped[str] = mapped_column(String(32), nullable=False, default="HTML_ANCHOR")
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="DISCOVERED_ONLY", index=True
    )
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    byte_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extracted_text_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    pii_redactions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    s3_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("signal_id", "document_url_hash", name="uq_proof_documents_signal_url_hash"),
    )
