"""Wave 2 Pipeline: Ingest data.gov.in OGD resources into PostgreSQL with DPDP scrubbing."""

import hashlib
import json
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import OgdRecord, Project
from services.connectors.db_utils import get_or_create_source, record_raw_document, update_source_health
from services.connectors.storage import archive_raw_bytes
from services.connectors.wave2.ogd_client import DataGovInClient
from services.doc_intel.pii_scrubber import scrub_text


def _clean_dict(record: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for k, v in record.items():
        if isinstance(v, str):
            cleaned[k] = scrub_text(v).cleaned_text.strip()
        else:
            cleaned[k] = v
    return cleaned


def _parse_decimal(value: Any, multiplier: float = 1.0) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        num = Decimal(str(value).replace(",", "").strip())
        return (num * Decimal(str(multiplier))).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def ingest_ogd_resource(
    session: Session,
    client: DataGovInClient,
    resource_id: str,
    title: str | None = None,
    sector: str | None = None,
    target_table: str = "ogd_records",
    state_field: str | None = "state",
    district_field: str | None = "district",
    name_field: str | None = None,
    budget_field: str | None = None,
    budget_multiplier: float = 1.0,
    status_field: str | None = None,
    max_records: int | None = 1000,
) -> dict[str, int]:
    source = get_or_create_source(
        session,
        source_code="ogd_data_gov_in",
        portal_name="Open Government Data Platform India (data.gov.in)",
        base_url="https://api.data.gov.in/resource/",
        tier="TIER_2_DAILY",
    )

    pages = 0
    rows_inserted = 0
    projects_inserted = 0

    for payload, raw_bytes, redacted_url in client.iter_resource_pages(resource_id, max_records=max_records):
        pages += 1
        resolved_title = title or payload.get("title") or f"OGD Resource {resource_id}"
        resolved_sector = sector or (", ".join(payload.get("sector", [])) if isinstance(payload.get("sector"), list) else None)

        artifact = archive_raw_bytes(f"ogd_{resource_id}", raw_bytes, extension="json")
        raw_doc = record_raw_document(
            session,
            source_id=source.source_id,
            source_url=redacted_url,
            sha256_hash=artifact.sha256_hash,
            s3_key=artifact.s3_key,
            mime_type="application/json",
        )

        for raw_rec in payload.get("records") or []:
            clean_rec = _clean_dict(raw_rec)
            rec_hash = hashlib.sha256(json.dumps(clean_rec, sort_keys=True).encode("utf-8")).hexdigest()
            state_val = clean_rec.get(state_field) if state_field else None
            district_val = clean_rec.get(district_field) if district_field else None

            stmt = (
                pg_insert(OgdRecord)
                .values(
                    ogd_record_id=uuid.uuid4(),
                    resource_id=resource_id,
                    resource_title=resolved_title[:300],
                    sector=(resolved_sector or "General")[:120],
                    state=str(state_val)[:100] if state_val else None,
                    district=str(district_val)[:100] if district_val else None,
                    record_hash=rec_hash,
                    payload_json=clean_rec,
                    source_doc_id=raw_doc.doc_id,
                )
                .on_conflict_do_nothing(constraint="uq_ogd_records_resource_hash")
            )
            res = session.execute(stmt)
            rows_inserted += res.rowcount or 0

            if target_table == "projects" and name_field and clean_rec.get(name_field):
                proj_code = f"OGD-{resource_id[:8]}-{rec_hash[:8]}"
                existing_proj = session.execute(
                    select(Project).where(Project.official_project_code == proj_code)
                ).scalar_one_or_none()
                if existing_proj is None:
                    proj = Project(
                        project_id=uuid.uuid4(),
                        official_project_code=proj_code,
                        name=str(clean_rec[name_field]),
                        sector=(resolved_sector or "Infrastructure")[:120],
                        state=str(state_val)[:100] if state_val else None,
                        district=str(district_val)[:100] if district_val else None,
                        sanctioned_budget_inr=_parse_decimal(clean_rec.get(budget_field), budget_multiplier) if budget_field else None,
                        status=str(clean_rec.get(status_field) or "IN_PROGRESS")[:32].upper(),
                    )
                    session.add(proj)
                    projects_inserted += 1

    update_source_health(session, source.source_id, health_status="ACTIVE", mark_success=True)
    session.commit()
    return {"pages": pages, "ogd_records_inserted": rows_inserted, "projects_inserted": projects_inserted}


def run_configured_ogd_resources(session: Session, config_path: Path | None = None, limit_override: int | None = None) -> list[dict[str, Any]]:
    cfg_file = config_path or Path("infra/seeds/ogd_resources.json")
    configs = json.loads(cfg_file.read_text(encoding="utf-8"))
    summaries: list[dict[str, Any]] = []

    with DataGovInClient() as client:
        for item in configs:
            if not item.get("enabled", False):
                continue
            max_recs = limit_override if limit_override is not None else item.get("max_records", 500)
            stats = ingest_ogd_resource(
                session=session,
                client=client,
                resource_id=item["resource_id"],
                title=item.get("title"),
                sector=item.get("sector"),
                target_table=item.get("target_table", "ogd_records"),
                state_field=item.get("state_field"),
                district_field=item.get("district_field"),
                name_field=item.get("name_field"),
                budget_field=item.get("budget_field"),
                budget_multiplier=float(item.get("budget_multiplier", 1.0)),
                status_field=item.get("status_field"),
                max_records=max_recs,
            )
            summaries.append({"resource_id": item["resource_id"], **stats})
    return summaries
