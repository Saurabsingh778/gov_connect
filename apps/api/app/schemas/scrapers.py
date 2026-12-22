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


class ScrapedSignalDetailOut(ScrapedSignalOut):
    entity_links: list[ResolvedEntityLinkOut] = []
    fiscal_flows: list[LinkedFiscalFlowOut] = []
    workforce: LinkedWorkforceSummaryOut | None = None
    related_tenders: list[LinkedTenderOut] = []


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


class ScrapersStatusResponse(BaseModel):
    total_scrapers: int
    total_signals: int
    audit_red_flags_count: int
    sovereign_debt_signals_count: int
    total_runs: int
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
