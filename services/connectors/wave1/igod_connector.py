"""Wave 1 Connector: Integrated Government Online Directory (IGOD).

Fetches Union Ministries and State/UT Government listings from igod.gov.in
and populates the canonical `departments` table.
"""

import time
import uuid
from typing import Any

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import Department
from services.connectors.db_utils import get_or_create_source, record_raw_document
from services.connectors.storage import archive_raw_bytes
from services.doc_intel.pii_scrubber import scrub_text
import ssl

IGOD_MINISTRIES_URL = "https://igod.gov.in/ug/E002/organizations"
IGOD_STATES_URL = "https://igod.gov.in/sg/states"


def parse_igod_organizations_html(html: str, level: str, ministry_or_state: str) -> list[dict[str, Any]]:
    """Extract clean organization names and official URLs from IGOD directory HTML."""
    soup = BeautifulSoup(html, "lxml")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for link in soup.select("a[href]"):
        raw_text = " ".join(link.get_text(" ", strip=True).split())
        href = link.get("href", "").strip()
        if not raw_text or len(raw_text) < 4:
            continue
        if raw_text.lower() in {"home", "details", "more sites", "back", "next", "previous", "sitemap"}:
            continue
        # Match organization detail cards or external .gov.in/.nic.in links
        is_org_link = (
            "/organization/" in href
            or "/sg/" in href
            or ".gov.in" in href
            or ".nic.in" in href
        )
        if not is_org_link:
            continue

        cleaned = scrub_text(raw_text).cleaned_text
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)

        full_url = href if href.startswith("http") else f"https://igod.gov.in{href}"
        results.append(
            {
                "name": cleaned[:255],
                "ministry_or_state": ministry_or_state,
                "level": level,
                "official_url": full_url,
            }
        )
    return results


def ingest_igod_departments(session: Session) -> dict[str, int]:
    source = get_or_create_source(
        session,
        source_code="igod_gov_directory",
        portal_name="Integrated Government Online Directory (IGOD)",
        base_url="https://igod.gov.in/",
        tier="TIER_3_WEEKLY",
    )

    records: list[dict[str, Any]] = []
    headers = {"User-Agent": "GovConnect-Bot/0.2 (+https://github.com/Saurabsingh778/gov_connect)"}

    with httpx.Client(timeout=30.0, follow_redirects=True, headers=headers, verify=False) as client:
        for idx, (url, level, parent_label) in enumerate(
            (
                (IGOD_MINISTRIES_URL, "CENTRAL", "Government of India"),
                (IGOD_STATES_URL, "STATE", "State / UT Governments"),
            )
        ):
            if idx > 0:
                time.sleep(2.0)
            try:
                resp = client.get(url)
                resp.raise_for_status()
                artifact = archive_raw_bytes("igod_gov_directory", resp.content, extension="html")
                record_raw_document(session, source.source_id, url, artifact.sha256_hash, artifact.s3_key, "text/html")
                records.extend(parse_igod_organizations_html(resp.text, level=level, ministry_or_state=parent_label))
            except Exception as exc:
                print(f"[IGOD] Failed fetching {url}: {exc}")

    for row in records:
        stmt = (
            pg_insert(Department)
            .values(department_id=uuid.uuid4(), **row)
            .on_conflict_do_update(
                constraint="uq_departments_name_level",
                set_={"official_url": row["official_url"]},
            )
        )
        session.execute(stmt)

    session.commit()
    return {"departments_upserted": len(records)}
