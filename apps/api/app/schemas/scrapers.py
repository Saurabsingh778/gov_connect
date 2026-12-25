"""Pydantic v2 response schemas for GovConnect Phase 9 & 9.2: Live Autonomous Civic Scrapers + Bilingual HI<->EN."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ScrapedSignalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    signal_id: uuid.UUID
    scraper_code: str
    signal_type: str
    external_id: str
    title: str
    summary: str | None = None
    source_lang: Literal["en", "hi"] = "en"
    title_en: str | None = None
    title_hi: str | None = None
    summary_en: str | None = None
    summary_hi: str | None = None
    translation_mode: str | None = None
    ministry_or_agency: str | None = None
    state: str | None = None
    amount_inr: Decimal | None = None
    severity_or_tag: str
    published_at: datetime | None = None
    source_url: str
    content_hash: str
    raw_metadata_json: dict[str, Any] = {}
    scraped_at: datetime
    data_provenance: Literal["OFFICIAL", "ESTIMATE", "SAMPLE"] = "OFFICIAL"
    entity_links_count: int = 0
    proof_documents_count: int = 0
    has_verified_proof: bool = False
    primary_proof_raw_doc_id: uuid.UUID | None = None


class LinkedFiscalFlowOut(BaseModel):
    flow_id: uuid.UUID
    fiscal_year: str
    flow_stage: str
    category: str
    sub_category: str | None = None
    ministry_name: str | None = None
    demand_no: str | None = None
    major_head_code: str | None = None
    account_type: str | None = None
    amount_inr: Decimal
    budget_estimate_inr: Decimal | None = None
    revised_estimate_inr: Decimal | None = None
    share_pct: float | None = None
    link_source: str = "MINISTRY_MATCH"


class LinkedWorkforceGroupOut(BaseModel):
    service_group: str
    sanctioned_strength: int
    filled_strength: int
    vacant_strength: int
    vacancy_rate_pct: float


class LinkedWorkforceSummaryOut(BaseModel):
    fiscal_year: str
    entity_level: str
    ministry_or_state: str
    total_sanctioned: int
    total_filled: int
    total_vacant: int
    vacancy_rate_pct: float
    pay_and_allowances_inr: Decimal | None = None
    groups: list[LinkedWorkforceGroupOut] = []


class LinkedTenderOut(BaseModel):
    tender_id: uuid.UUID
    official_ref_no: str
    title: str
    department_name: str | None = None
    estimated_value_inr: Decimal | None = None
    status: str
    state: str | None = None
    district: str | None = None
    bid_close_date: datetime | None = None


class ResolvedEntityLinkOut(BaseModel):
    link_id: uuid.UUID
    from_type: str
    from_id: uuid.UUID
    to_type: str
    to_id: uuid.UUID
    relation_type: str
    confidence_score: float
    target_label: str | None = None


class ProofDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    proof_id: uuid.UUID
    signal_id: uuid.UUID
    raw_doc_id: uuid.UUID | None = None
    scraper_code: str
    document_url: str
    document_title: str | None = None
    file_type: str
    mime_type: str
    discovery_method: str
    verification_status: str
    sha256_hash: str | None = None
    byte_size: int | None = None
    page_count: int | None = None
    row_count: int | None = None
    extracted_text_preview: str | None = None
    extracted_amount_inr: Decimal | None = None
    pii_redactions: int = 0
    http_status: int | None = None
    s3_key: str | None = None
    error_message: str | None = None
    metadata_json: dict[str, Any] = {}
    discovered_at: datetime
    fetched_at: datetime | None = None
    preview_url: str | None = None
    download_url: str | None = None
    signal_title: str | None = None


class ScrapedSignalDetailOut(ScrapedSignalOut):
    entity_links: list[ResolvedEntityLinkOut] = []
    fiscal_flows: list[LinkedFiscalFlowOut] = []
    workforce: LinkedWorkforceSummaryOut | None = None
    related_tenders: list[LinkedTenderOut] = []
    proof_documents: list[ProofDocumentOut] = []


class ScraperRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: uuid.UUID
    scraper_code: str
    mode: str
    status: str
    http_status: int | None = None
    items_fetched: int
    items_new: int
    items_updated: int
    entity_links_created: int
    duration_ms: int
    error_message: str | None = None
    started_at: datetime
    finished_at: datetime | None = None


class ScraperCardStatus(BaseModel):
    scraper_code: str
    display_name: str
    portal_url: str
    signal_type: str
    description: str
    total_signals: int
    last_run_status: str | None = None
    last_run_mode: str | None = None
    last_run_at: datetime | None = None
    last_items_fetched: int = 0
    last_items_new: int = 0
    last_duration_ms: int = 0
    proofs_verified_count: int = 0
    proof_coverage_pct: float = 0.0


class ScrapersStatusResponse(BaseModel):
    total_scrapers: int
    total_signals: int
    audit_red_flags_count: int
    sovereign_debt_signals_count: int
    total_runs: int
    verified_proofs_count: int = 0
    scrapers: list[ScraperCardStatus]


class TriggerScrapeResponse(BaseModel):
    requested_scraper: str
    runs_executed: int
    total_items_fetched: int
    total_items_new: int
    total_entity_links_created: int
    total_watchlist_alerts_created: int = 0
    results: list[dict[str, Any]]


class TranslateSignalRequest(BaseModel):
    signal_id: uuid.UUID | None = None
    text: str | None = None
    target_lang: Literal["en", "hi"] = "en"


class TranslateSignalResponse(BaseModel):
    signal_id: uuid.UUID | None = None
    source_lang: Literal["en", "hi"]
    target_lang: Literal["en", "hi"]
    translated_title: str
    translated_summary: str | None = None
    translation_mode: str


class BatchTranslateResponse(BaseModel):
    target_lang: Literal["en", "hi"]
    signals_processed: int
    signals_translated_live: int
    signals_glossary_fallback: int


class ScraperProofCoverageOut(BaseModel):
    scraper_code: str
    display_name: str
    total_signals: int
    signals_with_proof: int
    verified_proofs: int
    proof_coverage_pct: float
    file_types: dict[str, int] = {}


class ProofVaultSummaryResponse(BaseModel):
    total_signals: int
    signals_with_verified_proof: int
    overall_coverage_pct: float
    total_proofs: int
    verified_proofs: int
    discovered_only_proofs: int
    failed_proofs: int
    total_bytes_archived: int
    total_pii_redactions: int
    by_file_type: dict[str, int] = {}
    scrapers: list[ScraperProofCoverageOut] = []


class ProofHarvestResponse(BaseModel):
    scraper_code: str
    signal_id: str | None = None
    signals_scanned: int
    signals_with_proofs: int
    candidates_discovered: int
    proofs_verified: int
    proofs_discovered_only: int
    proofs_failed: int
    entity_links_created: int
    bytes_archived: int
    pii_redactions: int
    by_file_type: dict[str, int] = {}
    proofs_indexed: int = 0
