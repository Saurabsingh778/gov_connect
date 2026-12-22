"""Wave 4 Multi-State Open Procurement Connector (Phase 6 — Connector SDK Plugin).

Supports open OCDS/CSV state procurement portals (Himachal Pradesh, Karnataka,
Maharashtra, Rajasthan) and multi-version corrigendum ingestion so Phase 2's
Corrigendum Diff Engine populates live v1 -> v2 structured & clause diffs.
"""

from __future__ import annotations

import csv
import io
import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from services.connectors.base import BaseConnector, RawPayload
from services.connectors.provenance import (
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    allow_sample_data,
)
from services.connectors.sdk import (
    ConnectorManifest,
    register_connector,
    validate_records_canary,
)

WAVE4_SAMPLE_SOURCE_CODE = "wave4_multistate_ocds_sample"

WAVE4_MANIFEST = ConnectorManifest(
    source_code="wave4_multistate_ocds_feed",
    portal_name="Multi-State Open Procurement & Corrigendum Feed (HP / KA / MH / RJ)",
    base_url="https://data.gov.in/keywords/procurement",
    tier="TIER_1_HOURLY",
    entity_kind="TENDER",
    states_covered=("Himachal Pradesh", "Karnataka", "Maharashtra", "Rajasthan"),
    supports_corrigenda=True,
    version="2.0.0",
    description=(
        "SDK-registered multi-state procurement adapter normalizing state CSV/OCDS "
        "tenders and paired corrigendum notices with automated 95% canary checks."
    ),
)

# Seeded open-format state procurement & corrigendum sample records used when
# no local --feed-file is provided (ensuring offline/sandbox reproducibility).
OPEN_MULTISTATE_BOOTSTRAP_RECORDS: list[dict[str, Any]] = [
    {
        "official_ref_no": "HP/PWD/2026/NH-05/001",
        "title": "Strengthening and Slope Protection Works on Shimla-Rampur Corridor",
        "department_name": "Public Works Department, Himachal Pradesh",
        "state": "Himachal Pradesh",
        "district": "Shimla",
        "estimated_value_inr": "185000000",
        "bid_open_date": "2026-11-10T05:30:00+00:00",
        "bid_close_date": "2026-12-15T11:30:00+00:00",
        "status": "OPEN",
        "clauses": [
            "Eligibility: Class-A civil contractor registered with HPPWD.",
            "Completion period: 18 months from date of work order.",
            "EMD: 2% of estimated project cost via online treasury challan.",
        ],
        "corrigendum": {
            "official_ref_no": "HP/PWD/2026/NH-05/001-CORR-1",
            "estimated_value_inr": "196500000",
            "bid_close_date": "2026-12-29T11:30:00+00:00",
            "status": "EXTENDED",
            "clauses": [
                "Eligibility: Class-A civil contractor registered with HPPWD or CPWD.",
                "Completion period: 21 months from date of work order.",
                "EMD: 2% of estimated project cost via online treasury challan.",
                "Geotechnical soil testing report mandatory before Stage-2 billing.",
            ],
        },
    },
    {
        "official_ref_no": "KA/WRD/2026/IRR/042",
        "title": "Modernization of Upper Krishna Left Bank Canal Micro-Irrigation Network",
        "department_name": "Water Resources Department, Karnataka",
        "state": "Karnataka",
        "district": "Vijayapura",
        "estimated_value_inr": "420000000",
        "bid_open_date": "2026-11-18T06:00:00+00:00",
        "bid_close_date": "2026-12-22T12:00:00+00:00",
        "status": "OPEN",
        "clauses": [
            "SCADA telemetry sensors required across 24 canal off-take gates.",
            "Minimum average annual turnover of INR 120 Crore over last 3 years.",
        ],
        "corrigendum": {
            "official_ref_no": "KA/WRD/2026/IRR/042-CORR-1",
            "estimated_value_inr": "420000000",
            "bid_close_date": "2027-01-05T12:00:00+00:00",
            "status": "EXTENDED",
            "clauses": [
                "SCADA telemetry sensors required across 24 canal off-take gates.",
                "Minimum average annual turnover of INR 100 Crore over last 3 years.",
                "Joint venture up to 2 partners permitted with 51% lead-partner share.",
            ],
        },
    },
    {
        "official_ref_no": "MH/UDD/2026/SWM/118",
        "title": "Integrated Bio-CNG and Solid Waste Processing Facility for Pune Metropolitan Region",
        "department_name": "Urban Development Department, Maharashtra",
        "state": "Maharashtra",
        "district": "Pune",
        "estimated_value_inr": "615000000",
        "bid_open_date": "2026-11-25T05:30:00+00:00",
        "bid_close_date": "2027-01-10T11:30:00+00:00",
        "status": "OPEN",
        "clauses": [
            "Design capacity: 350 TPD organic municipal waste processing.",
            "Concession period: 15 years under DBFOT model.",
        ],
    },
    {
        "official_ref_no": "RJ/ENERGY/2026/SOLAR/209",
        "title": "Grid-Connected 120 MW Solar Park Substation and 132kV Evacuation Line in Barmer",
        "department_name": "Energy Department, Rajasthan",
        "state": "Rajasthan",
        "district": "Barmer",
        "estimated_value_inr": "540000000",
        "bid_open_date": "2026-12-01T05:30:00+00:00",
        "bid_close_date": "2027-01-15T11:30:00+00:00",
        "status": "OPEN",
        "clauses": [
            "ALMM-approved bifacial photovoltaic modules required.",
            "Bay extension at Barmer 220kV GSS included in turnkey scope.",
        ],
        "corrigendum": {
            "official_ref_no": "RJ/ENERGY/2026/SOLAR/209-CORR-1",
            "estimated_value_inr": "558000000",
            "bid_close_date": "2027-01-25T11:30:00+00:00",
            "status": "EXTENDED",
            "clauses": [
                "ALMM-approved bifacial photovoltaic modules required.",
                "Bay extension at Barmer 220kV GSS included in turnkey scope.",
                "Battery energy storage readiness pad added to substation layout.",
            ],
        },
    },
]


def _parse_decimal(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except InvalidOperation:
        return None


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def parse_multistate_feed_bytes(content_bytes: bytes, mime_type: str = "application/json") -> list[dict[str, Any]]:
    """Parse multi-state procurement records from JSON or CSV bytes."""
    text = content_bytes.decode("utf-8-sig", errors="replace").strip()
    if not text:
        return []

    if "csv" in mime_type.lower() or (not text.startswith("{") and not text.startswith("[")):
        reader = csv.DictReader(io.StringIO(text))
        records: list[dict[str, Any]] = []
        for row in reader:
            ref = (row.get("official_ref_no") or row.get("tender_id") or row.get("ocid") or "").strip()
            title = (row.get("title") or row.get("tender_title") or "").strip()
            if not ref or not title:
                continue
            records.append(
                {
                    "official_ref_no": ref,
                    "title": title,
                    "department_name": (row.get("department_name") or row.get("buyer_name") or "").strip() or None,
                    "state": (row.get("state") or "").strip() or None,
                    "district": (row.get("district") or "").strip() or None,
                    "estimated_value_inr": row.get("estimated_value_inr") or row.get("value_inr"),
                    "bid_open_date": row.get("bid_open_date"),
                    "bid_close_date": row.get("bid_close_date"),
                    "status": (row.get("status") or "OPEN").strip().upper(),
                    "clauses": [c.strip() for c in (row.get("clauses") or "").split("|") if c.strip()],
                }
            )
        return records

    raw = json.loads(text)
    if isinstance(raw, dict):
        raw = raw.get("records") or raw.get("releases") or []
    return [r for r in raw if isinstance(r, dict)]


@register_connector(WAVE4_MANIFEST)
class StateOcdsConnector(BaseConnector):
    """SDK-compliant multi-state open procurement & corrigendum connector."""

    source_code = WAVE4_MANIFEST.source_code
    portal_name = WAVE4_MANIFEST.portal_name
    base_url = WAVE4_MANIFEST.base_url

    def __init__(self, feed_path: Path | None = None) -> None:
        self.feed_path = feed_path

    async def fetch_index(self) -> list[dict[str, Any]]:
        if self.feed_path and self.feed_path.exists():
            return [{"url": f"file://{self.feed_path.resolve()}", "path": str(self.feed_path)}]
        return [{"url": self.base_url, "bootstrap": True}]

    async def fetch_detail(self, item: dict[str, Any]) -> RawPayload:
        if item.get("path"):
            p = Path(item["path"])
            mime = "text/csv" if p.suffix.lower() == ".csv" else "application/json"
            return RawPayload(
                source_code=self.source_code,
                source_url=item["url"],
                content_bytes=p.read_bytes(),
                mime_type=mime,
            )
        payload = json.dumps({"records": OPEN_MULTISTATE_BOOTSTRAP_RECORDS}, indent=2).encode("utf-8")
        return RawPayload(
            source_code=self.source_code,
            source_url=self.base_url,
            content_bytes=payload,
            mime_type="application/json",
        )

    def normalize(self, payload: RawPayload) -> dict[str, Any]:
        records = parse_multistate_feed_bytes(payload.content_bytes, payload.mime_type)
        canary = validate_records_canary(
            self.source_code,
            records,
            required_fields=("official_ref_no", "title", "state"),
            min_fill_rate=0.95,
        )
        return {
            "source_code": self.source_code,
            "record_count": len(records),
            "canary_passed": canary.passed,
            "canary_fill_rates": canary.field_fill_rates,
            "records": records,
        }

    async def health_check(self) -> bool:
        if self.feed_path:
            return self.feed_path.exists()
        return True


def ingest_multistate_tenders(
    session: Any,
    feed_path: Path | None = None,
    *,
    allow_sample: bool | None = None,
) -> dict[str, Any]:
    """Idempotently ingest Wave 4 multi-state tenders and their paired v2 corrigenda.

    When no official ``feed_path`` (or ``WAVE4_FEED_FILE`` env var) is supplied,
    hand-written bootstrap records are only loaded if ``allow_sample_data(allow_sample)``
    permits samples (blocked by default in production and in the automated scheduler).
    """
    if feed_path is None:
        env_feed = (os.getenv("WAVE4_FEED_FILE") or "").strip()
        if env_feed:
            feed_path = Path(env_feed)

    using_official_feed = bool(feed_path and feed_path.exists())
    if not using_official_feed and not allow_sample_data(allow_sample):
        return {
            "status": "SKIPPED_NO_OFFICIAL_FEED",
            "source_code": WAVE4_MANIFEST.source_code,
            "data_provenance": PROVENANCE_SAMPLE,
            "tenders_upserted": 0,
            "corrigenda_upserted": 0,
            "reason": "No official feed_path or WAVE4_FEED_FILE configured and sample data is disabled.",
        }

    from sqlalchemy import select

    from app.db.models import DocumentVersion, Tender
    from services.connectors.db_utils import (
        get_or_create_department,
        get_or_create_source,
        record_raw_document,
    )
    from services.connectors.storage import archive_raw_bytes
    from services.diff_engine.diff_calculator import compute_version_diff

    data_provenance = PROVENANCE_OFFICIAL if using_official_feed else PROVENANCE_SAMPLE
    effective_source_code = WAVE4_MANIFEST.source_code if using_official_feed else WAVE4_SAMPLE_SOURCE_CODE
    effective_portal_name = (
        WAVE4_MANIFEST.portal_name
        if using_official_feed
        else f"{WAVE4_MANIFEST.portal_name} [SAMPLE]"
    )

    connector = StateOcdsConnector(feed_path=feed_path if using_official_feed else None)
    if using_official_feed and feed_path is not None:
        raw_bytes = feed_path.read_bytes()
        mime_type = "text/csv" if feed_path.suffix.lower() == ".csv" else "application/json"
        source_url = f"file://{feed_path.resolve()}"
    else:
        raw_bytes = json.dumps(
            {"data_provenance": PROVENANCE_SAMPLE, "records": OPEN_MULTISTATE_BOOTSTRAP_RECORDS},
            indent=2,
        ).encode("utf-8")
        mime_type = "application/json"
        source_url = WAVE4_MANIFEST.base_url

    parsed = connector.normalize(
        RawPayload(
            source_code=WAVE4_MANIFEST.source_code,
            source_url=source_url,
            content_bytes=raw_bytes,
            mime_type=mime_type,
        )
    )
    if not parsed["canary_passed"]:
        return {
            "status": "CANARY_FAILED",
            "canary_fill_rates": parsed["canary_fill_rates"],
            "tenders_upserted": 0,
            "corrigenda_upserted": 0,
        }

    source = get_or_create_source(
        session,
        source_code=effective_source_code,
        portal_name=effective_portal_name,
        base_url=WAVE4_MANIFEST.base_url,
        tier=WAVE4_MANIFEST.tier,
    )
    ext = "csv" if "csv" in mime_type.lower() else "json"
    archived = archive_raw_bytes(
        source_code=effective_source_code,
        content=raw_bytes,
        extension=ext,
    )
    raw_doc = record_raw_document(
        session,
        source_id=source.source_id,
        source_url=source_url,
        sha256_hash=archived.sha256_hash,
        s3_key=archived.s3_key,
        mime_type=mime_type,
        extractor_version="wave4_sdk_v2.0.0",
    )

    tenders_upserted = 0
    corrigenda_upserted = 0

    for rec in parsed["records"]:
        dept_id = None
        if rec.get("department_name"):
            dept = get_or_create_department(
                session,
                name=str(rec["department_name"]),
                ministry_or_state=str(rec.get("state") or "India"),
                level="STATE",
            )
            dept_id = dept.department_id

        ref_no = str(rec["official_ref_no"]).strip()
        existing = session.execute(
            select(Tender).where(Tender.source_id == source.source_id, Tender.official_ref_no == ref_no)
        ).scalar_one_or_none()

        corr = rec.get("corrigendum") if isinstance(rec.get("corrigendum"), dict) else None
        effective_val = _parse_decimal((corr or rec).get("estimated_value_inr"))
        effective_close = _parse_dt((corr or rec).get("bid_close_date"))
        effective_status = str((corr or rec).get("status") or "OPEN").upper()

        if existing is None:
            tender = Tender(
                tender_id=uuid.uuid4(),
                official_ref_no=ref_no,
                title=str(rec["title"]).strip(),
                department_id=dept_id,
                source_id=source.source_id,
                estimated_value_inr=effective_val,
                bid_open_date=_parse_dt(rec.get("bid_open_date")),
                bid_close_date=effective_close,
                status=effective_status,
                state=str(rec.get("state")).strip() if rec.get("state") else None,
                district=str(rec.get("district")).strip() if rec.get("district") else None,
            )
            session.add(tender)
            session.flush()
        else:
            tender = existing
            tender.estimated_value_inr = effective_val
            tender.bid_close_date = effective_close
            tender.status = effective_status

        tenders_upserted += 1

        v1_extracted = {
            "official_ref_no": ref_no,
            "title": rec["title"],
            "state": rec.get("state"),
            "district": rec.get("district"),
            "estimated_value_inr": str(rec.get("estimated_value_inr") or ""),
            "bid_close_date": rec.get("bid_close_date"),
            "status": rec.get("status") or "OPEN",
            "clauses": rec.get("clauses") or [],
            "data_provenance": data_provenance,
            "is_sample": data_provenance == PROVENANCE_SAMPLE,
        }

        v1 = session.execute(
            select(DocumentVersion).where(
                DocumentVersion.parent_entity_id == tender.tender_id,
                DocumentVersion.version_num == 1,
            )
        ).scalar_one_or_none()
        if v1 is None:
            session.add(
                DocumentVersion(
                    version_id=uuid.uuid4(),
                    parent_entity_type="TENDER",
                    parent_entity_id=tender.tender_id,
                    version_num=1,
                    doc_id=raw_doc.doc_id,
                    extracted_json=v1_extracted,
                    diff_summary_json=None,
                    published_at=_parse_dt(rec.get("bid_open_date")) or datetime.now(timezone.utc),
                )
            )

        if corr:
            v2_extracted = {
                "official_ref_no": corr.get("official_ref_no") or f"{ref_no}-CORR-1",
                "title": rec["title"],
                "state": rec.get("state"),
                "district": rec.get("district"),
                "estimated_value_inr": str(corr.get("estimated_value_inr") or rec.get("estimated_value_inr") or ""),
                "bid_close_date": corr.get("bid_close_date") or rec.get("bid_close_date"),
                "status": corr.get("status") or "EXTENDED",
                "clauses": corr.get("clauses") or rec.get("clauses") or [],
                "data_provenance": data_provenance,
                "is_sample": data_provenance == PROVENANCE_SAMPLE,
            }
            diff_summary = compute_version_diff(v1_extracted, v2_extracted)
            v2 = session.execute(
                select(DocumentVersion).where(
                    DocumentVersion.parent_entity_id == tender.tender_id,
                    DocumentVersion.version_num == 2,
                )
            ).scalar_one_or_none()
            if v2 is None:
                session.add(
                    DocumentVersion(
                        version_id=uuid.uuid4(),
                        parent_entity_type="TENDER",
                        parent_entity_id=tender.tender_id,
                        version_num=2,
                        doc_id=raw_doc.doc_id,
                        extracted_json=v2_extracted,
                        diff_summary_json=diff_summary,
                        published_at=datetime.now(timezone.utc),
                    )
                )
            else:
                v2.extracted_json = v2_extracted
                v2.diff_summary_json = diff_summary
            corrigenda_upserted += 1

    source.health_status = "ACTIVE"
    source.last_success_at = datetime.now(timezone.utc)
    session.commit()

    return {
        "status": "SUCCESS",
        "source_code": effective_source_code,
        "data_provenance": data_provenance,
        "canary_fill_rates": parsed["canary_fill_rates"],
        "tenders_upserted": tenders_upserted,
        "corrigenda_upserted": corrigenda_upserted,
    }
