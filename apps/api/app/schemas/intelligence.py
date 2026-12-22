"""Pydantic v2 schemas for GovConnect Phase 5 Intelligence, Watchlists, Analytics & Issue Reporting."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SemanticSearchHit(BaseModel):
    chunk_id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    title: str
    snippet: str
    semantic_score: float
    lexical_score: float
    hybrid_score: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class SemanticSearchResponse(BaseModel):
    query: str
    total_indexed: int
    hits: list[SemanticSearchHit]


class QARequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)
    entity_type: str | None = Field(default=None)
    state: str | None = Field(default=None)
    top_k: int = Field(default=6, ge=1, le=15)


class QACitation(BaseModel):
    citation_index: int
    entity_type: str
    entity_id: uuid.UUID
    title: str
    ref_no: str | None = None
    state: str | None = None
    value_inr: str | None = None
    hybrid_score: float


class QAResponse(BaseModel):
    question: str
    grounded: bool
    answer: str
    citations: list[QACitation] = Field(default_factory=list)


class WatchlistCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    user_ref: str = Field(default="workspace-default", min_length=1, max_length=128)
    filter_query_json: dict[str, Any] = Field(default_factory=dict)
    alert_channel: Literal["IN_APP", "EMAIL", "WEBHOOK"] = "IN_APP"


class WatchlistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    watchlist_id: uuid.UUID
    user_ref: str
    name: str
    filter_query_json: dict[str, Any]
    alert_channel: str
    last_notified_at: datetime | None = None
    created_at: datetime | None = None
    total_alerts: int = 0
    unread_alerts: int = 0


class WatchlistAlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    alert_id: uuid.UUID
    watchlist_id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    entity_title: str
    match_reason: str
    is_read: bool
    created_at: datetime | None = None


class WatchlistEvaluateResponse(BaseModel):
    watchlist_id: uuid.UUID
    new_alerts_created: int
    total_alerts: int
    unread_alerts: int


class UnreadAlertsCountResponse(BaseModel):
    unread_count: int
    total_alerts: int
    signal_unread_count: int = 0
    watchlists_count: int = 0


class AnalyticsBucket(BaseModel):
    label: str
    count: int
    total_value_inr: Decimal = Decimal("0")


class AnalyticsOverviewResponse(BaseModel):
    cached: bool = False
    total_tenders: int
    total_projects: int
    total_project_budget_inr: Decimal
    total_search_chunks: int
    open_issues_count: int
    top_sectors: list[AnalyticsBucket]
    top_states: list[AnalyticsBucket]
    tender_statuses: list[AnalyticsBucket]
    project_statuses: list[AnalyticsBucket]
    department_levels: list[AnalyticsBucket]


class IssueReportCreate(BaseModel):
    entity_type: Literal["TENDER", "PROJECT", "OFFICIAL", "DEPARTMENT"]
    entity_id: uuid.UUID
    issue_category: Literal[
        "OCR_ERROR",
        "WRONG_STATE",
        "WRONG_VALUE",
        "DUPLICATE",
        "STALE_DATA",
        "PII_CONCERN",
        "OTHER",
    ]
    description: str = Field(..., min_length=5, max_length=2000)
    reporter_ref: str | None = Field(default=None, max_length=128)


class IssueReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    issue_id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    issue_category: str
    description: str
    reporter_ref: str | None = None
    status: str
    created_at: datetime | None = None
