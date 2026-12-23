"""Phase 10.3: District Drill-Down (PMGSY / MPLADS / eGramSwaraj) & Environmental/Land Clearance Intelligence.

Scrapes, normalizes, and cross-wires:
  1. District-level public works (`omms.nic.in` PMGSY, `mplads.gov.in` MPLADS, `egramswaraj.gov.in` Panchayats)
  2. MoEFCC PARIVESH Environmental, Forest, CRZ & Wildlife Clearances (`parivesh.nic.in`)
  3. NHAI / MoRTH Section 3A / 3D / 3G & RFCTLARR Land Acquisition Gazette Notices (`egazette.gov.in`)

Cross-wires `EnvironmentalClearance <-> LandGazetteNotice <-> Tender <-> Project` in `entity_links`
to compute end-to-end infrastructure bottleneck pipelines.
Strictly DPDP Act 2023 compliant (institutional/public disclosures only) and enforces
centralized `OFFICIAL` / `ESTIMATE` / `SAMPLE` provenance rules.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from urllib.parse import urljoin

from services.connectors.provenance import PROVENANCE_OFFICIAL, PROVENANCE_SAMPLE
from services.doc_intel.geo_extractor import extract_indian_state
from services.scrapers.contractors import parse_indian_date_str
from services.scrapers.engine import (
    PoliteLiveScraper,
    RawSignalItem,
    extract_inr_amount,
)

# ---------------------------------------------------------------------------
# Deterministic Extractors: Highway Codes, Districts, Gazette Sections & Stages
# ---------------------------------------------------------------------------
_HIGHWAY_CODE_RE = re.compile(
    r"\b((?:NH|NE|SH|AH|MDR|ODR)[\s\-]?\d{1,4}[A-Z]{0,2}|DFCCIL[\-\s]?(?:WDFC|EDFC))\b",
    re.IGNORECASE,
)

_DISTRICT_PATTERNS = (
    re.compile(r"\b(?:District|Distt?\.?)\s*[:\-]?\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b"),
    re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\s+(?:District|Distt\.?)\b"),
)

_KNOWN_DISTRICTS_BY_STATE: dict[str, tuple[str, ...]] = {
    "Uttar Pradesh": (
        "Aligarh", "Agra", "Etah", "Lucknow", "Varanasi", "Prayagraj", "Kanpur Nagar",
        "Kanpur", "Gorakhpur", "Meerut", "Ghaziabad", "Gautam Buddha Nagar", "Noida",
        "Bareilly", "Jhansi", "Mathura", "Ayodhya", "Moradabad", "Saharanpur",
    ),
    "Maharashtra": (
        "Mumbai", "Pune", "Nagpur", "Nashik", "Thane", "Wardha", "Raigad",
        "Satara", "Kolhapur", "Solapur", "Chhatrapati Sambhajinagar", "Aurangabad", "Amravati",
    ),
    "Bihar": ("Patna", "Gaya", "Muzaffarpur", "Bhagalpur", "Darbhanga", "Begusarai", "Nalanda", "Purnia"),
    "Gujarat": ("Ahmedabad", "Surat", "Vadodara", "Rajkot", "Kachchh", "Bharuch", "Gandhinagar", "Jamnagar"),
    "Tamil Nadu": ("Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Salem", "Vellore", "Kancheepuram"),
    "Karnataka": ("Bengaluru Urban", "Bengaluru", "Mysuru", "Dakshina Kannada", "Belagavi", "Hubballi", "Dharwad"),
    "Rajasthan": ("Jaipur", "Jodhpur", "Udaipur", "Kota", "Ajmer", "Alwar", "Bikaner", "Barmer"),
    "Madhya Pradesh": ("Bhopal", "Indore", "Gwalior", "Jabalpur", "Ujjain", "Rewa", "Sagar", "Satna"),
    "Odisha": ("Khordha", "Cuttack", "Sundargarh", "Ganjam", "Puri", "Sambalpur", "Mayurbhanj", "Jajpur"),
    "West Bengal": ("Kolkata", "Howrah", "Darjeeling", "North 24 Parganas", "Paschim Bardhaman", "Hooghly"),
    "Assam": ("Kamrup Metropolitan", "Kamrup", "Dibrugarh", "Golaghat", "Jorhat", "Cachar", "Sonitpur"),
    "Telangana": ("Hyderabad", "Rangareddy", "Warangal", "Nizamabad", "Karimnagar", "Khammam"),
    "Andhra Pradesh": ("Visakhapatnam", "Guntur", "Krishna", "Tirupati", "Kurnool", "Nellore"),
    "Kerala": ("Ernakulam", "Thiruvananthapuram", "Kozhikode", "Thrissur", "Kollam", "Malappuram"),
    "Haryana": ("Gurugram", "Faridabad", "Panipat", "Sonipat", "Ambala", "Hisar", "Rohtak"),
    "Punjab": ("Ludhiana", "Amritsar", "Jalandhar", "Patiala", "SAS Nagar", "Bathinda"),
    "Jharkhand": ("Ranchi", "East Singhbhum", "Dhanbad", "Bokaro", "Hazaribagh", "Deoghar"),
    "Chhattisgarh": ("Raipur", "Bilaspur", "Durg", "Korba", "Bastar", "Raigarh"),
    "Uttarakhand": ("Dehradun", "Haridwar", "Nainital", "Udham Singh Nagar", "Chamoli", "Pauri Garhwal"),
    "Himachal Pradesh": ("Shimla", "Kangra", "Mandi", "Kullu", "Solan", "Una"),
    "Delhi": ("New Delhi", "Central Delhi", "South Delhi", "North Delhi", "East Delhi", "West Delhi"),
}

_DISTRICT_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "under", "state", "india", "national",
    "highway", "ministry", "authority", "collector", "magistrate", "panchayat",
    "rural", "road", "project", "scheme", "phase", "package", "section",
})


def extract_highway_code(text: str | None) -> str | None:
    """Extract canonical highway or freight corridor code (e.g. `NH-19`, `NE-4`, `DFCCIL-WDFC`)."""
    if not text:
        return None
    m = _HIGHWAY_CODE_RE.search(text)
    if not m:
        return None
    raw = re.sub(r"\s+", "-", m.group(1).strip().upper())
    if re.match(r"^(?:NH|NE|SH|AH|MDR|ODR)\d", raw):
        raw = re.sub(r"^([A-Z]+)(\d)", r"\1-\2", raw)
    return raw


def extract_district_from_text(text: str | None, state_hint: str | None = None) -> str | None:
    """Extract an Indian district name from text using curated state-district lists + regex patterns."""
    if not text:
        return None

    # 1. Exact lookup against curated district dictionary (prioritize state_hint)
    states_to_check: list[str] = []
    if state_hint and state_hint in _KNOWN_DISTRICTS_BY_STATE:
        states_to_check.append(state_hint)
    for st in _KNOWN_DISTRICTS_BY_STATE:
        if st not in states_to_check:
            states_to_check.append(st)

    for st in states_to_check:
        for dist in _KNOWN_DISTRICTS_BY_STATE[st]:
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(dist)}(?![A-Za-z0-9])", text, re.IGNORECASE):
                return dist

    # 2. Regex fallback for "<Name> District" or "District: <Name>"
    for pat in _DISTRICT_PATTERNS:
        m = pat.search(text)
        if m:
            cand = " ".join(m.group(1).split()).strip(" ,.-")
            if cand and cand.lower() not in _DISTRICT_STOPWORDS and len(cand) >= 3:
                return cand
    return None


def classify_gazette_section(text: str | None) -> str:
    """Classify land acquisition statutory section (NH Act 3A / 3D / 3G or RFCTLARR 11 / 19)."""
    low = (text or "").lower()
    if re.search(r"\b(?:section|sec\.?|u/s)\s*3\s*d\b|\b3d\s+(?:notification|declaration|gazette)\b", low):
        return "NH_ACT_3D"
    if re.search(r"\b(?:section|sec\.?|u/s)\s*3\s*g\b|\b3g\s+(?:notification|compensation|award)\b", low):
        return "NH_ACT_3G"
    if re.search(r"\b(?:section|sec\.?|u/s)\s*3\s*a\b|\b3a\s+(?:notification|intent|gazette)\b", low):
        return "NH_ACT_3A"
    if re.search(r"\b(?:section|sec\.?)\s*19\b.*(?:rfctlarr|land\s+acquisition)|rfctlarr.*19", low):
        return "RFCTLARR_19"
    if re.search(r"\b(?:section|sec\.?)\s*11\b.*(?:rfctlarr|land\s+acquisition)|rfctlarr.*11", low):
        return "RFCTLARR_11"
    return "OTHER"


def classify_clearance_type(proposal_no: str | None, text: str | None = None) -> str:
    """Classify PARIVESH clearance type (`EC`, `FC`, `CRZ`, `WILDLIFE`)."""
    p = (proposal_no or "").upper()
    low = f"{proposal_no or ''} {text or ''}".lower()
    if p.startswith("FP/") or "forest clearance" in low or "stage-i" in low or "stage-ii" in low or "diversion of forest" in low:
        return "FC"
    if p.startswith("WL/") or "wildlife" in low or "nbwl" in low:
        return "WILDLIFE"
    if "crz" in low or "coastal regulation" in low:
        return "CRZ"
    return "EC"


def classify_clearance_stage(text: str | None) -> str:
    """Normalize PARIVESH clearance workflow stage."""
    low = (text or "").lower()
    if any(k in low for k in ("rejected", "delisted", "withdrawn", "returned")):
        return "REJECTED"
    if any(k in low for k in ("stage-ii", "stage 2", "final forest clearance", "fc granted")):
        return "STAGE_2_FC"
    if any(k in low for k in ("stage-i", "stage 1", "in-principle")):
        return "STAGE_1_FC"
    if any(k in low for k in ("ec granted", "clearance granted", "granted", "approved")):
        return "EC_GRANTED"
    if any(k in low for k in ("eac recommended", "recommended by eac", "recommended")):
        return "EAC_RECOMMENDED"
    if any(k in low for k in ("eds", "essential details sought", "query raised", "shortcoming")):
        return "EDS_RAISED"
    if any(k in low for k in ("deferred", "postponed", "pending site inspection")):
        return "DEFERRED"
    if any(k in low for k in ("tor granted", "terms of reference")):
        return "TOR_GRANTED"
    return "APPLIED"


def compute_clearance_stall_status(
    stage: str,
    applied_date: date | None,
    decision_date: date | None = None,
    *,
    as_of_date: date | None = None,
    stall_threshold_days: int = 180,
) -> tuple[bool, int | None]:
    """Compute whether a PARIVESH clearance is stalled and how many days it has been pending.

    Granted (`EC_GRANTED`, `STAGE_2_FC`) clearances are never stalled.
    `EDS_RAISED` or `DEFERRED` clearances are flagged stalled immediately once pending >= 60 days
    (or if no applied_date is available, flagged stalled with `stall_days=None`), while `APPLIED` /
    `TOR_GRANTED` / `STAGE_1_FC` are flagged stalled once pending >= `stall_threshold_days` (180d).
    """
    if stage in ("EC_GRANTED", "STAGE_2_FC", "REJECTED"):
        if applied_date and decision_date and decision_date >= applied_date:
            return (False, (decision_date - applied_date).days)
        return (False, None)

    today = as_of_date or date.today()
    pending_days = max(0, (today - applied_date).days) if applied_date else None

    if stage in ("EDS_RAISED", "DEFERRED"):
        if pending_days is None:
            return (True, None)
        return (pending_days >= 60, pending_days)

    if pending_days is not None and pending_days >= stall_threshold_days:
        return (True, pending_days)
    return (False, pending_days)


def _extract_hectares(text: str | None) -> float | None:
    if not text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:ha\.?|hectares?)\b", text, re.IGNORECASE)
    if m:
        try:
            return round(float(m.group(1)), 2)
        except ValueError:
            return None
    return None


def _extract_km(text: str | None) -> float | None:
    if not text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:km\.?|kilomet(?:er|re)s?)\b", text, re.IGNORECASE)
    if m:
        try:
            return round(float(m.group(1)), 2)
        except ValueError:
            return None
    return None


def _extract_villages_count(text: str | None) -> int | None:
    if not text:
        return None
    m = re.search(r"\b(\d{1,4})\s+villages?\b", text, re.IGNORECASE)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    return None


def _extract_sector(text: str | None, default: str = "Infrastructure") -> str:
    low = (text or "").lower()
    if any(k in low for k in ("highway", "nh-", "pmgsy", "road", "expressway", "bridge", "bypass")):
        return "Roads & Highways"
    if any(k in low for k in ("rail", "metro", "dfccil", "station")):
        return "Railways & Metro"
    if any(k in low for k in ("power", "solar", "thermal", "hydro", "transmission", "grid")):
        return "Power & Energy"
    if any(k in low for k in ("water", "jal jeevan", "irrigation", "canal", "sanitation", "drain")):
        return "Water & Sanitation"
    if any(k in low for k in ("school", "hospital", "phc", "anganwadi", "health", "community hall")):
        return "Social Infrastructure"
    if any(k in low for k in ("port", "airport", "crz", "coastal", "mining", "industrial")):
        return "Ports, Aviation & Industry"
    return default


# ---------------------------------------------------------------------------
# End-to-End Bottleneck Pipeline Tracker
# Clearance Stage -> Land Gazette (3A/3D) -> CPPP Tender -> Capex Project
# ---------------------------------------------------------------------------
def compute_bottleneck_pipeline(
    clearances: list[dict[str, Any]],
    land_notices: list[dict[str, Any]],
    tenders: list[dict[str, Any]],
    projects: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Link clearances, NHAI 3A/3D land gazettes, tenders, and capex projects into bottleneck pipelines.

    Groups records by canonical `(highway_code, state)` when a highway/corridor code is present,
    otherwise by `(state, district)` or clearance `proposal_no`.
    """
    buckets: dict[str, dict[str, Any]] = {}

    def _bucket_key(code: str | None, state: str | None, district: str | None, fallback_id: str) -> tuple[str, str]:
        st = (state or "India").strip()
        if code:
            return (f"CODE:{code.upper()}:{st.lower()}", f"{code.upper()} — {st}")
        if district:
            return (f"DIST:{st.lower()}:{district.strip().lower()}", f"{district.strip()}, {st}")
        return (f"ITEM:{fallback_id}", fallback_id)

    def _ensure_bucket(key: str, label: str, state: str, district: str | None, code: str | None) -> dict[str, Any]:
        b = buckets.get(key)
        if b is None:
            b = {
                "pipeline_key": key,
                "corridor_or_label": label,
                "highway_or_project_code": code,
                "state": state,
                "district": district,
                "clearances": [],
                "land_gazettes": [],
                "tenders": [],
                "projects": [],
            }
            buckets[key] = b
        else:
            if district and not b["district"]:
                b["district"] = district
            if code and not b["highway_or_project_code"]:
                b["highway_or_project_code"] = code
        return b

    for c in clearances:
        code = c.get("highway_or_project_code") or extract_highway_code(c.get("project_name"))
        st = c.get("state") or "India"
        dist = c.get("district")
        key, label = _bucket_key(code, st, dist, c.get("proposal_no", "clearance"))
        _ensure_bucket(key, label, st, dist, code)["clearances"].append(c)

    for n in land_notices:
        code = n.get("highway_or_project_code") or extract_highway_code(n.get("title"))
        st = n.get("state") or "India"
        dist = n.get("district")
        key, label = _bucket_key(code, st, dist, n.get("gazette_ref_no", "notice"))
        _ensure_bucket(key, label, st, dist, code)["land_gazettes"].append(n)

    # Match tenders & projects only into existing clearance/land buckets (or corridor-coded buckets)
    for t in tenders:
        title = t.get("title") or ""
        code = extract_highway_code(f"{t.get('official_ref_no') or ''} {title}")
        st = t.get("state") or "India"
        dist = t.get("district") or extract_district_from_text(title, st)
        if code:
            k_code = f"CODE:{code.upper()}:{st.lower()}"
            if k_code in buckets:
                buckets[k_code]["tenders"].append(t)
                continue
        if dist:
            k_dist = f"DIST:{st.lower()}:{dist.strip().lower()}"
            if k_dist in buckets:
                buckets[k_dist]["tenders"].append(t)
                continue
        # Secondary match on state + highway code substring in any bucket
        if code:
            for b in buckets.values():
                if b["highway_or_project_code"] and b["highway_or_project_code"].upper() == code.upper():
                    b["tenders"].append(t)
                    break

    for p in projects:
        name = p.get("name") or ""
        code = extract_highway_code(f"{p.get('official_project_code') or ''} {name}")
        st = p.get("state") or "India"
        dist = p.get("district") or extract_district_from_text(name, st)
        if code:
            k_code = f"CODE:{code.upper()}:{st.lower()}"
            if k_code in buckets:
                buckets[k_code]["projects"].append(p)
                continue
        if dist:
            k_dist = f"DIST:{st.lower()}:{dist.strip().lower()}"
            if k_dist in buckets:
                buckets[k_dist]["projects"].append(p)
                continue
        if code:
            for b in buckets.values():
                if b["highway_or_project_code"] and b["highway_or_project_code"].upper() == code.upper():
                    b["projects"].append(p)
                    break

    pipelines: list[dict[str, Any]] = []
    for b in buckets.values():
        c_list = b["clearances"]
        n_list = b["land_gazettes"]
        t_list = b["tenders"]
        p_list = b["projects"]

        stalled_c = [c for c in c_list if c.get("is_stalled")]
        granted_c = [c for c in c_list if c.get("stage") in ("EC_GRANTED", "STAGE_2_FC")]
        has_3d = any(n.get("section_type") in ("NH_ACT_3D", "NH_ACT_3G", "RFCTLARR_19") for n in n_list)
        has_3a = any(n.get("section_type") in ("NH_ACT_3A", "RFCTLARR_11") for n in n_list)

        if stalled_c:
            bottleneck_stage = "CLEARANCE_STALLED"
            severity = "CRITICAL"
            max_days = max((c.get("stall_days") or 0) for c in stalled_c)
            summary = (
                f"Blocked at PARIVESH ({stalled_c[0].get('stage')}, {max_days}d pending)"
                if max_days > 0
                else f"Blocked at PARIVESH ({stalled_c[0].get('stage')})"
            )
        elif c_list and not granted_c:
            bottleneck_stage = "CLEARANCE_IN_REVIEW"
            severity = "HIGH"
            summary = f"PARIVESH clearance in progress ({c_list[0].get('stage')}); awaiting final nod."
        elif has_3a and not has_3d:
            bottleneck_stage = "LAND_ACQUISITION_PENDING"
            severity = "HIGH"
            summary = "Section 3A intent notified; awaiting Section 3D declaration/vesting before full civil execution."
        elif (granted_c or has_3d) and not t_list and not p_list:
            bottleneck_stage = "PRE_TENDER_DELAY"
            severity = "MEDIUM"
            summary = "Clearance / 3D land vesting recorded, but no linked CPPP tender or capex project yet."
        elif p_list and all(str(p.get("status") or "").upper() == "COMPLETED" for p in p_list):
            bottleneck_stage = "COMPLETED"
            severity = "LOW"
            summary = "Clearance, land acquisition, and linked capex project completed."
        else:
            bottleneck_stage = "EXECUTION_ACTIVE"
            severity = "LOW"
            summary = f"Active corridor pipeline ({len(c_list)} clearances, {len(n_list)} land gazettes, {len(t_list)} tenders, {len(p_list)} projects)."

        est_cost = Decimal("0")
        for c in c_list:
            if c.get("project_cost_inr"):
                est_cost += Decimal(str(c["project_cost_inr"]))
        if est_cost == 0:
            for p in p_list:
                if p.get("sanctioned_budget_inr"):
                    est_cost += Decimal(str(p["sanctioned_budget_inr"]))

        pipelines.append({
            "pipeline_key": b["pipeline_key"],
            "corridor_or_label": b["corridor_or_label"],
            "highway_or_project_code": b["highway_or_project_code"],
            "state": b["state"],
            "district": b["district"],
            "bottleneck_stage": bottleneck_stage,
            "severity": severity,
            "bottleneck_summary": summary,
            "clearance_count": len(c_list),
            "stalled_clearance_count": len(stalled_c),
            "land_gazette_count": len(n_list),
            "has_section_3a": has_3a,
            "has_section_3d": has_3d,
            "linked_tender_count": len(t_list),
            "linked_project_count": len(p_list),
            "estimated_capex_inr": est_cost if est_cost > 0 else None,
            "latest_clearance_stage": c_list[0].get("stage") if c_list else None,
            "latest_gazette_section": n_list[0].get("section_type") if n_list else None,
        })

    sev_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    pipelines.sort(
        key=lambda x: (
            sev_rank.get(x["severity"], 9),
            -x["stalled_clearance_count"],
            -float(x["estimated_capex_inr"] or 0),
        )
    )
    return pipelines


# ---------------------------------------------------------------------------
# 1. District Works Scraper (PMGSY omms.nic.in / MPLADS / eGramSwaraj)
# ---------------------------------------------------------------------------
def parse_district_works_html(
    html_bytes: bytes,
    base_origin: str = "https://omms.nic.in",
    *,
    scheme_hint: str = "PMGSY",
    max_items: int = 20,
    page_url: str | None = None,
) -> list[RawSignalItem]:
    """Parse HTML tables from PMGSY (`omms.nic.in`), MPLADS (`mplads.gov.in`), or eGramSwaraj."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    signals: list[RawSignalItem] = []
    seen_refs: set[str] = set()

    for tr in soup.find_all("tr"):
        cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["td", "th"])]
        if len(cells) < 3:
            continue
        joined = " | ".join(cells)
        low = joined.lower()
        if any(h in low for h in ("s.no", "sl. no", "work name", "road name", "sanctioned cost")) and not any(
            k in low for k in ("pmgsy", "mplads", "panchayat", "road", "bridge", "school", "water", "drain", "building")
        ):
            continue

        geo = extract_indian_state(joined)
        state = geo[0] if isinstance(geo, tuple) else geo
        district = extract_district_from_text(joined, state)
        if not state and not district:
            continue

        # Pick longest descriptive cell as title
        title_candidates = [c for c in cells if len(c) >= 18 and not c.replace(".", "").isdigit()]
        if not title_candidates:
            continue
        work_title = max(title_candidates, key=len)[:320]
        if not any(k in work_title.lower() for k in ("road", "bridge", "school", "water", "drain", "panchayat", "culvert", "community", "solar", "anganwadi", "link", "upgradation", "construction", "pmgsy", "mplads")):
            continue

        amount = extract_inr_amount(joined)
        length_km = _extract_km(joined)
        status = (
            "COMPLETED"
            if "completed" in low
            else "STALLED"
            if any(k in low for k in ("stalled", "stopped", "delayed", "pending"))
            else "IN_PROGRESS"
            if any(k in low for k in ("progress", "ongoing", "awarded"))
            else "SANCTIONED"
        )

        href = None
        a_tag = tr.find("a", href=True)
        if a_tag and not str(a_tag["href"]).lower().startswith("javascript"):
            href = urljoin(fallback_url, str(a_tag["href"]).strip())

        digest = hashlib.sha1(f"{scheme_hint}:{state}:{district}:{work_title.lower()}".encode("utf-8")).hexdigest()[:8].upper()
        ref_no = f"{scheme_hint}/{(state or 'IN')[:2].upper()}/{digest}"
        if ref_no in seen_refs:
            continue
        seen_refs.add(ref_no)

        agency = (
            "National Rural Infrastructure Development Agency (PMGSY)"
            if scheme_hint == "PMGSY"
            else "Ministry of Statistics & Programme Implementation (MPLADS)"
            if scheme_hint == "MPLADS"
            else "Ministry of Panchayati Raj (eGramSwaraj)"
        )

        signals.append(
            RawSignalItem(
                external_id=ref_no,
                title=f"{scheme_hint} ({district or state}): {work_title}",
                summary=f"{scheme_hint} work in {district or 'District'}, {state or 'India'} — Status: {status}.",
                source_url=href or fallback_url,
                signal_type="DISTRICT_WORK",
                ministry_or_agency=agency,
                state=state or "India",
                amount_inr=amount,
                severity_or_tag="DISTRICT_STALLED" if status == "STALLED" else f"SCHEME_{scheme_hint}",
                published_at=None,
                metadata={
                    "portal": base_origin,
                    "feed": "html",
                    "data_provenance": PROVENANCE_OFFICIAL,
                    "work_ref_no": ref_no,
                    "scheme": scheme_hint,
                    "state": state or "India",
                    "district": district or (state or "Unspecified"),
                    "title": work_title,
                    "sector": _extract_sector(work_title, "Rural Infrastructure"),
                    "implementing_agency": agency,
                    "sanctioned_amount_inr": str(amount) if amount is not None else None,
                    "physical_length_km": length_km,
                    "status": status,
                },
            )
        )
        if len(signals) >= max_items:
            break

    return signals


def _fallback_district_works_items() -> list[RawSignalItem]:
    """Offline development/testing sample district works (strictly tagged SAMPLE, blocked in production)."""
    samples = [
        (
            "PMGSY/UP/2026/ALG-104",
            "PMGSY",
            "Uttar Pradesh",
            "Aligarh",
            "Iglas Block",
            "PMGSY-III Batch-I Upgradation of Iglas–Gonda Rural Link Road (T04 to Gonda Mandi)",
            "Roads & Highways",
            "UP Rural Roads Development Agency (UPRRDA)",
            Decimal("148500000.00"),
            Decimal("112400000.00"),
            18.4,
            "IN_PROGRESS",
            "FY2025-26",
            "https://omms.nic.in/",
        ),
        (
            "PMGSY/UP/2026/ETH-209",
            "PMGSY",
            "Uttar Pradesh",
            "Etah",
            "Aliganj Block",
            "PMGSY-III Strengthening of Aliganj–Jalesar Inter-Village All-Weather Road",
            "Roads & Highways",
            "UP Rural Roads Development Agency (UPRRDA)",
            Decimal("96200000.00"),
            Decimal("91800000.00"),
            12.6,
            "COMPLETED",
            "FY2025-26",
            "https://omms.nic.in/",
        ),
        (
            "MPLADS/MH/2026/PUN-071",
            "MPLADS",
            "Maharashtra",
            "Pune",
            "Baramati Parliamentary Constituency",
            "Construction of Smart Science Laboratory & Solar Microgrid at Zilla Parishad High School",
            "Social Infrastructure",
            "District Collectorate Pune (MPLADS)",
            Decimal("18500000.00"),
            Decimal("14200000.00"),
            None,
            "IN_PROGRESS",
            "FY2026-27",
            "https://mplads.gov.in/",
        ),
        (
            "EGRAM/BR/2026/PAT-318",
            "EGRAMSWARAJ",
            "Bihar",
            "Patna",
            "Bihta Gram Panchayat",
            "15th Finance Commission Tied Grant Piped Drinking Water & Greywater Drainage Network",
            "Water & Sanitation",
            "Bihta Gram Panchayat (eGramSwaraj)",
            Decimal("24500000.00"),
            Decimal("6800000.00"),
            None,
            "STALLED",
            "FY2026-27",
            "https://egramswaraj.gov.in/",
        ),
        (
            "PMGSY/OD/2026/SUN-412",
            "PMGSY",
            "Odisha",
            "Sundargarh",
            "Bonai Block",
            "PMGSY Tribal Connectivity Bridge & Approach Road over Brahmani Tributary",
            "Roads & Highways",
            "Odisha Rural Works Department",
            Decimal("214000000.00"),
            Decimal("156000000.00"),
            14.2,
            "IN_PROGRESS",
            "FY2025-26",
            "https://omms.nic.in/",
        ),
    ]
    out: list[RawSignalItem] = []
    for ref, scheme, state, dist, block, title, sector, agency, sanc, exp, km, status, fy, url in samples:
        util = round(float(exp / sanc * 100), 1) if sanc > 0 else None
        out.append(
            RawSignalItem(
                external_id=ref,
                title=f"{scheme} ({dist}, {state}): {title}",
                summary=f"{scheme} work in {dist} ({block}), {state} — Utilization: {util}% ({status}).",
                source_url=url,
                signal_type="DISTRICT_WORK",
                ministry_or_agency=agency,
                state=state,
                amount_inr=sanc,
                severity_or_tag="DISTRICT_STALLED" if status == "STALLED" else f"SCHEME_{scheme}",
                published_at=None,
                metadata={
                    "portal": url,
                    "fallback": True,
                    "is_sample": True,
                    "data_provenance": PROVENANCE_SAMPLE,
                    "work_ref_no": ref,
                    "scheme": scheme,
                    "state": state,
                    "district": dist,
                    "block_or_constituency": block,
                    "title": title,
                    "sector": sector,
                    "implementing_agency": agency,
                    "sanctioned_amount_inr": str(sanc),
                    "expenditure_inr": str(exp),
                    "utilization_pct": util,
                    "physical_length_km": km,
                    "status": status,
                    "sanctioned_year": fy,
                },
            )
        )
    return out


EGRAMSWARAJ_STATE_REPORT_URL = "https://egramswaraj.gov.in/ongoingActivityStateReport.do?year=2026-2027"
EGRAMSWARAJ_REPORT_PAGE_URL = "https://egramswaraj.gov.in/ongoingActivityReport.do"


def parse_egramswaraj_json_items(
    json_bytes: bytes,
    *,
    fiscal_year: str = "2026-2027",
    state_hint: str | None = None,
    max_items: int = 20,
    source_url: str = EGRAMSWARAJ_REPORT_PAGE_URL,
) -> list[RawSignalItem]:
    """Parse eGramSwaraj live JSON (`ongoingActivityStateReport.do` or `ongoingActivityZpReport.do`).

    Live state-level row shape:
      `{"code": 10, "name": "Bihar", "level": "S", "gpCount": 8051, "count": 280}`
    Live district-level row shape:
      `{"entityCode": 123, "entityName": "Aligarh", "totalGPCount": 867, "count": 42}`
    """
    payload = json.loads(json_bytes.decode("utf-8", errors="ignore"))
    if not isinstance(payload, list):
        return []

    rows_scored: list[tuple[int, dict[str, Any]]] = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        gp_total = int(row.get("gpCount") or row.get("totalGPCount") or 0)
        active_cnt = int(row.get("count") or 0)
        if gp_total <= 0 and active_cnt <= 0:
            continue
        rows_scored.append((active_cnt, row))

    # Prioritize most active states/districts first
    rows_scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("name") or pair[1].get("entityName") or "")))

    signals: list[RawSignalItem] = []
    seen_refs: set[str] = set()
    fy_short = f"FY{fiscal_year[:4]}-{fiscal_year[-2:]}"

    for active_cnt, row in rows_scored:
        level = str(row.get("level") or ("D" if state_hint else "S")).upper()
        code = str(row.get("code") or row.get("entityCode") or row.get("stateCode") or "").strip()
        raw_name = str(row.get("name") or row.get("entityName") or row.get("stateName") or "").strip()
        gp_total = int(row.get("gpCount") or row.get("totalGPCount") or 0)
        if not raw_name or not code:
            continue

        if level == "S" and not state_hint:
            geo = extract_indian_state(raw_name)
            state_name = (geo[0] if isinstance(geo, tuple) else geo) or raw_name.title()
            district_name = f"All Districts ({gp_total:,} GPs)"
            ref_no = f"EGRAM/{fiscal_year}/S-{code}"
            title = f"eGramSwaraj {fy_short} Ongoing Panchayat Works — {state_name} ({active_cnt:,} of {gp_total:,} GPs active)"
        else:
            state_name = state_hint or "India"
            district_name = raw_name.title()
            ref_no = f"EGRAM/{fiscal_year}/D-{code}"
            title = f"eGramSwaraj {fy_short} District Panchayat Works — {district_name}, {state_name} ({active_cnt:,} of {gp_total:,} GPs active)"

        if ref_no in seen_refs:
            continue
        seen_refs.add(ref_no)

        progress_pct = round((active_cnt / gp_total) * 100.0, 2) if gp_total > 0 else 0.0
        status = "IN_PROGRESS" if active_cnt > 0 else "SANCTIONED"
        summary = (
            f"Ministry of Panchayati Raj (eGramSwaraj) live {fy_short} physical progress for {district_name}, "
            f"{state_name}: {active_cnt:,} active Gram Panchayats out of {gp_total:,} total GPs ({progress_pct}%)."
        )

        signals.append(
            RawSignalItem(
                external_id=ref_no[:160],
                title=title,
                summary=summary,
                source_url=source_url,
                signal_type="DISTRICT_WORK",
                ministry_or_agency="Ministry of Panchayati Raj (eGramSwaraj)",
                state=state_name,
                amount_inr=None,
                severity_or_tag="SCHEME_EGRAMSWARAJ",
                published_at=None,
                metadata={
                    "portal": "egramswaraj.gov.in",
                    "feed": "json",
                    "data_provenance": PROVENANCE_OFFICIAL,
                    "work_ref_no": ref_no[:160],
                    "scheme": "EGRAMSWARAJ",
                    "state": state_name,
                    "district": district_name,
                    "block_or_constituency": f"{gp_total:,} Gram Panchayats",
                    "title": title,
                    "sector": "Rural Infrastructure",
                    "implementing_agency": "Ministry of Panchayati Raj (eGramSwaraj)",
                    "sanctioned_amount_inr": None,
                    "expenditure_inr": None,
                    "utilization_pct": progress_pct,
                    "physical_length_km": None,
                    "status": status,
                    "sanctioned_year": fy_short,
                    "gp_total": gp_total,
                    "gp_active_count": active_cnt,
                },
            )
        )
        if len(signals) >= max_items:
            break

    return signals


def scrape_district_works_live(
    client: PoliteLiveScraper,
    max_items: int = 20,
) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    """Scrape live Panchayat & district public works from eGramSwaraj JSON API (with HTML fallback)."""
    errors: list[str] = []
    last_status: int | None = None

    # Primary: live eGramSwaraj ongoingActivityStateReport.do JSON API (~1s, 200 OK)
    resp = client.fetch(EGRAMSWARAJ_STATE_REPORT_URL, check_robots=False)
    last_status = resp.status_code
    if resp.ok and resp.body:
        try:
            items = parse_egramswaraj_json_items(
                resp.body,
                fiscal_year="2026-2027",
                max_items=max_items,
                source_url=EGRAMSWARAJ_REPORT_PAGE_URL,
            )
            if items:
                return ("LIVE_HTTP", resp.status_code, items, None)
        except Exception as exc:
            errors.append(f"egramswaraj.gov.in: {exc}")
    elif resp.error:
        errors.append(f"egramswaraj.gov.in: {resp.error}")

    # Secondary: HTML fallback
    resp_html = client.fetch("https://egramswaraj.gov.in/")
    last_status = resp_html.status_code
    if resp_html.ok and resp_html.body:
        try:
            parsed = parse_district_works_html(
                resp_html.body,
                "https://egramswaraj.gov.in",
                scheme_hint="EGRAMSWARAJ",
                max_items=max_items,
                page_url=resp_html.url,
            )
            if parsed:
                return ("LIVE_HTTP", resp_html.status_code, parsed, "; ".join(errors) if errors else None)
        except Exception as exc:
            errors.append(f"egramswaraj.gov.in(html): {exc}")
    elif resp_html.error:
        errors.append(f"egramswaraj.gov.in(html): {resp_html.error}")

    return ("FALLBACK_CACHE", last_status, _fallback_district_works_items(), "; ".join(errors) if errors else None)


# ---------------------------------------------------------------------------
# 2. PARIVESH Environmental & Forest Clearance Scraper (parivesh.nic.in)
# ---------------------------------------------------------------------------
_PROPOSAL_NO_RE = re.compile(r"\b((?:IA|FP|WL|SW)/[A-Z]{2}/[A-Z0-9]+/\d+/\d{4})\b", re.IGNORECASE)


def parse_parivesh_clearances_html(
    html_bytes: bytes,
    base_origin: str = "https://parivesh.nic.in",
    *,
    max_items: int = 20,
    page_url: str | None = None,
    as_of_date: date | None = None,
) -> list[RawSignalItem]:
    """Parse PARIVESH HTML tables (or embedded JSON arrays) into `ENV_CLEARANCE` signals."""
    from bs4 import BeautifulSoup

    raw_text = html_bytes.decode("utf-8", errors="ignore")
    fallback_url = page_url or base_origin
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    # Try JSON response first (PARIVESH 2.0 API endpoints)
    stripped = raw_text.strip()
    if stripped.startswith(("{", "[")):
        try:
            payload = json.loads(stripped)
            rows = payload if isinstance(payload, list) else (payload.get("data") or payload.get("content") or payload.get("aaData") or [])
            if isinstance(rows, list):
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    prop = str(row.get("proposalNo") or row.get("proposal_no") or row.get("swNo") or "").strip()
                    name = str(row.get("projectName") or row.get("proposalName") or row.get("project_name") or "").strip()
                    if not prop or not name or prop in seen:
                        continue
                    seen.add(prop)
                    state_raw = str(row.get("stateName") or row.get("state") or "")
                    geo = extract_indian_state(f"{state_raw} {name}")
                    state = (geo[0] if isinstance(geo, tuple) else geo) or state_raw or "India"
                    district = str(row.get("districtName") or row.get("district") or "").strip() or extract_district_from_text(name, state)
                    stage_raw = str(row.get("proposalStatus") or row.get("stage") or row.get("status") or "APPLIED")
                    stage = classify_clearance_stage(stage_raw)
                    applied = parse_indian_date_str(str(row.get("dateOfSubmission") or row.get("appliedDate") or ""))
                    decided = parse_indian_date_str(str(row.get("dateOfGrant") or row.get("decisionDate") or ""))
                    is_stalled, stall_days = compute_clearance_stall_status(stage, applied, decided, as_of_date=as_of_date)
                    ctype = classify_clearance_type(prop, f"{name} {stage_raw}")
                    hw_code = extract_highway_code(name)
                    proponent = str(row.get("userAgencyName") or row.get("proponentName") or "").strip() or None
                    cost = extract_inr_amount(str(row.get("projectCost") or name))
                    forest_ha = float(row["forestArea"]) if row.get("forestArea") else _extract_hectares(name)

                    signals.append(
                        RawSignalItem(
                            external_id=prop[:160],
                            title=f"PARIVESH {ctype} ({stage}): {name}",
                            summary=f"Proposal {prop} in {district or state} — Stage: {stage}" + (f" ({stall_days}d pending)" if stall_days else ""),
                            source_url=fallback_url,
                            signal_type="ENV_CLEARANCE",
                            ministry_or_agency="Ministry of Environment, Forest and Climate Change (MoEFCC)",
                            state=state,
                            amount_inr=cost,
                            severity_or_tag="CLEARANCE_STALLED" if is_stalled else f"CLEARANCE_{stage}",
                            published_at=datetime(applied.year, applied.month, applied.day, tzinfo=timezone.utc) if applied else None,
                            metadata={
                                "portal": base_origin,
                                "feed": "json",
                                "data_provenance": PROVENANCE_OFFICIAL,
                                "proposal_no": prop,
                                "clearance_type": ctype,
                                "project_name": name,
                                "proponent_name": proponent,
                                "highway_or_project_code": hw_code,
                                "state": state,
                                "district": district,
                                "sector": _extract_sector(name, "Infrastructure"),
                                "stage": stage,
                                "is_stalled": is_stalled,
                                "stall_days": stall_days,
                                "forest_area_ha": forest_ha,
                                "project_cost_inr": str(cost) if cost is not None else None,
                                "applied_date": applied.isoformat() if applied else None,
                                "decision_date": decided.isoformat() if decided else None,
                            },
                        )
                    )
                    if len(signals) >= max_items:
                        return signals
        except Exception:
            pass

    soup = BeautifulSoup(raw_text, "html.parser")
    for tr in soup.find_all("tr"):
        cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["td", "th"])]
        if len(cells) < 3:
            continue
        joined = " | ".join(cells)
        m_prop = _PROPOSAL_NO_RE.search(joined)
        if not m_prop:
            continue
        prop = m_prop.group(1).upper()
        if prop in seen:
            continue
        seen.add(prop)

        # Exact 8-9 column MoEFCC transferofecvesting1.aspx layout:
        # [Sno., Proposal No, File No, Proposal Name, State Name, District Name, Date Granted, Date Transferred, ...]
        if len(cells) >= 8 and prop in cells[1].upper():
            project_name = cells[3][:360]
            geo = extract_indian_state(f"{cells[4]} {project_name}")
            state = (geo[0] if isinstance(geo, tuple) else geo) or cells[4] or "India"
            district = cells[5].strip() or extract_district_from_text(joined, state)
            stage = "EC_GRANTED" if parse_indian_date_str(cells[6]) else classify_clearance_stage(joined)
        else:
            title_candidates = [c for c in cells if prop not in c.upper() and len(c) >= 16]
            if not title_candidates:
                continue
            project_name = max(title_candidates, key=len)[:360]
            geo = extract_indian_state(joined)
            state = (geo[0] if isinstance(geo, tuple) else geo) or "India"
            district = extract_district_from_text(joined, state)
            stage = classify_clearance_stage(joined)
        ctype = classify_clearance_type(prop, joined)
        hw_code = extract_highway_code(joined)

        dates: list[date] = []
        for c in cells:
            d = parse_indian_date_str(c)
            if d:
                dates.append(d)
        applied = min(dates) if dates else None
        decided = max(dates) if len(dates) >= 2 else None
        is_stalled, stall_days = compute_clearance_stall_status(stage, applied, decided, as_of_date=as_of_date)
        cost = extract_inr_amount(joined)
        forest_ha = _extract_hectares(joined)

        href = None
        a_tag = tr.find("a", href=True)
        if a_tag and not str(a_tag["href"]).lower().startswith("javascript"):
            href = urljoin(fallback_url, str(a_tag["href"]).strip())

        signals.append(
            RawSignalItem(
                external_id=prop[:160],
                title=f"PARIVESH {ctype} ({stage}): {project_name}",
                summary=f"Proposal {prop} ({ctype}) in {district or state} — Stage: {stage}" + (f" ({stall_days}d pending)" if stall_days else ""),
                source_url=href or fallback_url,
                signal_type="ENV_CLEARANCE",
                ministry_or_agency="Ministry of Environment, Forest and Climate Change (MoEFCC)",
                state=state,
                amount_inr=cost,
                severity_or_tag="CLEARANCE_STALLED" if is_stalled else f"CLEARANCE_{stage}",
                published_at=datetime(applied.year, applied.month, applied.day, tzinfo=timezone.utc) if applied else None,
                metadata={
                    "portal": base_origin,
                    "feed": "html",
                    "data_provenance": PROVENANCE_OFFICIAL,
                    "proposal_no": prop,
                    "clearance_type": ctype,
                    "project_name": project_name,
                    "proponent_name": None,
                    "highway_or_project_code": hw_code,
                    "state": state,
                    "district": district,
                    "sector": _extract_sector(project_name, "Infrastructure"),
                    "stage": stage,
                    "is_stalled": is_stalled,
                    "stall_days": stall_days,
                    "forest_area_ha": forest_ha,
                    "project_cost_inr": str(cost) if cost is not None else None,
                    "applied_date": applied.isoformat() if applied else None,
                    "decision_date": decided.isoformat() if decided else None,
                },
            )
        )
        if len(signals) >= max_items:
            break

    return signals


def _fallback_parivesh_items() -> list[RawSignalItem]:
    """Offline development/testing sample PARIVESH clearances (strictly tagged SAMPLE, blocked in production)."""
    samples = [
        (
            "IA/UP/INFRA2/492104/2025",
            "EC",
            "Four-Laning of NH-19 Agra–Aligarh Economic Corridor Package-IV (Km 140 to Km 204)",
            "National Highways Authority of India (NHAI)",
            "NH-19",
            "Uttar Pradesh",
            "Aligarh",
            "Roads & Highways",
            "EDS_RAISED",
            True,
            245,
            14.8,
            Decimal("6840000000.00"),
            "2025-11-18",
            None,
            "https://parivesh.nic.in/",
        ),
        (
            "FP/MH/ROAD/148201/2025",
            "FC",
            "Diversion of 38.6 ha Forest Land for NH-44 Nagpur–Wardha Corridor Widening",
            "National Highways Authority of India (NHAI)",
            "NH-44",
            "Maharashtra",
            "Wardha",
            "Roads & Highways",
            "STAGE_1_FC",
            True,
            210,
            38.6,
            Decimal("4250000000.00"),
            "2025-12-20",
            None,
            "https://parivesh.nic.in/",
        ),
        (
            "IA/GJ/MIS/501882/2026",
            "CRZ",
            "Dedicated Freight Corridor Western Spur (DFCCIL-WDFC) Coastal Logistics Terminal — Bharuch",
            "Dedicated Freight Corridor Corporation of India Ltd.",
            "DFCCIL-WDFC",
            "Gujarat",
            "Bharuch",
            "Ports, Aviation & Industry",
            "EC_GRANTED",
            False,
            92,
            0.0,
            Decimal("5120000000.00"),
            "2026-06-10",
            "2026-09-10",
            "https://parivesh.nic.in/",
        ),
        (
            "FP/OD/TRANS/152904/2026",
            "FC",
            "400 kV Double Circuit Transmission Line across Sundargarh Industrial Corridor",
            "Power Grid Corporation of India Ltd. (PGCIL)",
            None,
            "Odisha",
            "Sundargarh",
            "Power & Energy",
            "DEFERRED",
            True,
            134,
            22.4,
            Decimal("2950000000.00"),
            "2026-04-05",
            None,
            "https://parivesh.nic.in/",
        ),
    ]
    out: list[RawSignalItem] = []
    for prop, ctype, pname, proponent, hw, st, dist, sector, stage, stalled, sdays, fha, cost, adate, ddate, url in samples:
        out.append(
            RawSignalItem(
                external_id=prop,
                title=f"PARIVESH {ctype} ({stage}): {pname}",
                summary=f"Proposal {prop} by {proponent} in {dist}, {st} — Stage: {stage} ({sdays}d).",
                source_url=url,
                signal_type="ENV_CLEARANCE",
                ministry_or_agency="Ministry of Environment, Forest and Climate Change (MoEFCC)",
                state=st,
                amount_inr=cost,
                severity_or_tag="CLEARANCE_STALLED" if stalled else f"CLEARANCE_{stage}",
                published_at=None,
                metadata={
                    "portal": url,
                    "fallback": True,
                    "is_sample": True,
                    "data_provenance": PROVENANCE_SAMPLE,
                    "proposal_no": prop,
                    "clearance_type": ctype,
                    "project_name": pname,
                    "proponent_name": proponent,
                    "highway_or_project_code": hw,
                    "state": st,
                    "district": dist,
                    "sector": sector,
                    "stage": stage,
                    "is_stalled": stalled,
                    "stall_days": sdays,
                    "forest_area_ha": fha,
                    "project_cost_inr": str(cost),
                    "applied_date": adate,
                    "decision_date": ddate,
                },
            )
        )
    return out


def scrape_parivesh_clearances_live(
    client: PoliteLiveScraper,
    max_items: int = 20,
) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    """Scrape live PARIVESH Environmental/Forest/CRZ clearances (`parivesh.nic.in`)."""
    targets = (
        ("https://environmentclearance.nic.in/report/transferofecvesting1.aspx", "https://environmentclearance.nic.in"),
        ("https://environmentclearance.nic.in/offlineproposal_status.aspx", "https://environmentclearance.nic.in"),
        ("https://parivesh.nic.in/", "https://parivesh.nic.in"),
    )
    last_status: int | None = None
    errors: list[str] = []
    for url, origin in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                parsed = parse_parivesh_clearances_html(resp.body, origin, max_items=max_items, page_url=resp.url)
                if parsed:
                    return ("LIVE_HTTP", resp.status_code, parsed, None)
            except Exception as exc:
                errors.append(f"{origin}: {exc}")
        elif resp.error:
            errors.append(f"{origin}: {resp.error}")
    return ("FALLBACK_CACHE", last_status, _fallback_parivesh_items(), "; ".join(errors) if errors else None)


# ---------------------------------------------------------------------------
# 3. NHAI / MoRTH Section 3A / 3D Land Acquisition Gazette Scraper (egazette.gov.in)
# ---------------------------------------------------------------------------
_GAZETTE_REF_RE = re.compile(r"(?<![A-Za-z0-9])((?:S\.O\.|G\.S\.R\.|CG-DL-E-)\s*[A-Z0-9\-]+(?:\([A-Z]\))?)(?![A-Za-z0-9])", re.IGNORECASE)


def parse_land_gazettes_html(
    html_bytes: bytes,
    base_origin: str = "https://egazette.gov.in",
    *,
    max_items: int = 20,
    page_url: str | None = None,
) -> list[RawSignalItem]:
    """Parse eGazette / MoRTH HTML tables for NH Act Section 3A / 3D / 3G & RFCTLARR notices."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    for tr in soup.find_all("tr"):
        cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["td", "th"])]
        if len(cells) < 2:
            continue
        joined = " | ".join(cells)
        low = joined.lower()
        if not any(k in low for k in ("section 3a", "section 3d", "section 3g", "3a", "3d", "land acquisition", "national highways act", "rfctlarr", "bhoomi rashi")):
            continue

        section_type = classify_gazette_section(joined)
        hw_code = extract_highway_code(joined)
        geo = extract_indian_state(joined)
        state = (geo[0] if isinstance(geo, tuple) else geo) or "India"
        district = extract_district_from_text(joined, state)

        m_ref = _GAZETTE_REF_RE.search(joined)
        ref_no = m_ref.group(1).strip() if m_ref else None

        title_candidates = [c for c in cells if len(c) >= 20]
        title = max(title_candidates, key=len)[:360] if title_candidates else joined[:300]

        if not ref_no:
            digest = hashlib.sha1(f"{section_type}:{hw_code}:{title.lower()}".encode("utf-8")).hexdigest()[:8].upper()
            ref_no = f"EGAZ/{section_type}/{digest}"
        if ref_no in seen:
            continue
        seen.add(ref_no)

        pub_date = None
        for c in cells:
            d = parse_indian_date_str(c)
            if d:
                pub_date = d
                break

        villages = _extract_villages_count(joined)
        land_ha = _extract_hectares(joined)
        href = None
        a_tag = tr.find("a", href=True)
        if a_tag and not str(a_tag["href"]).lower().startswith("javascript"):
            href = urljoin(fallback_url, str(a_tag["href"]).strip())

        signals.append(
            RawSignalItem(
                external_id=ref_no[:160],
                title=f"Land Gazette {section_type.replace('_', ' ')} ({hw_code or state}): {title}",
                summary=f"{section_type} land acquisition notification in {district or state}"
                + (f" ({land_ha} ha, {villages} villages)" if land_ha and villages else ""),
                source_url=href or fallback_url,
                signal_type="LAND_GAZETTE",
                ministry_or_agency="Ministry of Road Transport and Highways (MoRTH)",
                state=state,
                amount_inr=extract_inr_amount(joined),
                severity_or_tag=f"LAND_{section_type}",
                published_at=datetime(pub_date.year, pub_date.month, pub_date.day, tzinfo=timezone.utc) if pub_date else None,
                metadata={
                    "portal": base_origin,
                    "feed": "html",
                    "data_provenance": PROVENANCE_OFFICIAL,
                    "gazette_ref_no": ref_no[:160],
                    "section_type": section_type,
                    "highway_or_project_code": hw_code,
                    "title": title,
                    "issuing_authority": "Ministry of Road Transport and Highways (MoRTH)",
                    "state": state,
                    "district": district,
                    "villages_count": villages,
                    "land_area_ha": land_ha,
                    "published_date": pub_date.isoformat() if pub_date else None,
                },
            )
        )
        if len(signals) >= max_items:
            break

    return signals


def _fallback_land_gazette_items() -> list[RawSignalItem]:
    """Offline development/testing sample NHAI 3A/3D gazettes (strictly tagged SAMPLE, blocked in production)."""
    samples = [
        (
            "S.O. 4812(E)",
            "NH_ACT_3A",
            "NH-19",
            "Notification under Section 3A of the National Highways Act, 1956 for acquisition of land for Four-Laning of NH-19 Agra–Aligarh Economic Corridor across 14 villages in Aligarh District",
            "Ministry of Road Transport and Highways (MoRTH)",
            "Uttar Pradesh",
            "Aligarh",
            14,
            62.4,
            "2026-08-14",
            "https://egazette.gov.in/",
        ),
        (
            "S.O. 5194(E)",
            "NH_ACT_3D",
            "NH-44",
            "Declaration under Section 3D of the National Highways Act, 1956 vesting 48.2 ha across 9 villages in Wardha District for NH-44 Nagpur–Wardha Corridor",
            "Ministry of Road Transport and Highways (MoRTH)",
            "Maharashtra",
            "Wardha",
            9,
            48.2,
            "2026-10-02",
            "https://egazette.gov.in/",
        ),
        (
            "S.O. 5340(E)",
            "NH_ACT_3A",
            "NH-31",
            "Section 3A Land Acquisition Intent for NH-31 Bakhtiyarpur–Mokama Bridge Approaches across 7 villages in Patna District",
            "Ministry of Road Transport and Highways (MoRTH)",
            "Bihar",
            "Patna",
            7,
            28.5,
            "2026-11-05",
            "https://egazette.gov.in/",
        ),
    ]
    out: list[RawSignalItem] = []
    for ref, sec, hw, title, auth, st, dist, vill, ha, pdate, url in samples:
        out.append(
            RawSignalItem(
                external_id=ref,
                title=f"Land Gazette {sec.replace('_', ' ')} ({hw}): {title}",
                summary=f"{sec} land acquisition notice for {hw} in {dist}, {st} ({ha} ha across {vill} villages).",
                source_url=url,
                signal_type="LAND_GAZETTE",
                ministry_or_agency=auth,
                state=st,
                amount_inr=None,
                severity_or_tag=f"LAND_{sec}",
                published_at=None,
                metadata={
                    "portal": url,
                    "fallback": True,
                    "is_sample": True,
                    "data_provenance": PROVENANCE_SAMPLE,
                    "gazette_ref_no": ref,
                    "section_type": sec,
                    "highway_or_project_code": hw,
                    "title": title,
                    "issuing_authority": auth,
                    "state": st,
                    "district": dist,
                    "villages_count": vill,
                    "land_area_ha": ha,
                    "published_date": pdate,
                },
            )
        )
    return out


def scrape_nhai_land_gazettes_live(
    client: PoliteLiveScraper,
    max_items: int = 20,
) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    """Scrape live NHAI / MoRTH Section 3A & 3D land acquisition gazettes (`egazette.gov.in` / `bhoomirashi.gov.in`)."""
    targets = (
        ("https://egazette.gov.in/", "https://egazette.gov.in"),
        ("https://bhoomirashi.gov.in/", "https://bhoomirashi.gov.in"),
        ("https://morth.nic.in/land-acquisition", "https://morth.nic.in"),
    )
    last_status: int | None = None
    errors: list[str] = []
    for url, origin in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                parsed = parse_land_gazettes_html(resp.body, origin, max_items=max_items, page_url=resp.url)
                if parsed:
                    return ("LIVE_HTTP", resp.status_code, parsed, None)
            except Exception as exc:
                errors.append(f"{origin}: {exc}")
        elif resp.error:
            errors.append(f"{origin}: {resp.error}")
    return ("FALLBACK_CACHE", last_status, _fallback_land_gazette_items(), "; ".join(errors) if errors else None)


# ---------------------------------------------------------------------------
# 4. Cross-Wiring Engine: Signals -> DistrictWorks / Clearances / LandGazettes / EntityLinks
# ---------------------------------------------------------------------------
def crosswire_districts_clearances_from_signals(
    session: Any,
    signals: list[Any],
    raw_doc_id: uuid.UUID | None,
) -> dict[str, int]:
    """Upsert Phase 10.3 tables and cross-wire Clearance <-> Land Gazette <-> Tender <-> Project in `entity_links`."""
    from sqlalchemy import select

    from app.db.models import (
        DistrictWork,
        EntityLink,
        EnvironmentalClearance,
        GeoRegion,
        LandGazetteNotice,
        Project,
        Tender,
    )

    stats = {
        "district_works_upserted": 0,
        "clearances_upserted": 0,
        "land_gazettes_upserted": 0,
        "entity_links_created": 0,
        "stalled_clearances_detected": 0,
    }

    # Build quick lookup for LGD district codes
    lgd_districts = session.execute(
        select(GeoRegion).where(GeoRegion.level == "DISTRICT")
    ).scalars().all()
    lgd_by_name: dict[str, str] = {r.name.strip().lower(): r.lgd_code for r in lgd_districts}

    existing_links: set[tuple[str, uuid.UUID, str, uuid.UUID, str]] = {
        (lnk.from_type, lnk.from_id, lnk.to_type, lnk.to_id, lnk.relation_type)
        for lnk in session.execute(select(EntityLink)).scalars().all()
    }

    def _add_link(ft: str, fid: uuid.UUID, tt: str, tid: uuid.UUID, rel: str, conf: float = 0.9) -> None:
        key = (ft, fid, tt, tid, rel)
        if key in existing_links:
            return
        existing_links.add(key)
        session.add(
            EntityLink(
                link_id=uuid.uuid4(),
                from_type=ft,
                from_id=fid,
                to_type=tt,
                to_id=tid,
                relation_type=rel,
                confidence_score=conf,
            )
        )
        stats["entity_links_created"] += 1

    all_tenders = session.execute(select(Tender).limit(500)).scalars().all()
    all_projects = session.execute(select(Project).limit(500)).scalars().all()

    for sig in signals:
        meta = dict(getattr(sig, "raw_metadata_json", None) or {})
        prov = str(meta.get("data_provenance") or PROVENANCE_OFFICIAL).upper()

        if sig.signal_type == "DISTRICT_WORK":
            ref_no = str(meta.get("work_ref_no") or sig.external_id)[:160]
            dist_name = str(meta.get("district") or "Unspecified")[:160]
            lgd_code = lgd_by_name.get(dist_name.lower())
            sanc = Decimal(str(meta["sanctioned_amount_inr"])) if meta.get("sanctioned_amount_inr") else sig.amount_inr
            exp = Decimal(str(meta["expenditure_inr"])) if meta.get("expenditure_inr") else None
            util = meta.get("utilization_pct")
            if util is None and sanc and exp and sanc > 0:
                util = round(float(exp / sanc * 100), 1)

            existing = session.execute(
                select(DistrictWork).where(DistrictWork.work_ref_no == ref_no)
            ).scalar_one_or_none()
            if existing is None:
                work = DistrictWork(
                    work_id=uuid.uuid4(),
                    work_ref_no=ref_no,
                    scheme=str(meta.get("scheme") or "PMGSY")[:32],
                    state=str(meta.get("state") or sig.state or "India")[:100],
                    district=dist_name,
                    district_lgd_code=lgd_code,
                    block_or_constituency=meta.get("block_or_constituency"),
                    title=str(meta.get("title") or sig.title),
                    sector=str(meta.get("sector") or "Rural Infrastructure")[:120],
                    implementing_agency=meta.get("implementing_agency") or sig.ministry_or_agency,
                    contractor_name=meta.get("contractor_name"),
                    sanctioned_amount_inr=sanc,
                    expenditure_inr=exp,
                    utilization_pct=util,
                    physical_length_km=meta.get("physical_length_km"),
                    status=str(meta.get("status") or "IN_PROGRESS")[:48],
                    sanctioned_year=meta.get("sanctioned_year"),
                    portal_source=sig.scraper_code,
                    source_url=sig.source_url,
                    source_doc_id=raw_doc_id,
                    data_provenance=prov,
                    metadata_json=meta,
                )
                session.add(work)
                session.flush()
                stats["district_works_upserted"] += 1
            else:
                work = existing
                if lgd_code and not work.district_lgd_code:
                    work.district_lgd_code = lgd_code
                if prov == PROVENANCE_OFFICIAL and work.data_provenance != PROVENANCE_OFFICIAL:
                    work.data_provenance = PROVENANCE_OFFICIAL

            _add_link("SCRAPED_SIGNAL", sig.signal_id, "DISTRICT_WORK", work.work_id, "TRACKS_DISTRICT_WORK", 0.96)

        elif sig.signal_type == "ENV_CLEARANCE":
            prop_no = str(meta.get("proposal_no") or sig.external_id)[:160]
            adate = parse_indian_date_str(str(meta.get("applied_date") or ""))
            ddate = parse_indian_date_str(str(meta.get("decision_date") or ""))
            stage = str(meta.get("stage") or "APPLIED")[:64]
            is_stalled = bool(meta.get("is_stalled"))
            stall_days = meta.get("stall_days")
            hw_code = meta.get("highway_or_project_code") or extract_highway_code(sig.title)

            existing = session.execute(
                select(EnvironmentalClearance).where(EnvironmentalClearance.proposal_no == prop_no)
            ).scalar_one_or_none()
            if existing is None:
                clr = EnvironmentalClearance(
                    clearance_id=uuid.uuid4(),
                    proposal_no=prop_no,
                    clearance_type=str(meta.get("clearance_type") or "EC")[:32],
                    project_name=str(meta.get("project_name") or sig.title),
                    proponent_name=meta.get("proponent_name"),
                    highway_or_project_code=hw_code,
                    state=str(meta.get("state") or sig.state or "India")[:100],
                    district=meta.get("district"),
                    sector=str(meta.get("sector") or "Infrastructure")[:120],
                    stage=stage,
                    is_stalled=is_stalled,
                    stall_days=int(stall_days) if stall_days is not None else None,
                    forest_area_ha=float(meta["forest_area_ha"]) if meta.get("forest_area_ha") is not None else None,
                    project_cost_inr=Decimal(str(meta["project_cost_inr"])) if meta.get("project_cost_inr") else sig.amount_inr,
                    applied_date=adate,
                    decision_date=ddate,
                    portal_source=sig.scraper_code,
                    source_url=sig.source_url,
                    source_doc_id=raw_doc_id,
                    data_provenance=prov,
                    metadata_json=meta,
                )
                session.add(clr)
                session.flush()
                stats["clearances_upserted"] += 1
            else:
                clr = existing
                clr.stage = stage
                clr.is_stalled = is_stalled
                if stall_days is not None:
                    clr.stall_days = int(stall_days)
                if prov == PROVENANCE_OFFICIAL:
                    clr.data_provenance = PROVENANCE_OFFICIAL

            if clr.is_stalled:
                stats["stalled_clearances_detected"] += 1

            _add_link("SCRAPED_SIGNAL", sig.signal_id, "ENV_CLEARANCE", clr.clearance_id, "TRACKS_CLEARANCE", 0.96)

            # Cross-wire Clearance -> LandGazettes / Tenders / Projects by highway code
            if hw_code:
                matched_notices = session.execute(
                    select(LandGazetteNotice).where(LandGazetteNotice.highway_or_project_code == hw_code)
                ).scalars().all()
                for n in matched_notices:
                    _add_link("ENV_CLEARANCE", clr.clearance_id, "LAND_GAZETTE", n.notice_id, "CORRIDOR_LAND_LINK", 0.92)
                for t in all_tenders:
                    if hw_code.lower() in f"{t.official_ref_no} {t.title}".lower():
                        _add_link("ENV_CLEARANCE", clr.clearance_id, "TENDER", t.tender_id, "CLEARANCE_FOR_TENDER", 0.88)
                for p in all_projects:
                    if hw_code.lower() in f"{p.official_project_code or ''} {p.name}".lower():
                        _add_link("ENV_CLEARANCE", clr.clearance_id, "PROJECT", p.project_id, "CLEARANCE_FOR_PROJECT", 0.90)

        elif sig.signal_type == "LAND_GAZETTE":
            ref_no = str(meta.get("gazette_ref_no") or sig.external_id)[:160]
            pdate = parse_indian_date_str(str(meta.get("published_date") or ""))
            hw_code = meta.get("highway_or_project_code") or extract_highway_code(sig.title)

            existing = session.execute(
                select(LandGazetteNotice).where(LandGazetteNotice.gazette_ref_no == ref_no)
            ).scalar_one_or_none()
            if existing is None:
                notice = LandGazetteNotice(
                    notice_id=uuid.uuid4(),
                    gazette_ref_no=ref_no,
                    section_type=str(meta.get("section_type") or "NH_ACT_3A")[:32],
                    highway_or_project_code=hw_code,
                    title=str(meta.get("title") or sig.title),
                    issuing_authority=str(meta.get("issuing_authority") or sig.ministry_or_agency or "MoRTH")[:255],
                    state=str(meta.get("state") or sig.state or "India")[:100],
                    district=meta.get("district"),
                    villages_count=int(meta["villages_count"]) if meta.get("villages_count") is not None else None,
                    land_area_ha=float(meta["land_area_ha"]) if meta.get("land_area_ha") is not None else None,
                    published_date=pdate,
                    portal_source=sig.scraper_code,
                    source_url=sig.source_url,
                    source_doc_id=raw_doc_id,
                    data_provenance=prov,
                    metadata_json=meta,
                )
                session.add(notice)
                session.flush()
                stats["land_gazettes_upserted"] += 1
            else:
                notice = existing
                if prov == PROVENANCE_OFFICIAL:
                    notice.data_provenance = PROVENANCE_OFFICIAL

            _add_link("SCRAPED_SIGNAL", sig.signal_id, "LAND_GAZETTE", notice.notice_id, "TRACKS_LAND_GAZETTE", 0.96)

            if hw_code:
                matched_clrs = session.execute(
                    select(EnvironmentalClearance).where(EnvironmentalClearance.highway_or_project_code == hw_code)
                ).scalars().all()
                for c in matched_clrs:
                    _add_link("ENV_CLEARANCE", c.clearance_id, "LAND_GAZETTE", notice.notice_id, "CORRIDOR_LAND_LINK", 0.92)
                for t in all_tenders:
                    if hw_code.lower() in f"{t.official_ref_no} {t.title}".lower():
                        _add_link("LAND_GAZETTE", notice.notice_id, "TENDER", t.tender_id, "LAND_FOR_TENDER", 0.88)
                for p in all_projects:
                    if hw_code.lower() in f"{p.official_project_code or ''} {p.name}".lower():
                        _add_link("LAND_GAZETTE", notice.notice_id, "PROJECT", p.project_id, "LAND_FOR_PROJECT", 0.90)

    return stats
