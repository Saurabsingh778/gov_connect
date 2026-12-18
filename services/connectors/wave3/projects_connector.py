"""Wave 3 Connector: Public Investment & Infrastructure Projects Normalizer.

Ingests public infrastructure project datasets from:
  - Live open World Bank India Public Investment Projects API (search.worldbank.org),
  - Local CSV/JSON public capex exports (Smart Cities, PMGSY, NIP)
into the canonical `projects` table with idempotent deduplication by
`official_project_code`, INR currency normalization, Indian state inference,
and DPDP scrubbing.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Project
from services.connectors.db_utils import (
    get_or_create_department,
    get_or_create_source,
    record_raw_document,
    update_source_health,
)
from services.connectors.http_client import PoliteHttpClient
from services.connectors.storage import archive_raw_bytes
from services.doc_intel.geo_extractor import extract_indian_state
from services.doc_intel.pii_scrubber import scrub_text
from services.doc_intel.tender_parser import parse_indian_currency_inr, parse_indian_date

WORLD_BANK_INDIA_PROJECTS_URL = (
    "https://search.worldbank.org/api/v2/projects?format=json&countrycode=IN&rows={rows}&os=0"
)
USD_TO_INR_APPROX = Decimal("84.00")


def _parse_date_only(val: Any) -> date | None:
    if not val:
        return None
    dt = parse_indian_date(str(val))
    return dt.date() if dt else None


def normalize_project_row(raw: dict[str, Any], default_sector: str = "Public Infrastructure") -> dict[str, Any] | None:
    """Normalize a single CSV/JSON project dictionary into canonical `projects` fields."""
    norm = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k}

    name = (
        norm.get("project_name")
        or norm.get("name")
        or norm.get("work_name")
        or norm.get("scheme_name")
        or ""
    )
    name_str = scrub_text(str(name)).cleaned_text.strip()
    if len(name_str) < 3:
        return None

    sector = str(norm.get("sector") or norm.get("category") or default_sector).strip()[:120]
    state = str(norm.get("state") or norm.get("state_name") or "").strip()[:100] or None
    district = str(norm.get("district") or norm.get("district_name") or norm.get("city_name") or norm.get("city") or "").strip()[:100] or None
    dept_name = str(norm.get("department") or norm.get("department_name") or norm.get("ministry") or norm.get("implementing_agency") or "").strip()

    if not state or state.lower() == "india":
        inferred_state, _ = extract_indian_state(name_str, dept_name)
        if inferred_state:
            state = inferred_state

    budget_inr: Decimal | None = None
    if norm.get("sanctioned_budget_inr") not in (None, ""):
        budget_inr = parse_indian_currency_inr(str(norm["sanctioned_budget_inr"]))
    elif norm.get("cost_in_crore") not in (None, "") or norm.get("budget_crore") not in (None, ""):
        raw_cr = norm.get("cost_in_crore") if norm.get("cost_in_crore") not in (None, "") else norm.get("budget_crore")
        budget_inr = parse_indian_currency_inr(f"{raw_cr} crore")
    elif norm.get("cost_in_lakh") not in (None, "") or norm.get("budget_lakh") not in (None, ""):
        raw_lk = norm.get("cost_in_lakh") if norm.get("cost_in_lakh") not in (None, "") else norm.get("budget_lakh")
        budget_inr = parse_indian_currency_inr(f"{raw_lk} lakh")
    elif norm.get("budget") or norm.get("estimated_cost") or norm.get("project_cost"):
        raw_b = norm.get("budget") or norm.get("estimated_cost") or norm.get("project_cost")
        budget_inr = parse_indian_currency_inr(str(raw_b))

    code = str(norm.get("official_project_code") or norm.get("project_code") or norm.get("project_id") or "").strip()
    if not code:
        fingerprint = f"{name_str.lower()}|{(state or '').lower()}|{(district or '').lower()}"
        code = f"PROJ-{hashlib.sha256(fingerprint.encode('utf-8')).hexdigest()[:12].upper()}"

    status = str(norm.get("status") or norm.get("project_status") or "IN_PROGRESS").strip().upper()[:32]

    return {
        "official_project_code": code[:160],
        "name": name_str,
        "sector": scrub_text(sector).cleaned_text[:120],
        "department_name": scrub_text(dept_name).cleaned_text[:255] if dept_name else None,
        "state": scrub_text(state).cleaned_text[:100] if state else None,
        "district": scrub_text(district).cleaned_text[:100] if district else None,
        "sanctioned_budget_inr": budget_inr,
        "start_date": _parse_date_only(norm.get("start_date")),
        "expected_completion": _parse_date_only(norm.get("expected_completion") or norm.get("completion_date")),
        "status": status,
    }


def parse_worldbank_india_projects_json(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse World Bank v2 Projects API JSON for India public investment projects."""
    projects_map = payload.get("projects")
    if not isinstance(projects_map, dict):
        return []

    results: list[dict[str, Any]] = []
    for proj_id, item in projects_map.items():
        if not isinstance(item, dict):
            continue
        name = scrub_text(str(item.get("project_name") or "")).cleaned_text.strip()
        if len(name) < 3:
            continue

        sector_obj = item.get("sector1")
        sector_name = sector_obj.get("Name") if isinstance(sector_obj, dict) else None
        if not sector_name and isinstance(item.get("sector"), list) and item["sector"]:
            first_sec = item["sector"][0]
            sector_name = first_sec.get("Name") if isinstance(first_sec, dict) else str(first_sec)

        amt_usd = parse_indian_currency_inr(str(item.get("totalcommamt") or item.get("lendprojectcost") or ""))
        budget_inr = (amt_usd * USD_TO_INR_APPROX).quantize(Decimal("0.01")) if amt_usd is not None else None

        impl_agency = item.get("impagency") or item.get("borrower") or "Government of India"
        primary_state, _ = extract_indian_state(name, str(impl_agency))
        resolved_state = primary_state or "India"

        status_raw = str(item.get("status") or "ACTIVE").upper()
        status_mapped = "COMPLETED" if "CLOSED" in status_raw else ("PLANNED" if "PIPELINE" in status_raw else "IN_PROGRESS")

        results.append(
            {
                "official_project_code": f"WB-IN-{str(item.get('id') or proj_id).strip()}"[:160],
                "name": name,
                "sector": scrub_text(str(sector_name or "Public Infrastructure")).cleaned_text[:120],
                "department_name": scrub_text(str(impl_agency)).cleaned_text[:255],
                "state": resolved_state,
                "district": None,
                "sanctioned_budget_inr": budget_inr,
                "start_date": _parse_date_only(item.get("boardapprovaldate")),
                "expected_completion": _parse_date_only(item.get("closingdate")),
                "status": status_mapped,
            }
        )
    return results


def parse_projects_csv(csv_text: str, default_sector: str = "Public Infrastructure") -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(csv_text))
    results: list[dict[str, Any]] = []
    for raw in reader:
        norm = normalize_project_row(raw, default_sector=default_sector)
        if norm:
            results.append(norm)
    return results


def parse_projects_json(json_text: str, default_sector: str = "Public Infrastructure") -> list[dict[str, Any]]:
    data = json.loads(json_text)
    rows = data.get("projects") if isinstance(data, dict) and "projects" in data else (data.get("records") if isinstance(data, dict) else data)
    if isinstance(rows, dict):
        return parse_worldbank_india_projects_json(data)
    if not isinstance(rows, list):
        return []
    results: list[dict[str, Any]] = []
    for raw in rows:
        if isinstance(raw, dict):
            norm = normalize_project_row(raw, default_sector=default_sector)
            if norm:
                results.append(norm)
    return results


def _persist_project_rows(session: Session, parsed: list[dict[str, Any]]) -> dict[str, int]:
    inserted = 0
    skipped = 0
    for row in parsed:
        existing = session.execute(
            select(Project).where(Project.official_project_code == row["official_project_code"])
        ).scalar_one_or_none()
        if existing is not None:
            skipped += 1
            continue

        dept_id = None
        if row["department_name"]:
            dept = get_or_create_department(
                session,
                name=row["department_name"],
                ministry_or_state=row["state"] or "Government of India",
                level="CENTRAL" if (row["state"] or "India").lower() == "india" else "STATE",
            )
            dept_id = dept.department_id

        session.add(
            Project(
                project_id=uuid.uuid4(),
                official_project_code=row["official_project_code"],
                name=row["name"],
                sector=row["sector"],
                department_id=dept_id,
                state=row["state"],
                district=row["district"],
                sanctioned_budget_inr=row["sanctioned_budget_inr"],
                start_date=row["start_date"],
                expected_completion=row["expected_completion"],
                status=row["status"],
            )
        )
        inserted += 1
    return {"projects_inserted": inserted, "projects_skipped_duplicate": skipped}


def ingest_projects_file(
    session: Session,
    file_path: Path,
    default_sector: str = "Public Infrastructure",
) -> dict[str, int]:
    """Idempotently ingest a local CSV or JSON public investment projects dataset into `projects`."""
    source = get_or_create_source(
        session,
        source_code="ogd_data_gov_in",
        portal_name="Open Government Data Platform India (data.gov.in)",
        base_url="https://api.data.gov.in/resource/",
        tier="TIER_2_DAILY",
    )

    raw_bytes = file_path.read_bytes()
    ext = file_path.suffix.lstrip(".").lower() or "json"
    mime = "text/csv" if ext == "csv" else "application/json"
    artifact = archive_raw_bytes("projects_dataset", raw_bytes, extension=ext)
    record_raw_document(
        session,
        source_id=source.source_id,
        source_url=f"file://{file_path.name}",
        sha256_hash=artifact.sha256_hash,
        s3_key=artifact.s3_key,
        mime_type=mime,
    )

    text = raw_bytes.decode("utf-8", errors="replace")
    parsed = parse_projects_csv(text, default_sector=default_sector) if ext == "csv" else parse_projects_json(text, default_sector=default_sector)
    stats = _persist_project_rows(session, parsed)
    update_source_health(session, source.source_id, health_status="ACTIVE", mark_success=True)
    session.commit()
    return stats


def ingest_live_india_public_projects(session: Session, limit: int = 50) -> dict[str, Any]:
    """Fetch live public investment projects for India from the open World Bank Projects API."""
    source = get_or_create_source(
        session,
        source_code="wb_india_public_projects",
        portal_name="World Bank — India Public Investment Projects API",
        base_url="https://search.worldbank.org/api/v2/projects",
        tier="TIER_2_DAILY",
    )

    url = WORLD_BANK_INDIA_PROJECTS_URL.format(rows=limit)
    try:
        with PoliteHttpClient(min_delay_seconds=1.0, timeout_seconds=30.0) as http:
            res = http.get(url, check_captcha=False)
            artifact = archive_raw_bytes(source.source_code, res.content, extension="json")
            record_raw_document(
                session,
                source_id=source.source_id,
                source_url=res.url,
                sha256_hash=artifact.sha256_hash,
                s3_key=artifact.s3_key,
                mime_type="application/json",
            )
            payload = json.loads(res.content.decode("utf-8", errors="replace"))
            parsed = parse_worldbank_india_projects_json(payload)
            stats = _persist_project_rows(session, parsed)
            update_source_health(session, source.source_id, health_status="ACTIVE", mark_success=True)
            session.commit()
            return {**stats, "health_status": "ACTIVE"}
    except Exception as exc:
        update_source_health(session, source.source_id, health_status="DEGRADED_ERROR", mark_success=False)
        session.commit()
        print(f"[PROJECTS] Failed fetching live India public projects: {exc}")
        return {"projects_inserted": 0, "projects_skipped_duplicate": 0, "health_status": "DEGRADED_ERROR"}
