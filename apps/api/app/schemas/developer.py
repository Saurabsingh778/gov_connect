"""Pydantic v2 schemas for GovConnect Phase 6: Developer API Keys, Open Exports, Connector SDK & Webhooks."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    scopes: list[str] = Field(
        default_factory=lambda: ["read:tenders", "read:projects", "read:directory", "read:exports"]
    )
    owner_email: str | None = Field(default=None, max_length=255)
    rate_limit_per_minute: int = Field(default=600, ge=60, le=5000)


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key_id: uuid.UUID
    name: str
    key_prefix: str
    scopes: list[str]
    rate_limit_per_minute: int
    owner_email: str | None = None
    is_active: bool
    last_used_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime | None = None


class ApiKeyCreateResponse(ApiKeyOut):
    """Returned once upon key creation with the plaintext secret key."""

    api_key: str


class ConnectorPluginOut(BaseModel):
    source_code: str
    portal_name: str
    base_url: str
    tier: str
    entity_kind: str
    states_covered: list[str]
    supports_corrigenda: bool
    version: str
    description: str


class WebhookDispatchRequest(BaseModel):
    target_url: str = Field(..., min_length=8, max_length=1000)
    unread_only: bool = True
    max_alerts: int = Field(default=20, ge=1, le=100)
    dry_run: bool = False


class WebhookDeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    delivery_id: uuid.UUID
    watchlist_id: uuid.UUID
    alert_id: uuid.UUID | None = None
    target_url: str
    event_type: str
    status: str
    http_status: int | None = None
    attempt_count: int
    signature_header: str | None = None
    error_message: str | None = None
    delivered_at: datetime | None = None
    created_at: datetime | None = None


class WebhookDispatchResponse(BaseModel):
    watchlist_id: uuid.UUID
    target_url: str
    alerts_dispatched: int
    status: str
    http_status: int | None = None
    signature_header: str
    dry_run: bool = False
    error_message: str | None = None


class PipelineRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: uuid.UUID
    job_name: str
    tier: str
    status: str
    records_processed: int
    summary_json: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    finished_at: datetime | None = None
