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
    entity_links_count: int = 0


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
