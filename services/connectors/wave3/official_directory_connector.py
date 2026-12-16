"""Wave 3 Connector: Public Official Directory & Sanctioned Strength.

Ingests strictly publicly disclosed institutional directory records from:
  - Official Cabinet Secretariat Council of Ministers PDF (via Doc Intel `pdf_extractor`),
  - Public government HTML directory tables, or
  - Structured OGD sanctioned-strength CSVs
into `official_directory`, enforcing DPDP Act 2023 PII scrubbing and official-domain
email filtering.
"""

from __future__ import annotations

import csv
import io
import re
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import OfficialDirectory
from services.connectors.db_utils import (
    get_or_create_department,
    get_or_create_source,
    record_raw_document,
    update_source_health,
)
from services.connectors.http_client import CaptchaBlockedError, PoliteHttpClient
from services.connectors.storage import archive_raw_bytes
from services.doc_intel.pdf_extractor import extract_pdf_bytes
from services.doc_intel.pii_scrubber import is_allowed_official_email, scrub_text

DEFAULT_DIRECTORY_URLS = (
    "https://cabsec.gov.in/report_document/councilofministers/english/1_Upload_4232.pdf",
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

ROLE_HEADING_KEYWORDS = (
    "cabinet ministers",
    "ministers of state (independent charge)",
    "ministers of state",
    "prime minister",
)

MINISTER_LINE_RE = re.compile(
    r"^(?:(\d{1,2})\.\s*)?((?:Shri|Smt\.?|Dr\.?|Prof\.?|Sushri|Rao|Kumari)\s+[A-Za-z.\s'()-]{2,60}?)\s+(Prime Minister.*|Minister of .*)$",
    re.IGNORECASE,
)


def _extract_allowed_email(text: str | None) -> str | None:
    if not text:
        return None
    for match in EMAIL_RE.findall(text):
        candidate = match.strip().lower()
        if is_allowed_official_email(candidate):
            return candidate
    return None


def _parse_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    digits = re.sub(r"[^0-9]", "", str(val))
    return int(digits) if digits else None


def parse_council_of_ministers_pdf(pdf_bytes: bytes, as_of: date | None = None) -> list[dict[str, Any]]:
    """Extract Union Council of Ministers records from the official Cabinet Secretariat PDF."""
    pdf_doc = extract_pdf_bytes(pdf_bytes, enable_ocr_fallback=False)
    effective_date = as_of or date.today()
    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    current_role = "Cabinet Minister"

    # First try table extraction from pdfplumber pages if structured tables were detected
    for page in pdf_doc.pages:
        for table in page.tables:
            for row in table:
                non_empty = [c.strip() for c in row if c and c.strip()]
                if not non_empty:
                    continue
                joined_lower = " ".join(non_empty).lower()
                if len(non_empty) == 1 and any(k in joined_lower for k in ROLE_HEADING_KEYWORDS):
                    if "independent charge" in joined_lower:
                        current_role = "Minister of State (Independent Charge)"
                    elif "ministers of state" in joined_lower:
                        current_role = "Minister of State"
                    elif "cabinet" in joined_lower:
                        current_role = "Cabinet Minister"
                    continue

                if len(non_empty) >= 2:
                    # Skip serial number column if present
                    idx = 1 if non_empty[0].rstrip(".").isdigit() and len(non_empty) >= 3 else 0
                    name = non_empty[idx]
                    portfolio = " ".join(non_empty[idx + 1 :])
                    if len(name) < 4 or len(portfolio) < 5:
                        continue
                    if not re.match(r"^(?:Shri|Smt|Dr|Prof|Sushri|Rao|Kumari)\b", name, re.IGNORECASE):
                        continue
                    role = "Prime Minister" if "prime minister" in portfolio.lower() else current_role
                    clean_name = scrub_text(name).cleaned_text[:200]
                    clean_portfolio = scrub_text(portfolio).cleaned_text[:255]
                    key = (clean_name.lower(), role.lower())
                    if key in seen:
                        continue
                    seen.add(key)
                    records.append(
                        {
                            "department_name": clean_portfolio,
                            "designation": role,
                            "officer_name": clean_name,
                            "office_email": _extract_allowed_email(portfolio),
                            "jurisdiction": "India",
                            "sanctioned_strength": None,
                            "filled_strength": None,
                            "as_of_date": effective_date,
                        }
                    )

    # Fallback / supplement: parse line-by-line text if tables weren't bordered
    if not records:
        current_role = "Cabinet Minister"
        for raw_line in pdf_doc.full_text.splitlines():
            line = " ".join(raw_line.split())
            if not line:
                continue
            low = line.lower()
            if "ministers of state (independent charge)" in low:
                current_role = "Minister of State (Independent Charge)"
                continue
            if low.startswith("ministers of state"):
                current_role = "Minister of State"
                continue
            if low.startswith("cabinet ministers"):
                current_role = "Cabinet Minister"
                continue

            m = MINISTER_LINE_RE.match(line)
            if not m:
                continue
            name = scrub_text(m.group(2).strip()).cleaned_text[:200]
            portfolio = scrub_text(m.group(3).strip()).cleaned_text[:255]
            role = "Prime Minister" if portfolio.lower().startswith("prime minister") else current_role
            key = (name.lower(), role.lower())
            if key in seen:
                continue
            seen.add(key)
            records.append(
                {
                    "department_name": portfolio,
                    "designation": role,
                    "officer_name": name,
                    "office_email": _extract_allowed_email(portfolio),
                    "jurisdiction": "India",
                    "sanctioned_strength": None,
                    "filled_strength": None,
                    "as_of_date": effective_date,
                }
            )

    return records


def parse_official_directory_html(
    html: str,
    default_department: str = "Union Council of Ministers",
    default_jurisdiction: str = "India",
    as_of: date | None = None,
) -> list[dict[str, Any]]:
    """Parse HTML tables (both header-based directory tables and portfolio tables)."""
    soup = BeautifulSoup(html, "lxml")
    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    effective_date = as_of or date.today()

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue

        first_cells = rows[0].find_all(["th", "td"])
        headers = [
            re.sub(r"[^a-z0-9]+", "_", c.get_text(" ", strip=True).lower()).strip("_")
            for c in first_cells
        ]
        header_joined = " ".join(headers)
        first_has_th = bool(rows[0].find_all("th"))
        all_short_headers = all(len(c.get_text(" ", strip=True)) <= 35 for c in first_cells)
        has_named_headers = (first_has_th or all_short_headers) and any(
            k in header_joined
            for k in ("ministry", "department", "designation", "officer", "email", "sanctioned", "chief_minister", "portfolio")
        )

        if has_named_headers:
            for tr in rows[1:]:
                cells = tr.find_all("td")
                if len(cells) < 2:
                    continue
                row_map = {
                    (headers[i] if i < len(headers) else f"col_{i}"): " ".join(td.get_text(" ", strip=True).split())
                    for i, td in enumerate(cells)
                }
                full_row_text = " ".join(row_map.values())

                dept = (
                    row_map.get("ministry")
                    or row_map.get("department")
                    or row_map.get("portfolio")
                    or row_map.get("ministry_department")
                    or row_map.get("state")
                    or default_department
                )
                designation = (
                    row_map.get("designation")
                    or row_map.get("post")
                    or row_map.get("role")
                    or ("Chief Minister" if "chief_minister" in header_joined else "Nodal Officer / Official")
                )
                officer_name = (
                    row_map.get("name")
                    or row_map.get("officer_name")
                    or row_map.get("minister_name")
                    or row_map.get("chief_minister")
                    or None
                )
                jurisdiction = row_map.get("jurisdiction") or row_map.get("state") or default_jurisdiction
                email_raw = row_map.get("email") or row_map.get("office_email") or full_row_text
                official_email = _extract_allowed_email(email_raw)

                sanctioned = _parse_int(row_map.get("sanctioned_strength") or row_map.get("sanctioned_posts"))
                filled = _parse_int(row_map.get("filled_strength") or row_map.get("in_position"))

                clean_dept = scrub_text(dept).cleaned_text[:255]
                clean_desig = scrub_text(designation).cleaned_text[:200]
                clean_name = scrub_text(officer_name).cleaned_text[:200] if officer_name else None
                clean_juris = scrub_text(jurisdiction).cleaned_text[:200] if jurisdiction else None

                if not clean_dept or not clean_desig:
                    continue
                dedup_key = (clean_dept.lower(), clean_desig.lower(), (clean_name or "").lower())
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)

                records.append(
                    {
                        "department_name": clean_dept,
                        "designation": clean_desig,
                        "officer_name": clean_name,
                        "office_email": official_email,
                        "jurisdiction": clean_juris,
                        "sanctioned_strength": sanctioned,
                        "filled_strength": filled,
                        "as_of_date": effective_date,
                    }
                )
        else:
            current_role = "Cabinet Minister"
            for tr in rows:
                cell_texts = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["th", "td"])]
                non_empty = [c for c in cell_texts if c]
                if not non_empty:
                    continue

                row_lower = " ".join(non_empty).lower()
                if len(non_empty) == 1 and any(k in row_lower for k in ROLE_HEADING_KEYWORDS):
                    if "independent charge" in row_lower:
                        current_role = "Minister of State (Independent Charge)"
                    elif "ministers of state" in row_lower:
                        current_role = "Minister of State"
                    elif "cabinet" in row_lower:
                        current_role = "Cabinet Minister"
                    continue

                if len(cell_texts) >= 3:
                    col0, col1, col2 = cell_texts[0], cell_texts[1], cell_texts[2]
                    if col0 and not col0.rstrip(".").isdigit() and not col1 and col2:
                        officer_name, portfolio = col0, col2
                        role = "Prime Minister" if "prime minister" in portfolio.lower() else current_role
                    elif col1 and col2:
                        officer_name, portfolio = col1, col2
                        role = current_role
                    else:
                        continue
                elif len(non_empty) == 2:
                    officer_name, portfolio = non_empty[0], non_empty[1]
                    role = "Prime Minister" if "prime minister" in portfolio.lower() else current_role
                else:
                    continue

                if len(officer_name) < 3 or len(portfolio) < 4:
                    continue

                clean_name = scrub_text(officer_name).cleaned_text[:200]
                clean_portfolio = scrub_text(portfolio).cleaned_text[:255]
                dedup_key = (clean_portfolio.lower(), role.lower(), clean_name.lower())
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)

                records.append(
                    {
                        "department_name": clean_portfolio,
                        "designation": role,
                        "officer_name": clean_name,
                        "office_email": _extract_allowed_email(portfolio),
                        "jurisdiction": default_jurisdiction,
                        "sanctioned_strength": None,
                        "filled_strength": None,
                        "as_of_date": effective_date,
                    }
                )
    return records


def parse_official_directory_csv(csv_text: str, as_of: date | None = None) -> list[dict[str, Any]]:
    """Parse structured official directory or sanctioned-strength CSV with strict DPDP scrubbing."""
    reader = csv.DictReader(io.StringIO(csv_text))
    records: list[dict[str, Any]] = []
    effective_date = as_of or date.today()

    for raw in reader:
        norm = {k.strip().lower(): (v.strip() if isinstance(v, str) else "") for k, v in raw.items() if k}
        dept = norm.get("department") or norm.get("department_name") or norm.get("ministry") or ""
        desig = norm.get("designation") or norm.get("post") or norm.get("cadre") or "Sanctioned Cadre"
        if not dept:
            continue

        officer_name = norm.get("officer_name") or norm.get("name") or None
        email_raw = norm.get("office_email") or norm.get("email") or None
        official_email = _extract_allowed_email(email_raw)

        records.append(
            {
                "department_name": scrub_text(dept).cleaned_text[:255],
                "designation": scrub_text(desig).cleaned_text[:200],
                "officer_name": scrub_text(officer_name).cleaned_text[:200] if officer_name else None,
                "office_email": official_email,
                "jurisdiction": scrub_text(norm.get("jurisdiction") or norm.get("state") or "India").cleaned_text[:200],
                "sanctioned_strength": _parse_int(norm.get("sanctioned_strength") or norm.get("sanctioned")),
                "filled_strength": _parse_int(norm.get("filled_strength") or norm.get("filled") or norm.get("in_position")),
                "as_of_date": effective_date,
            }
        )
    return records


def _upsert_official_row(
    session: Session,
    raw_doc_id: uuid.UUID,
    row: dict[str, Any],
) -> bool:
    dept = get_or_create_department(
        session,
        name=row["department_name"],
        ministry_or_state=row.get("jurisdiction") or "Government of India",
        level="CENTRAL" if (row.get("jurisdiction") or "India").lower() == "india" else "STATE",
    )

    existing = session.execute(
        select(OfficialDirectory).where(
            OfficialDirectory.department_id == dept.department_id,
            OfficialDirectory.designation == row["designation"],
            OfficialDirectory.officer_name == row["officer_name"],
            OfficialDirectory.as_of_date == row["as_of_date"],
        )
    ).scalar_one_or_none()
    if existing is not None:
        return False

    session.add(
        OfficialDirectory(
            record_id=uuid.uuid4(),
            department_id=dept.department_id,
            designation=row["designation"],
            officer_name=row["officer_name"],
            office_email=row["office_email"],
            jurisdiction=row["jurisdiction"],
            sanctioned_strength=row["sanctioned_strength"],
            filled_strength=row["filled_strength"],
            source_doc_id=raw_doc_id,
            as_of_date=row["as_of_date"],
        )
    )
    return True


def ingest_official_directory(
    session: Session,
    urls: tuple[str, ...] = DEFAULT_DIRECTORY_URLS,
    csv_path: Path | None = None,
    html_path: Path | None = None,
) -> dict[str, Any]:
    """Ingest public official directory records from live PDF/HTML URLs or local CSV/HTML snapshots."""
    source = get_or_create_source(
        session,
        source_code="public_official_directory_ogd",
        portal_name="Public Official Directory & Sanctioned Strength (Cabinet Secretariat / OGD)",
        base_url="https://cabsec.gov.in/",
        tier="TIER_3_WEEKLY",
    )

    inserted = 0
    health_status = "ACTIVE"

    if csv_path is not None:
        raw_bytes = csv_path.read_bytes()
        artifact = archive_raw_bytes(source.source_code, raw_bytes, extension="csv")
        raw_doc = record_raw_document(
            session,
            source_id=source.source_id,
            source_url=f"file://{csv_path.name}",
            sha256_hash=artifact.sha256_hash,
            s3_key=artifact.s3_key,
            mime_type="text/csv",
        )
        for row in parse_official_directory_csv(raw_bytes.decode("utf-8", errors="replace")):
            inserted += int(_upsert_official_row(session, raw_doc.doc_id, row))
    elif html_path is not None:
        raw_bytes = html_path.read_bytes()
        artifact = archive_raw_bytes(source.source_code, raw_bytes, extension="html")
        raw_doc = record_raw_document(
            session,
            source_id=source.source_id,
            source_url=f"file://{html_path.name}",
            sha256_hash=artifact.sha256_hash,
            s3_key=artifact.s3_key,
            mime_type="text/html",
        )
        for row in parse_official_directory_html(raw_bytes.decode("utf-8", errors="replace")):
            inserted += int(_upsert_official_row(session, raw_doc.doc_id, row))
    else:
        with PoliteHttpClient(min_delay_seconds=2.0, verify_ssl=False) as http:
            for url in urls:
                try:
                    res = http.get(url, check_captcha=not url.lower().endswith(".pdf"))
                    if res.not_modified:
                        continue
                    is_pdf = "pdf" in res.content_type.lower() or url.lower().endswith(".pdf") or res.content.startswith(b"%PDF")
                    ext = "pdf" if is_pdf else "html"
                    mime = "application/pdf" if is_pdf else "text/html"
                    artifact = archive_raw_bytes(source.source_code, res.content, extension=ext)
                    raw_doc = record_raw_document(
                        session,
                        source_id=source.source_id,
                        source_url=res.url,
                        sha256_hash=artifact.sha256_hash,
                        s3_key=artifact.s3_key,
                        mime_type=mime,
                    )
                    rows = (
                        parse_council_of_ministers_pdf(res.content)
                        if is_pdf
                        else parse_official_directory_html(res.content.decode("utf-8", errors="replace"))
                    )
                    for row in rows:
                        inserted += int(_upsert_official_row(session, raw_doc.doc_id, row))
                except CaptchaBlockedError as exc:
                    health_status = "DEGRADED_CAPTCHA"
                    print(f"[OFFICIAL_DIR] {exc}")
                    break
                except Exception as exc:
                    health_status = "DEGRADED_ERROR"
                    print(f"[OFFICIAL_DIR] Failed fetching {url}: {exc}")

    update_source_health(session, source.source_id, health_status=health_status, mark_success=(health_status == "ACTIVE"))
    session.commit()
    return {"official_records_inserted": inserted, "health_status": health_status}
