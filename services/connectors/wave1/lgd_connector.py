"""Wave 1 Connector: Local Government Directory (LGD) States & Districts Spine.

Downloads official LGD CSV tables (with a built-in canonical 36 States/UTs fallback
and optional local CSV overrides) and normalizes region names and aliases into `geo_regions`.
"""

import csv
import io
import uuid
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import GeoRegion
from services.connectors.db_utils import get_or_create_source, record_raw_document, update_source_health
from services.connectors.storage import archive_raw_bytes

# Open community mirrors of official LGD CSVs (Government Open Data License - India)
LGD_STATES_CSV_URL = "https://raw.githubusercontent.com/ramseraph/opendata/master/lgd/data/states.csv"
LGD_DISTRICTS_CSV_URL = "https://raw.githubusercontent.com/ramseraph/opendata/master/lgd/data/districts.csv"

FALLBACK_STATES: list[dict[str, str]] = [
    {"lgd_code": "1", "name": "JAMMU AND KASHMIR"},
    {"lgd_code": "2", "name": "HIMACHAL PRADESH"},
    {"lgd_code": "3", "name": "PUNJAB"},
    {"lgd_code": "4", "name": "CHANDIGARH"},
    {"lgd_code": "5", "name": "UTTARAKHAND"},
    {"lgd_code": "6", "name": "HARYANA"},
    {"lgd_code": "7", "name": "DELHI"},
    {"lgd_code": "8", "name": "RAJASTHAN"},
    {"lgd_code": "9", "name": "UTTAR PRADESH"},
    {"lgd_code": "10", "name": "BIHAR"},
    {"lgd_code": "11", "name": "SIKKIM"},
    {"lgd_code": "12", "name": "ARUNACHAL PRADESH"},
    {"lgd_code": "13", "name": "NAGALAND"},
    {"lgd_code": "14", "name": "MANIPUR"},
    {"lgd_code": "15", "name": "MIZORAM"},
    {"lgd_code": "16", "name": "TRIPURA"},
    {"lgd_code": "17", "name": "MEGHALAYA"},
    {"lgd_code": "18", "name": "ASSAM"},
    {"lgd_code": "19", "name": "WEST BENGAL"},
    {"lgd_code": "20", "name": "JHARKHAND"},
    {"lgd_code": "21", "name": "ODISHA"},
    {"lgd_code": "22", "name": "CHHATTISGARH"},
    {"lgd_code": "23", "name": "MADHYA PRADESH"},
    {"lgd_code": "24", "name": "GUJARAT"},
    {"lgd_code": "27", "name": "MAHARASHTRA"},
    {"lgd_code": "28", "name": "ANDHRA PRADESH"},
    {"lgd_code": "29", "name": "KARNATAKA"},
    {"lgd_code": "30", "name": "GOA"},
    {"lgd_code": "31", "name": "LAKSHADWEEP"},
    {"lgd_code": "32", "name": "KERALA"},
    {"lgd_code": "33", "name": "TAMIL NADU"},
    {"lgd_code": "34", "name": "PUDUCHERRY"},
    {"lgd_code": "35", "name": "ANDAMAN AND NICOBAR ISLANDS"},
    {"lgd_code": "36", "name": "TELANGANA"},
    {"lgd_code": "37", "name": "LADAKH"},
    {"lgd_code": "38", "name": "THE DADRA AND NAGAR HAVELI AND DAMAN AND DIU"},
]

STATE_ALIASES: dict[str, list[str]] = {
    "UTTAR PRADESH": ["UP", "U.P.", "Uttar Pradesh"],
    "MADHYA PRADESH": ["MP", "M.P.", "Madhya Pradesh"],
    "DELHI": ["NCT of Delhi", "New Delhi", "Delhi (NCT)"],
    "ODISHA": ["Orissa", "Odisha"],
    "UTTARAKHAND": ["Uttaranchal", "Uttarakhand"],
    "TAMIL NADU": ["TN", "Tamilnadu", "Tamil Nadu"],
    "MAHARASHTRA": ["MH", "Maharashtra"],
    "KARNATAKA": ["KA", "Karnataka"],
    "WEST BENGAL": ["WB", "West Bengal"],
}


def parse_lgd_csv(csv_text: str, level: str) -> list[dict[str, Any]]:
    """Parse LGD CSV rows across slight column-name variations."""
    reader = csv.DictReader(io.StringIO(csv_text))
    rows: list[dict[str, Any]] = []
    for raw in reader:
        norm = {k.strip().lower(): (v.strip() if isinstance(v, str) else "") for k, v in raw.items() if k}
        if level == "STATE":
            code = norm.get("state code") or norm.get("state_code") or norm.get("lgd_code") or ""
            name = norm.get("state name (in english)") or norm.get("state_name") or norm.get("name") or ""
            if code and name:
                rows.append(
                    {
                        "lgd_code": code,
                        "name": name.title(),
                        "level": "STATE",
                        "parent_lgd_code": None,
                        "state_lgd_code": code,
                        "aliases_json": STATE_ALIASES.get(name.upper(), [name.title()]),
                    }
                )
        elif level == "DISTRICT":
            code = norm.get("district code") or norm.get("district_code") or norm.get("lgd_code") or ""
            name = norm.get("district name (in english)") or norm.get("district_name") or norm.get("name") or ""
            state_code = norm.get("state code") or norm.get("state_code") or ""
            if code and name:
                rows.append(
                    {
                        "lgd_code": code,
                        "name": name.title(),
                        "level": "DISTRICT",
                        "parent_lgd_code": state_code or None,
                        "state_lgd_code": state_code or None,
                        "aliases_json": [name.title()],
                    }
                )
    return rows


def ingest_lgd_spine(
    session: Session,
    states_csv_path: Path | None = None,
    districts_csv_path: Path | None = None,
) -> dict[str, int]:
    source = get_or_create_source(
        session,
        source_code="lgd_geo_spine",
        portal_name="Local Government Directory (LGD) - States & Districts",
        base_url="https://lgdirectory.gov.in/",
        tier="TIER_3_WEEKLY",
    )

    states_rows: list[dict[str, Any]] = []
    districts_rows: list[dict[str, Any]] = []

    if states_csv_path and states_csv_path.exists():
        raw_bytes = states_csv_path.read_bytes()
        artifact = archive_raw_bytes("lgd_geo_spine", raw_bytes, extension="csv")
        record_raw_document(session, source.source_id, f"file://{states_csv_path.name}", artifact.sha256_hash, artifact.s3_key, "text/csv")
        states_rows.extend(parse_lgd_csv(raw_bytes.decode("utf-8", errors="replace"), level="STATE"))

    if districts_csv_path and districts_csv_path.exists():
        raw_bytes = districts_csv_path.read_bytes()
        artifact = archive_raw_bytes("lgd_geo_spine", raw_bytes, extension="csv")
        record_raw_document(session, source.source_id, f"file://{districts_csv_path.name}", artifact.sha256_hash, artifact.s3_key, "text/csv")
        districts_rows.extend(parse_lgd_csv(raw_bytes.decode("utf-8", errors="replace"), level="DISTRICT"))

    with httpx.Client(timeout=30.0, follow_redirects=True, headers={"User-Agent": "GovConnect-Bot/0.3 (+https://github.com/Saurabsingh778/gov_connect)"}) as client:
        for url, level, bucket in (
            (LGD_STATES_CSV_URL, "STATE", states_rows),
            (LGD_DISTRICTS_CSV_URL, "DISTRICT", districts_rows),
        ):
            if bucket:
                continue
            try:
                resp = client.get(url)
                resp.raise_for_status()
                artifact = archive_raw_bytes("lgd_geo_spine", resp.content, extension="csv")
                record_raw_document(session, source.source_id, url, artifact.sha256_hash, artifact.s3_key, "text/csv")
                bucket.extend(parse_lgd_csv(resp.text, level=level))
            except Exception as exc:
                print(f"[LGD] Could not fetch {level} CSV from {url}: {exc}")

    if not states_rows:
        for item in FALLBACK_STATES:
            states_rows.append(
                {
                    "lgd_code": item["lgd_code"],
                    "name": item["name"].title(),
                    "level": "STATE",
                    "parent_lgd_code": None,
                    "state_lgd_code": item["lgd_code"],
                    "aliases_json": STATE_ALIASES.get(item["name"].upper(), [item["name"].title()]),
                }
            )

    all_rows = states_rows + districts_rows
    for row in all_rows:
        stmt = (
            pg_insert(GeoRegion)
            .values(region_id=uuid.uuid4(), **row)
            .on_conflict_do_update(
                constraint="uq_geo_regions_level_lgd",
                set_={"name": row["name"], "aliases_json": row["aliases_json"]},
            )
        )
        session.execute(stmt)

    update_source_health(session, source.source_id, health_status="ACTIVE", mark_success=True)
    session.commit()
    return {"states_upserted": len(states_rows), "districts_upserted": len(districts_rows)}
