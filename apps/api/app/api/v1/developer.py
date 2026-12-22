"""GovConnect Phase 6 API Routes: Scoped Developer API Keys, Open Exports (JSON/CSV/GeoJSON),
Connector SDK Catalog, Pipeline Run Ledger & Outbound Watchlist Webhook Dispatcher.
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_keys import generate_api_key, normalize_scopes
from app.core.auth import AuthPrincipal, enforce_optional_key_scope, require_admin_key, require_scope
from app.core.config import settings
from app.db.models import (
    ApiKey,
    Department,
    OfficialDirectory,
    PipelineRun,
    Project,
    Tender,
    Watchlist,
    WatchlistAlert,
    WebhookDelivery,
)
from app.db.session import get_db
from app.schemas.developer import (
    ApiKeyCreate,
    ApiKeyCreateResponse,
    ApiKeyOut,
    ConnectorPluginOut,
    PipelineRunOut,
    WebhookDeliveryOut,
    WebhookDispatchRequest,
    WebhookDispatchResponse,
)
from services.connectors.sdk import get_state_centroid, registry
from services.connectors.wave4 import state_ocds_connector as _wave4_reg  # noqa: F401
from services.connectors.wave5 import money_flow_connector as _wave5_reg  # noqa: F401
from services.intelligence.webhook_dispatcher import (
    build_watchlist_webhook_payload,
    send_webhook_http,
)

developer_router = APIRouter()


# ---------------------------------------------------------------------------
# Serialization Helpers for Open Exports (CSV / GeoJSON)
# ---------------------------------------------------------------------------


def serialize_records_to_csv(rows: list[dict[str, Any]], fieldnames: list[str]) -> str:
    """Serialize normalized records into an RFC 4180 UTF-8 CSV string."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in fieldnames})
    return buf.getvalue()


def serialize_records_to_geojson(rows: list[dict[str, Any]], *, entity_kind: str) -> dict[str, Any]:
    """Serialize tenders or projects into an RFC 7946 GeoJSON FeatureCollection."""
    features: list[dict[str, Any]] = []
    for row in rows:
        coords = get_state_centroid(row.get("state"))
        geometry = {"type": "Point", "coordinates": [coords[0], coords[1]]} if coords else None
        features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {**row, "entity_kind": entity_kind},
            }
        )
    return {
        "type": "FeatureCollection",
        "metadata": {
            "source": "GovConnect Open Data API v2.0",
            "entity_kind": entity_kind,
            "feature_count": len(features),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "features": features,
    }


# ---------------------------------------------------------------------------
# Scoped Developer API Keys
# ---------------------------------------------------------------------------


def _api_key_to_out(row: ApiKey) -> ApiKeyOut:
    return ApiKeyOut(
        key_id=row.key_id,
        name=row.name,
        key_prefix=row.key_prefix,
        scopes=list(row.scopes_json or []),
        rate_limit_per_minute=row.rate_limit_per_minute,
        owner_email=row.owner_email,
        is_active=row.is_active,
        last_used_at=row.last_used_at,
        expires_at=row.expires_at,
        created_at=row.created_at,
    )


@developer_router.post(
    "/developer/keys",
    response_model=ApiKeyCreateResponse,
    status_code=201,
    tags=["developer"],
)
async def create_developer_api_key(
    payload: ApiKeyCreate,
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_admin_key),
) -> ApiKeyCreateResponse:
    """Create a scoped read-only or watchlist API key. The plaintext key is shown once."""
    try:
        scopes = normalize_scopes(payload.scopes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    plaintext, prefix, key_hash = generate_api_key()
    row = ApiKey(
        key_id=uuid.uuid4(),
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        scopes_json=scopes,
        rate_limit_per_minute=payload.rate_limit_per_minute,
        owner_email=payload.owner_email.strip() if payload.owner_email else None,
        is_active=True,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)

    base = _api_key_to_out(row)
    return ApiKeyCreateResponse(**base.model_dump(), api_key=plaintext)


@developer_router.get("/developer/keys", response_model=list[ApiKeyOut], tags=["developer"])
async def list_developer_api_keys(
    include_revoked: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_admin_key),
) -> list[ApiKeyOut]:
    """List issued developer API keys (prefixes & scopes only; hashes are never exposed)."""
    stmt = select(ApiKey).order_by(ApiKey.created_at.desc())
    if not include_revoked:
        stmt = stmt.where(ApiKey.is_active.is_(True))
    rows = (await db.execute(stmt)).scalars().all()
    return [_api_key_to_out(r) for r in rows]


@developer_router.delete("/developer/keys/{key_id}", tags=["developer"])
async def revoke_developer_api_key(
    key_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_admin_key),
) -> dict[str, Any]:
    """Revoke an active developer API key immediately."""
    row = (await db.execute(select(ApiKey).where(ApiKey.key_id == key_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="API key not found")
    row.is_active = False
    await db.commit()
    return {"revoked": True, "key_id": str(key_id), "key_prefix": row.key_prefix}


# ---------------------------------------------------------------------------
# Public Connector SDK Catalog & Pipeline Run Ledger
# ---------------------------------------------------------------------------


@developer_router.get("/developer/connectors", response_model=list[ConnectorPluginOut], tags=["developer"])
async def list_sdk_connectors() -> list[ConnectorPluginOut]:
    """Return all registered portal connectors from the GovConnect Public Connector SDK."""
    return [ConnectorPluginOut(**m.to_dict()) for m in registry.list_manifests()]


@developer_router.get("/developer/pipeline-runs", response_model=list[PipelineRunOut], tags=["developer"])
async def list_pipeline_runs(
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[PipelineRunOut]:
    """Return recent automated tiered scheduler execution logs."""
    rows = (
        await db.execute(select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(limit))
    ).scalars().all()
    return [PipelineRunOut.model_validate(r) for r in rows]


# ---------------------------------------------------------------------------
# Bulk Open Data Exports (JSON / CSV / GeoJSON)
# ---------------------------------------------------------------------------


@developer_router.get("/exports/tenders", tags=["exports"])
async def export_tenders(
    format: Literal["json", "csv", "geojson"] = Query(default="json"),
    state: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=5000),
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal | None = Depends(enforce_optional_key_scope("read:exports")),
) -> Response:
    """Export normalized public tenders in JSON, RFC 4180 CSV, or RFC 7946 GeoJSON."""
    stmt = (
        select(Tender, Department.name.label("dept_name"))
        .outerjoin(Department, Tender.department_id == Department.department_id)
        .order_by(Tender.created_at.desc())
        .limit(limit)
    )
    if state:
        stmt = stmt.where(Tender.state.ilike(state.strip()))
    if status:
        stmt = stmt.where(Tender.status == status.strip().upper())

    rows_raw = (await db.execute(stmt)).all()
    records = [
        {
            "tender_id": str(t.tender_id),
            "official_ref_no": t.official_ref_no,
            "title": t.title,
            "department_name": dept_name,
            "state": t.state,
            "district": t.district,
            "estimated_value_inr": str(t.estimated_value_inr) if t.estimated_value_inr is not None else None,
            "bid_open_date": t.bid_open_date.isoformat() if t.bid_open_date else None,
            "bid_close_date": t.bid_close_date.isoformat() if t.bid_close_date else None,
            "status": t.status,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t, dept_name in rows_raw
    ]

    if format == "csv":
        fields = [
            "tender_id",
            "official_ref_no",
            "title",
            "department_name",
            "state",
            "district",
            "estimated_value_inr",
            "bid_open_date",
            "bid_close_date",
            "status",
            "created_at",
        ]
        csv_text = serialize_records_to_csv(records, fields)
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="govconnect_tenders.csv"'},
        )
    if format == "geojson":
        fc = serialize_records_to_geojson(records, entity_kind="TENDER")
        return JSONResponse(
            content=fc,
            media_type="application/geo+json",
            headers={"Content-Disposition": 'attachment; filename="govconnect_tenders.geojson"'},
        )
    return JSONResponse(content={"count": len(records), "items": records})


@developer_router.get("/exports/projects", tags=["exports"])
async def export_projects(
    format: Literal["json", "csv", "geojson"] = Query(default="json"),
    sector: str | None = Query(default=None),
    state: str | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=5000),
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal | None = Depends(enforce_optional_key_scope("read:exports")),
) -> Response:
    """Export public investment projects in JSON, RFC 4180 CSV, or RFC 7946 GeoJSON."""
    stmt = (
        select(Project, Department.name.label("dept_name"))
        .outerjoin(Department, Project.department_id == Department.department_id)
        .order_by(Project.sanctioned_budget_inr.desc().nullslast())
        .limit(limit)
    )
    if sector:
        stmt = stmt.where(Project.sector.ilike(f"%{sector.strip()}%"))
    if state:
        stmt = stmt.where(Project.state.ilike(state.strip()))

    rows_raw = (await db.execute(stmt)).all()
    records = [
        {
            "project_id": str(p.project_id),
            "official_project_code": p.official_project_code,
            "name": p.name,
            "sector": p.sector,
            "department_name": dept_name,
            "state": p.state,
            "district": p.district,
            "sanctioned_budget_inr": str(p.sanctioned_budget_inr) if p.sanctioned_budget_inr is not None else None,
            "start_date": p.start_date.isoformat() if p.start_date else None,
            "expected_completion": p.expected_completion.isoformat() if p.expected_completion else None,
            "status": p.status,
        }
        for p, dept_name in rows_raw
    ]

    if format == "csv":
        fields = [
            "project_id",
            "official_project_code",
            "name",
            "sector",
            "department_name",
            "state",
            "district",
            "sanctioned_budget_inr",
            "start_date",
            "expected_completion",
            "status",
        ]
        csv_text = serialize_records_to_csv(records, fields)
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="govconnect_projects.csv"'},
        )
    if format == "geojson":
        fc = serialize_records_to_geojson(records, entity_kind="PROJECT")
        return JSONResponse(
            content=fc,
            media_type="application/geo+json",
            headers={"Content-Disposition": 'attachment; filename="govconnect_projects.geojson"'},
        )
    return JSONResponse(content={"count": len(records), "items": records})


@developer_router.get("/exports/directory", tags=["exports"])
async def export_directory(
    format: Literal["json", "csv"] = Query(default="json"),
    jurisdiction: str | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=5000),
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal | None = Depends(enforce_optional_key_scope("read:exports")),
) -> Response:
    """Export DPDP-compliant public official directory records in JSON or CSV."""
    stmt = (
        select(OfficialDirectory, Department.name.label("dept_name"))
        .join(Department, OfficialDirectory.department_id == Department.department_id)
        .order_by(OfficialDirectory.designation.asc())
        .limit(limit)
    )
    if jurisdiction:
        stmt = stmt.where(OfficialDirectory.jurisdiction.ilike(f"%{jurisdiction.strip()}%"))

    rows_raw = (await db.execute(stmt)).all()
    records = [
        {
            "record_id": str(o.record_id),
            "department_name": dept_name,
            "designation": o.designation,
            "officer_name": o.officer_name,
            "office_email": o.office_email,
            "jurisdiction": o.jurisdiction,
            "sanctioned_strength": o.sanctioned_strength,
            "filled_strength": o.filled_strength,
            "as_of_date": o.as_of_date.isoformat() if o.as_of_date else None,
        }
        for o, dept_name in rows_raw
    ]

    if format == "csv":
        fields = [
            "record_id",
            "department_name",
            "designation",
            "officer_name",
            "office_email",
            "jurisdiction",
            "sanctioned_strength",
            "filled_strength",
            "as_of_date",
        ]
        csv_text = serialize_records_to_csv(records, fields)
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="govconnect_official_directory.csv"'},
        )
    return JSONResponse(content={"count": len(records), "items": records})


# ---------------------------------------------------------------------------
# Outbound Watchlist Webhook Dispatcher & Delivery History
# ---------------------------------------------------------------------------


@developer_router.post(
    "/watchlists/{watchlist_id}/dispatch-webhook",
    response_model=WebhookDispatchResponse,
    tags=["watchlists"],
)
async def dispatch_watchlist_webhook(
    watchlist_id: uuid.UUID,
    payload: WebhookDispatchRequest,
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_scope("write:webhooks")),
) -> WebhookDispatchResponse:
    """Sign (HMAC-SHA256) and dispatch matched watchlist alerts to a webhook endpoint."""
    wl = (await db.execute(select(Watchlist).where(Watchlist.watchlist_id == watchlist_id))).scalar_one_or_none()
    if wl is None:
        raise HTTPException(status_code=404, detail="Watchlist not found")

    stmt = (
        select(WatchlistAlert)
        .where(WatchlistAlert.watchlist_id == watchlist_id)
        .order_by(WatchlistAlert.created_at.desc())
        .limit(payload.max_alerts)
    )
    if payload.unread_only:
        stmt = stmt.where(WatchlistAlert.is_read.is_(False))
    alerts = (await db.execute(stmt)).scalars().all()

    alert_dicts = [
        {
            "alert_id": str(a.alert_id),
            "entity_type": a.entity_type,
            "entity_id": str(a.entity_id),
            "entity_title": a.entity_title,
            "match_reason": a.match_reason,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in alerts
    ]

    raw_body = build_watchlist_webhook_payload(
        watchlist_id=str(wl.watchlist_id),
        watchlist_name=wl.name,
        alerts=alert_dicts,
    )
    outcome = await send_webhook_http(
        target_url=payload.target_url.strip(),
        payload_bytes=raw_body,
        secret=settings.webhook_signing_secret,
        timeout_seconds=settings.webhook_timeout_seconds,
        allow_private_ips=settings.webhook_allow_private_ips,
        dry_run=payload.dry_run,
    )

    delivery = WebhookDelivery(
        delivery_id=uuid.uuid4(),
        watchlist_id=wl.watchlist_id,
        alert_id=alerts[0].alert_id if alerts else None,
        target_url=payload.target_url.strip(),
        event_type="watchlist.alerts.digest",
        status=outcome["status"],
        http_status=outcome["http_status"],
        attempt_count=1,
        signature_header=outcome["signature_header"],
        error_message=outcome["error_message"],
        delivered_at=datetime.now(timezone.utc) if outcome["status"] in ("DELIVERED", "DRY_RUN") else None,
    )
    db.add(delivery)
    await db.commit()

    return WebhookDispatchResponse(
        watchlist_id=wl.watchlist_id,
        target_url=payload.target_url.strip(),
        alerts_dispatched=len(alert_dicts),
        status=outcome["status"],
        http_status=outcome["http_status"],
        signature_header=outcome["signature_header"],
        dry_run=payload.dry_run,
        error_message=outcome["error_message"],
    )


@developer_router.get(
    "/watchlists/{watchlist_id}/deliveries",
    response_model=list[WebhookDeliveryOut],
    tags=["watchlists"],
)
async def list_watchlist_webhook_deliveries(
    watchlist_id: uuid.UUID,
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[WebhookDeliveryOut]:
    """Return recent outbound webhook delivery attempts for a watchlist."""
    rows = (
        await db.execute(
            select(WebhookDelivery)
            .where(WebhookDelivery.watchlist_id == watchlist_id)
            .order_by(WebhookDelivery.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [WebhookDeliveryOut.model_validate(r) for r in rows]
