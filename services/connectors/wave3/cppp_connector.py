"""Wave 3 Connector: Central Public Procurement Portal (CPPP / eProcure) + Open Procurement Fallback.

Fetches live active tender & corrigendum tables from eprocure.gov.in/eprocure/app
(plus optional CivicDataLab open Indian procurement CSV/JSON feeds), archives raw
HTML/CSV/PDF payloads, detects CAPTCHA walls without bypassing them (marking the
source DEGRADED_CAPTCHA), scrubs PII, and idempotently populates `tenders` and
`document_versions`.
"""

from __future__ import annotations

import csv
import io
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import DocumentVersion, Tender
from services.connectors.base import BaseConnector, RawPayload
from services.connectors.db_utils import (
    get_or_create_department,
    get_or_create_source,
    record_raw_document,
    update_source_health,
)
from services.connectors.http_client import CaptchaBlockedError, PoliteHttpClient
from services.connectors.storage import archive_raw_bytes
from services.doc_intel.pdf_extractor import extract_pdf_bytes
from services.doc_intel.pii_scrubber import scrub_text
from services.doc_intel.tender_parser import (
    detect_corrigendum,
    extract_tender_fields,
    parse_indian_currency_inr,
    parse_indian_date,
)

CPPP_BASE_URL = "https://eprocure.gov.in/eprocure/app"
CPPP_FEED_URLS = (
    ("https://eprocure.gov.in/eprocure/app", False),
)

# Public open-data Indian government tenders CSV (CivicDataLab Open Contracting - Assam)
OPEN_PROCUREMENT_CSV_URL = (
    "https://raw.githubusercontent.com/CivicDataLab/flood-data-ecosystem-Assam/"
    "9bbc3a695715482d145fdf9e8ea804b32c26dd43/Sources/TENDERS/data/all_tenders.csv"
)


def _normalize_header(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def parse_cppp_listing_html(
    html: str,
    base_url: str = CPPP_BASE_URL,
    is_corrigendum_feed: bool = False,
) -> list[dict[str, Any]]:
    """Parse CPPP / eProcure HTML listing tables (active tenders or corrigendums)."""
    soup = BeautifulSoup(html, "lxml")
    records: list[dict[str, Any]] = []
    seen_refs: set[str] = set()

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue

        header_cells = rows[0].find_all(["th", "td"])
        headers = [_normalize_header(c.get_text(" ", strip=True)) for c in header_cells]
        header_joined = " ".join(headers)
        if not any(k in header_joined for k in ("title", "tender", "corrigendum", "organisation", "organization", "reference")):
            continue

        table_is_corr = is_corrigendum_feed or ("corrigendum" in header_joined)

        for tr in rows[1:]:
            cells = tr.find_all("td")
            if len(cells) < 3:
                continue

            row_map: dict[str, str] = {}
            detail_url: str | None = None
            for idx, td in enumerate(cells):
                col_key = headers[idx] if idx < len(headers) else f"col_{idx}"
                text = " ".join(td.get_text(" ", strip=True).split())
                row_map[col_key] = text
                if detail_url is None:
                    a_tag = td.find("a", href=True)
                    if a_tag and a_tag["href"].strip() and not a_tag["href"].strip().lower().startswith("javascript:"):
                        detail_url = urljoin(base_url, a_tag["href"].strip())

            title_raw = (
                row_map.get("title_and_ref_no_tender_id")
                or row_map.get("title_ref_no_tender_id")
                or row_map.get("tender_title")
                or row_map.get("title")
                or row_map.get("corrigendum_title")
                or ""
            )
            if not title_raw:
                candidates = [v for v in row_map.values() if len(v) >= 12]
                title_raw = max(candidates, key=len) if candidates else ""
            if not title_raw or len(title_raw) < 5:
                continue

            ref_no = (
                row_map.get("reference_no")
                or row_map.get("tender_id")
                or row_map.get("ref_no")
                or row_map.get("official_ref_no")
                or ""
            )
            if not ref_no:
                m_bracket = re.search(r"\[([A-Za-z0-9/_\-.]{4,120})\]", title_raw)
                if m_bracket:
                    ref_no = m_bracket.group(1)
            if not ref_no:
                m_ref = re.search(r"\b([A-Z0-9]{2,20}/[A-Z0-9/_\-.]{3,80})\b", title_raw)
                if m_ref:
                    ref_no = m_ref.group(1)
            if not ref_no:
                continue

            ref_no = ref_no.strip()[:160]
            if ref_no.lower() in seen_refs:
                continue
            seen_refs.add(ref_no.lower())

            org_name = (
                row_map.get("organisation_chain")
                or row_map.get("organization_chain")
                or row_map.get("department")
                or row_map.get("organisation")
                or "Central Government Organization"
            )
            open_raw = (
                row_map.get("e_published_date")
                or row_map.get("published_date")
                or row_map.get("opening_date")
                or row_map.get("bid_opening_date")
            )
            close_raw = (
                row_map.get("closing_date")
                or row_map.get("bid_submission_closing_date")
                or row_map.get("bid_close_date")
            )
            value_raw = (
                row_map.get("tender_value")
                or row_map.get("estimated_value")
                or row_map.get("estimated_cost")
            )

            clean_title = scrub_text(title_raw).cleaned_text
            clean_org = scrub_text(org_name).cleaned_text
            is_corr, version_num, parent_ref = detect_corrigendum(clean_title)
            if table_is_corr and not is_corr:
                is_corr = True
                version_num = 2

            records.append(
                {
                    "official_ref_no": ref_no,
                    "title": clean_title,
                    "department_name": clean_org[:255],
                    "estimated_value_inr": parse_indian_currency_inr(value_raw),
                    "bid_open_date": parse_indian_date(open_raw),
                    "bid_close_date": parse_indian_date(close_raw),
                    "status": "EXTENDED" if is_corr else "OPEN",
                    "is_corrigendum": is_corr,
                    "version_num": version_num,
                    "parent_ref_no": parent_ref,
                    "detail_url": detail_url or base_url,
                    "raw_row": {k: scrub_text(v).cleaned_text for k, v in row_map.items()},
                }
            )
    return records


def parse_open_procurement_csv(
    csv_text: str,
    default_state: str = "Assam",
    max_items: int = 100,
) -> list[dict[str, Any]]:
    """Parse CivicDataLab / open-contracting Indian tender CSVs into canonical tender dicts."""
    reader = csv.DictReader(io.StringIO(csv_text))
    records: list[dict[str, Any]] = []
    seen_refs: set[str] = set()

    for raw in reader:
        if len(records) >= max_items:
            break
        norm = {_normalize_header(k): (v.strip() if isinstance(v, str) else "") for k, v in raw.items() if k}

        ref_no = (
            norm.get("tender_id")
            or norm.get("tender_externalreference")
            or norm.get("ocid")
            or norm.get("official_ref_no")
            or norm.get("ref_no")
            or ""
        )
        title = (
            norm.get("tender_title")
            or norm.get("work_description")
            or norm.get("title")
            or norm.get("tender_description")
            or ""
        )
        if not ref_no or not title or len(title) < 5:
            continue
        ref_key = ref_no.lower()
        if ref_key in seen_refs:
            continue
        seen_refs.add(ref_key)

        dept = (
            norm.get("buyer_name")
            or norm.get("organisation_chain")
            or norm.get("department")
            or norm.get("tender_procuringentity_name")
            or f"Government of {default_state}"
        )
        val_raw = (
            norm.get("tender_value_amount")
            or norm.get("tender_value")
            or norm.get("estimated_value")
            or norm.get("amount")
        )
        open_raw = (
            norm.get("tender_tenderperiod_startdate")
            or norm.get("published_date")
            or norm.get("date")
            or norm.get("bid_open_date")
        )
        close_raw = (
            norm.get("tender_tenderperiod_enddate")
            or norm.get("closing_date")
            or norm.get("bid_close_date")
        )
        status = (norm.get("tender_status") or norm.get("status") or "OPEN").upper()[:32]
        state = norm.get("state") or default_state
        district = norm.get("district") or norm.get("location") or None

        clean_title = scrub_text(title).cleaned_text
        is_corr, version_num, parent_ref = detect_corrigendum(clean_title)

        records.append(
            {
                "official_ref_no": ref_no[:160],
                "title": clean_title,
                "department_name": scrub_text(dept).cleaned_text[:255],
                "estimated_value_inr": parse_indian_currency_inr(val_raw),
                "bid_open_date": parse_indian_date(open_raw),
                "bid_close_date": parse_indian_date(close_raw),
                "status": "EXTENDED" if is_corr else (status if status in {"OPEN", "CLOSED", "AWARDED", "CANCELLED", "EXTENDED", "ACTIVE", "COMPLETE"} else "OPEN"),
                "is_corrigendum": is_corr,
                "version_num": version_num,
                "parent_ref_no": parent_ref,
                "state": scrub_text(state).cleaned_text[:100] if state else None,
                "district": scrub_text(district).cleaned_text[:100] if district else None,
                "detail_url": norm.get("url") or OPEN_PROCUREMENT_CSV_URL,
            }
        )
    return records


class CPPPConnector(BaseConnector):
    """BaseConnector implementation for Central Public Procurement Portal (CPPP)."""

    source_code = "cppp_central_tenders_feed"
    portal_name = "Central Public Procurement Portal (eProcure / CPPP)"
    base_url = CPPP_BASE_URL
    min_delay_seconds = 2.0

    def __init__(self, verify_ssl: bool = False) -> None:
        self.verify_ssl = verify_ssl

    async def fetch_index(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        with PoliteHttpClient(min_delay_seconds=self.min_delay_seconds, verify_ssl=self.verify_ssl) as http:
            for url, is_corr in CPPP_FEED_URLS:
                res = http.get(url)
                if not res.not_modified:
                    items.extend(
                        parse_cppp_listing_html(
                            res.content.decode("utf-8", errors="replace"),
                            base_url=url,
                            is_corrigendum_feed=is_corr,
                        )
                    )
        return items

    async def fetch_detail(self, item: dict[str, Any]) -> RawPayload:
        url = str(item.get("detail_url") or self.base_url)
        with PoliteHttpClient(min_delay_seconds=self.min_delay_seconds, verify_ssl=self.verify_ssl) as http:
            res = http.get(url)
            return RawPayload(
                source_code=self.source_code,
                source_url=res.url,
                content_bytes=res.content,
                mime_type=res.content_type,
                etag=res.etag,
                last_modified=res.last_modified,
            )

    def normalize(self, payload: RawPayload) -> dict[str, Any]:
        if "pdf" in payload.mime_type.lower():
            pdf_doc = extract_pdf_bytes(payload.content_bytes)
            tender = extract_tender_fields(
                text=pdf_doc.full_text,
                source_code=self.source_code,
                source_url=payload.source_url,
                raw_doc_sha256=pdf_doc.sha256_hash,
            )
            return tender.model_dump(mode="json")
        rows = parse_cppp_listing_html(payload.content_bytes.decode("utf-8", errors="replace"), base_url=payload.source_url)
        return {"records": rows}

    async def health_check(self) -> bool:
        try:
            with PoliteHttpClient(min_delay_seconds=0.0, timeout_seconds=15.0, max_retries=1, verify_ssl=self.verify_ssl) as http:
                res = http.get(CPPP_BASE_URL)
                return res.status_code == 200
        except Exception:
            return False


def _upsert_tender_and_version(
    session: Session,
    source_id: uuid.UUID,
    raw_doc_id: uuid.UUID,
    item: dict[str, Any],
) -> tuple[bool, bool]:
    dept_name = item.get("department_name") or "Central Government Organization"
    dept = get_or_create_department(
        session,
        name=dept_name,
        ministry_or_state=item.get("state") or "Government of India",
        level="STATE" if item.get("state") else "CENTRAL",
    )

    ref_no = item["official_ref_no"]
    existing = session.execute(
        select(Tender).where(Tender.source_id == source_id, Tender.official_ref_no == ref_no)
    ).scalar_one_or_none()

    tender_inserted = False
    if existing is None:
        tender_id = uuid.uuid4()
        stmt = (
            pg_insert(Tender)
            .values(
                tender_id=tender_id,
                official_ref_no=ref_no,
                title=item["title"],
                department_id=dept.department_id,
                source_id=source_id,
                estimated_value_inr=item.get("estimated_value_inr"),
                bid_open_date=item.get("bid_open_date"),
                bid_close_date=item.get("bid_close_date"),
                status=item.get("status", "OPEN"),
                state=item.get("state"),
                district=item.get("district"),
            )
            .on_conflict_do_nothing(constraint="uq_tenders_source_ref")
        )
        res = session.execute(stmt)
        session.flush()
        tender_inserted = bool(res.rowcount)
        existing = session.execute(
            select(Tender).where(Tender.source_id == source_id, Tender.official_ref_no == ref_no)
        ).scalar_one()
    else:
        if item.get("bid_close_date") and (existing.bid_close_date is None or item["bid_close_date"] > existing.bid_close_date):
            existing.bid_close_date = item["bid_close_date"]
        if item.get("is_corrigendum"):
            existing.status = "EXTENDED"
        if item.get("estimated_value_inr") is not None and existing.estimated_value_inr is None:
            existing.estimated_value_inr = item["estimated_value_inr"]
        session.flush()

    already_versioned = session.execute(
        select(DocumentVersion).where(
            DocumentVersion.parent_entity_id == existing.tender_id,
            DocumentVersion.doc_id == raw_doc_id,
        )
    ).scalar_one_or_none()
    if already_versioned is not None:
        return tender_inserted, False

    max_ver = session.execute(
        select(func.max(DocumentVersion.version_num)).where(DocumentVersion.parent_entity_id == existing.tender_id)
    ).scalar_one()
    next_ver = max(int(item.get("version_num") or 1), (max_ver or 0) + 1)

    extracted_payload = {
        "official_ref_no": ref_no,
        "title": item["title"],
        "department_name": dept_name,
        "estimated_value_inr": str(item["estimated_value_inr"]) if item.get("estimated_value_inr") is not None else None,
        "bid_open_date": item["bid_open_date"].isoformat() if isinstance(item.get("bid_open_date"), datetime) else None,
        "bid_close_date": item["bid_close_date"].isoformat() if isinstance(item.get("bid_close_date"), datetime) else None,
        "status": item.get("status", "OPEN"),
        "is_corrigendum": bool(item.get("is_corrigendum", False)),
        "parent_ref_no": item.get("parent_ref_no"),
        "detail_url": item.get("detail_url"),
    }

    ver_stmt = (
        pg_insert(DocumentVersion)
        .values(
            version_id=uuid.uuid4(),
            parent_entity_type="TENDER",
            parent_entity_id=existing.tender_id,
            version_num=next_ver,
            doc_id=raw_doc_id,
            extracted_json=extracted_payload,
            published_at=item.get("bid_open_date") or datetime.now(timezone.utc),
        )
        .on_conflict_do_nothing(constraint="uq_doc_versions_entity_ver")
    )
    ver_res = session.execute(ver_stmt)
    return tender_inserted, bool(ver_res.rowcount)


def ingest_cppp_tenders(
    session: Session,
    max_items: int = 100,
    local_html_path: Path | None = None,
    notice_pdf_dir: Path | None = None,
    include_open_procurement_fallback: bool = True,
) -> dict[str, Any]:
    """Ingest tenders from live CPPP HTML, CivicDataLab open procurement CSV, local HTML, or PDFs."""
    source = get_or_create_source(
        session,
        source_code="cppp_central_tenders_feed",
        portal_name="Central Public Procurement Portal (eProcure / CPPP)",
        base_url="https://eprocure.gov.in/eprocure/app",
        tier="TIER_1_HOURLY",
    )

    tenders_inserted = 0
    versions_inserted = 0
    pdfs_processed = 0
    health_status = "ACTIVE"

    if local_html_path is not None:
        raw_bytes = local_html_path.read_bytes()
        artifact = archive_raw_bytes(source.source_code, raw_bytes, extension="html")
        raw_doc = record_raw_document(
            session,
            source_id=source.source_id,
            source_url=f"file://{local_html_path.name}",
            sha256_hash=artifact.sha256_hash,
            s3_key=artifact.s3_key,
            mime_type="text/html",
        )
        items = parse_cppp_listing_html(raw_bytes.decode("utf-8", errors="replace"))[:max_items]
        for item in items:
            t_ins, v_ins = _upsert_tender_and_version(session, source.source_id, raw_doc.doc_id, item)
            tenders_inserted += int(t_ins)
            versions_inserted += int(v_ins)
    else:
        with PoliteHttpClient(min_delay_seconds=2.0, verify_ssl=False) as http:
            for url, is_corr in CPPP_FEED_URLS:
                try:
                    res = http.get(url)
                    if res.not_modified:
                        continue
                    artifact = archive_raw_bytes(source.source_code, res.content, extension="html")
                    raw_doc = record_raw_document(
                        session,
                        source_id=source.source_id,
                        source_url=res.url,
                        sha256_hash=artifact.sha256_hash,
                        s3_key=artifact.s3_key,
                        mime_type="text/html",
                    )
                    items = parse_cppp_listing_html(
                        res.content.decode("utf-8", errors="replace"),
                        base_url=res.url,
                        is_corrigendum_feed=is_corr,
                    )[:max_items]
                    for item in items:
                        t_ins, v_ins = _upsert_tender_and_version(session, source.source_id, raw_doc.doc_id, item)
                        tenders_inserted += int(t_ins)
                        versions_inserted += int(v_ins)
                except CaptchaBlockedError as exc:
                    health_status = "DEGRADED_CAPTCHA"
                    print(f"[CPPP] {exc} — marking source DEGRADED_CAPTCHA (no bypass attempted).")
                    break
                except Exception as exc:
                    health_status = "DEGRADED_ERROR"
                    print(f"[CPPP] Failed fetching {url}: {exc}")

            # Open-contracting CSV fallback/supplement if live CPPP yielded 0 rows
            if include_open_procurement_fallback and tenders_inserted == 0:
                try:
                    ocds_source = get_or_create_source(
                        session,
                        source_code="ocds_civicdatalab_bootstrap",
                        portal_name="CivicDataLab / OCDS Indian Public Procurement Datasets",
                        base_url="https://civicdataspace.in/",
                        tier="TIER_3_WEEKLY",
                    )
                    res = http.get(OPEN_PROCUREMENT_CSV_URL, check_captcha=False)
                    artifact = archive_raw_bytes(ocds_source.source_code, res.content, extension="csv")
                    raw_doc = record_raw_document(
                        session,
                        source_id=ocds_source.source_id,
                        source_url=res.url,
                        sha256_hash=artifact.sha256_hash,
                        s3_key=artifact.s3_key,
                        mime_type="text/csv",
                    )
                    items = parse_open_procurement_csv(
                        res.content.decode("utf-8", errors="replace"),
                        default_state="Assam",
                        max_items=max_items,
                    )
                    for item in items:
                        t_ins, v_ins = _upsert_tender_and_version(session, ocds_source.source_id, raw_doc.doc_id, item)
                        tenders_inserted += int(t_ins)
                        versions_inserted += int(v_ins)
                    update_source_health(session, ocds_source.source_id, health_status="ACTIVE", mark_success=True)
                except Exception as exc:
                    print(f"[OCDS-CSV] Fallback fetch failed: {exc}")

    if notice_pdf_dir is not None and notice_pdf_dir.exists():
        for pdf_path in sorted(notice_pdf_dir.glob("*.pdf")):
            pdf_bytes = pdf_path.read_bytes()
            artifact = archive_raw_bytes(source.source_code, pdf_bytes, extension="pdf")
            raw_doc = record_raw_document(
                session,
                source_id=source.source_id,
                source_url=f"file://{pdf_path.name}",
                sha256_hash=artifact.sha256_hash,
                s3_key=artifact.s3_key,
                mime_type="application/pdf",
            )
            pdf_doc = extract_pdf_bytes(pdf_bytes)
            extracted = extract_tender_fields(
                text=pdf_doc.full_text,
                source_code=source.source_code,
                source_url=f"https://eprocure.gov.in/cppp/archived/{pdf_path.name}",
                raw_doc_sha256=artifact.sha256_hash,
            )
            item = {
                "official_ref_no": extracted.official_ref_no,
                "title": extracted.title,
                "department_name": extracted.department_name,
                "estimated_value_inr": extracted.estimated_value_inr,
                "bid_open_date": extracted.bid_open_date,
                "bid_close_date": extracted.bid_close_date,
                "status": extracted.status.value,
                "is_corrigendum": extracted.is_corrigendum,
                "version_num": extracted.version_num,
                "parent_ref_no": extracted.parent_ref_no,
                "state": extracted.state,
                "district": extracted.district,
                "detail_url": str(extracted.provenance.source_url),
            }
            t_ins, v_ins = _upsert_tender_and_version(session, source.source_id, raw_doc.doc_id, item)
            tenders_inserted += int(t_ins)
            versions_inserted += int(v_ins)
            pdfs_processed += 1

    update_source_health(
        session,
        source.source_id,
        health_status=health_status,
        mark_success=(health_status == "ACTIVE"),
    )
    session.commit()
    return {
        "tenders_inserted": tenders_inserted,
        "versions_inserted": versions_inserted,
        "pdfs_processed": pdfs_processed,
        "health_status": health_status,
    }
