"""Wave 2 Bootstrap: Normalize Open Contracting Data Standard (OCDS) Indian tenders."""

import json
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import DocumentVersion, Tender
from services.connectors.db_utils import get_or_create_source, record_raw_document
from services.connectors.storage import archive_raw_bytes
from services.doc_intel.pii_scrubber import scrub_text


def normalize_ocds_release(release: dict[str, Any], default_state: str | None = None) -> dict[str, Any] | None:
    tender = release.get("tender") or {}
    ref_no = str(tender.get("id") or release.get("ocid") or "").strip()
    title = str(tender.get("title") or tender.get("description") or "").strip()
    if not ref_no or not title:
        return None

    value_obj = tender.get("value") or {}
    est_val: Decimal | None = None
    if value_obj.get("amount") is not None:
        try:
            est_val = Decimal(str(value_obj["amount"])).quantize(Decimal("0.01"))
        except InvalidOperation:
            est_val = None

    period = tender.get("tenderPeriod") or {}
    open_dt = _parse_iso(period.get("startDate"))
    close_dt = _parse_iso(period.get("endDate"))
    status = str(tender.get("status") or "OPEN").upper()[:32]

    return {
        "official_ref_no": ref_no[:160],
        "title": scrub_text(title).cleaned_text,
        "estimated_value_inr": est_val,
        "bid_open_date": open_dt,
        "bid_close_date": close_dt,
        "status": status,
        "state": default_state,
    }


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


def ingest_ocds_file(session: Session, json_path: Path, default_state: str = "Himachal Pradesh") -> dict[str, int]:
    raw_bytes = json_path.read_bytes()
    data = json.loads(raw_bytes.decode("utf-8"))
    releases = data.get("releases") if isinstance(data, dict) else data
    if not isinstance(releases, list):
        return {"tenders_upserted": 0}

    source = get_or_create_source(
        session,
        source_code="ocds_civicdatalab_bootstrap",
        portal_name="CivicDataLab / OCDS Indian Public Procurement Datasets",
        base_url="https://civicdataspace.in/",
        tier="TIER_3_WEEKLY",
    )
    artifact = archive_raw_bytes("ocds_civicdatalab_bootstrap", raw_bytes, extension="json")
    raw_doc = record_raw_document(
        session,
        source_id=source.source_id,
        source_url=f"file://{json_path.name}",
        sha256_hash=artifact.sha256_hash,
        s3_key=artifact.s3_key,
        mime_type="application/json",
    )

    count = 0
    for rel in releases:
        norm = normalize_ocds_release(rel, default_state=default_state)
        if not norm:
            continue
        tender_id = uuid.uuid4()
        stmt = (
            pg_insert(Tender)
            .values(tender_id=tender_id, source_id=source.source_id, **norm)
            .on_conflict_do_nothing(constraint="uq_tenders_source_ref")
        )
        res = session.execute(stmt)
        if res.rowcount:
            session.add(
                DocumentVersion(
                    version_id=uuid.uuid4(),
                    parent_entity_type="TENDER",
                    parent_entity_id=tender_id,
                    version_num=1,
                    doc_id=raw_doc.doc_id,
                    extracted_json=rel,
                )
            )
            count += 1

    session.commit()
    return {"tenders_upserted": count}
