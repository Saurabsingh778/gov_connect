"""Phase 10.2 Contractor Award & Debarment Intelligence ("Follow the Contractor").

Scrapes and normalizes:
  1. ``cppp_award_of_contract``: Central Public Procurement Portal (eprocure.gov.in) Award of Contract
     (AOC) & GeM contract awards with bidder counts, award values, and winning contractor normalization.
  2. ``debarment_watchlists``: CPPP Debarred Bidders, GeM Suspended Sellers, NHAI & Indian Railways
     banning/debarment circulars with active/expired duration tracking and severity classification.

Cross-wires Tender <-> Winning Contractor <-> Debarment Order <-> CAG Audit Red-Flag in `entity_links`,
computes composite contractor risk scores (0-100) and agency repeat-winner concentration (HHI), and
strictly enforces DPDP Act 2023 PII scrubbing and the centralized OFFICIAL / ESTIMATE / SAMPLE contract.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urljoin

from services.connectors.provenance import (
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    classify_signal_provenance,
)
from services.doc_intel.geo_extractor import extract_indian_state
from services.doc_intel.pii_scrubber import scrub_text
from services.scrapers.engine import PoliteLiveScraper, RawSignalItem, extract_inr_amount

# Corporate legal suffix & prefix patterns stripped during canonical entity resolution
_PREFIX_RE = re.compile(r"^\s*(?:m/s\.?|messrs\.?|shri|smt\.?)\s+", re.IGNORECASE)
_SUFFIX_RE = re.compile(
    r"\b(?:private\s+limited|pvt\.?\s*ltd\.?|public\s+limited|limited|ltd\.?|llp|inc\.?|corp\.?|corporation|co\.?)\b",
    re.IGNORECASE,
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_MULTI_SPACE_RE = re.compile(r"\s+")

_CIN_OR_GSTIN_RE = re.compile(
    r"\b([LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}|\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]|GEM-[A-Z0-9-]{4,20})\b"
)
_BIDDER_COUNT_RE = re.compile(
    r"(?:no\.?\s*of\s*bidders?|bids?\s*received|bidders?\s*participated|total\s*bids?)\s*[:=-]?\s*(\d{1,3})",
    re.IGNORECASE,
)
_SINGLE_BIDDER_RE = re.compile(r"\bsingle\s*(?:bid|bidder|tender)\b", re.IGNORECASE)
_TENDER_REF_RE = re.compile(
    r"\b((?:NHAI|GEM|CPPP|IRCON|RVNL|CPWD|MoRTH|AIIMS|NTPC|PGCIL|BRO|PWD)[/-][A-Z0-9/_-]{4,40})\b",
    re.IGNORECASE,
)
_DURATION_YEARS_RE = re.compile(r"(?:for\s+(?:a\s+period\s+of\s+)?|banned\s+for\s+)(\d{1,2})\s*years?", re.IGNORECASE)


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def normalize_contractor_name(raw_name: str) -> str:
    """Normalize a contractor name into a deterministic lookup key for entity resolution."""
    cleaned = scrub_text(raw_name or "").cleaned_text.strip()
    cleaned = _PREFIX_RE.sub("", cleaned)
    cleaned = _SUFFIX_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("&", " and ")
    cleaned = _NON_ALNUM_RE.sub(" ", cleaned.lower())
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    return cleaned[:230] or "unknown contractor"


def clean_canonical_name(raw_name: str) -> str:
    """Produce a display-ready, DPDP-scrubbed canonical corporate name."""
    cleaned = scrub_text(raw_name or "").cleaned_text.strip()
    cleaned = _PREFIX_RE.sub("", cleaned)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip(" ,-")
    return cleaned[:230] or "Unknown Contractor"


def detect_entity_type(name: str) -> str:
    low = (name or "").lower()
    if any(k in low for k in ("jv", "joint venture", "consortium")):
        return "JV_CONSORTIUM"
    if any(k in low for k in ("ircon", "rvnl", "nbcc", "bhel", "ntpc", "rites", "epil", "nhpc", "psu")):
        return "PSU"
    if "llp" in low:
        return "LLP"
    if "pvt" in low or "private limited" in low:
        return "PRIVATE_LTD"
    if "limited" in low or "ltd" in low:
        return "PUBLIC_LTD"
    return "PROPRIETORSHIP"


def parse_indian_date_str(raw: str | None) -> date | None:
    """Parse common Indian portal date formats (DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD, DD Mon YYYY)."""
    if not raw:
        return None
    s = raw.strip()
    m = re.search(r"(\d{4}-\d{2}-\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})", s)
    if not m:
        return None
    token = m.group(1)
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(token, fmt).date()
        except ValueError:
            continue
    return None


def classify_debarment_reason(text: str) -> tuple[str, str]:
    """Return `(reason_category, severity)` from debarment circular text."""
    low = (text or "").lower()
    if any(k in low for k in ("cartel", "bid rigging", "bid-rigging", "collusion", "cci")):
        return ("BID_RIGGING", "CRITICAL")
    if any(k in low for k in ("forgery", "forged", "fake", "fraud", "fabricated", "false document", "misrepresentation")):
        return ("FORGERY_FRAUD", "CRITICAL")
    if any(k in low for k in ("bribe", "corruption", "cbi", "vigilance", "cvc", "kickback")):
        return ("CORRUPTION", "CRITICAL")
    if any(k in low for k in ("collapse", "safety", "fatality", "structural failure", "substandard material")):
        return ("SAFETY_VIOLATION", "CRITICAL")
    if any(k in low for k in ("abandon", "non-execution", "non execution", "failure to supply", "default")):
        return ("NON_EXECUTION", "HIGH")
    if any(k in low for k in ("poor performance", "unsatisfactory", "delay", "quality", "terminated")):
        return ("POOR_PERFORMANCE", "HIGH")
    return ("OTHER", "MEDIUM")


def _extract_sector_from_text(text: str) -> str:
    low = (text or "").lower()
    if any(k in low for k in ("highway", "nhai", "expressway", "road", "bridge", "tunnel", "nh-")):
        return "Roads & Highways"
    if any(k in low for k in ("rail", "track", "locomotive", "signalling", "rvnl", "station", "metro")):
        return "Railways & Metro"
    if any(k in low for k in ("hospital", "aiims", "medical", "pharma", "health", "diagnostic")):
        return "Healthcare"
    if any(k in low for k in ("power", "solar", "substation", "transmission", "grid", "ntpc")):
        return "Power & Energy"
    if any(k in low for k in ("water", "jal jeevan", "sewerage", "irrigation", "dam", "canal")):
        return "Water & Sanitation"
    if any(k in low for k in ("defence", "border", "drdo", "radar", "ordnance")):
        return "Defence"
    if any(k in low for k in ("it ", "software", "cloud", "server", "nic", "cyber", "smart city")):
        return "Digital & IT"
    return "Public Works & Infrastructure"


def compute_contractor_risk(
    *,
    active_debarments: int = 0,
    historical_debarments: int = 0,
    awarded_while_debarred: bool = False,
    single_bid_ratio: float = 0.0,
    cag_audit_links: int = 0,
    max_agency_share_pct: float = 0.0,
) -> tuple[float, str, list[str]]:
    """Compute a transparent, deterministic 0-100 risk score, risk level, and risk flags.

    Weights:
      - Active debarment order: +50 (plus +10 per additional active order, capped at +65)
      - Awarded a public contract while actively debarred: +30 (automatic CRITICAL)
      - Historical (expired) debarment order: +18 (plus +6 per additional, capped at +28)
      - Linked CAG audit red-flag signal: +15 per link (capped at +25)
      - Single-bidder award pattern (>= 50% of awards with 1 bidder): +15
      - High repeat-winner agency concentration (>= 40% share): +12
    """
    score = 0.0
    flags: list[str] = []

    if active_debarments > 0:
        score += min(65.0, 50.0 + (active_debarments - 1) * 10.0)
        flags.append("ACTIVE_DEBARMENT")
    if awarded_while_debarred:
        score += 30.0
        flags.append("AWARDED_WHILE_DEBARRED")
    if historical_debarments > 0:
        score += min(28.0, 18.0 + (historical_debarments - 1) * 6.0)
        flags.append("HISTORICAL_DEBARMENT")
    if cag_audit_links > 0:
        score += min(25.0, cag_audit_links * 15.0)
        flags.append("CAG_AUDIT_LINKED")
    if single_bid_ratio >= 0.5:
        score += 15.0
        flags.append("SINGLE_BIDDER_PATTERN")
    if max_agency_share_pct >= 40.0:
        score += 12.0
        flags.append("REPEAT_WINNER_CONCENTRATION")

    bounded = round(min(100.0, max(0.0, score)), 2)
    if awarded_while_debarred or bounded >= 75.0:
        level = "CRITICAL"
    elif bounded >= 45.0:
        level = "HIGH"
    elif bounded >= 20.0:
        level = "MEDIUM"
    else:
        level = "LOW"
    return bounded, level, flags


def compute_agency_concentration(
    awards: list[dict[str, Any]],
    *,
    min_awards: int = 1,
) -> list[dict[str, Any]]:
    """Compute repeat-winner concentration and Herfindahl-Hirschman Index (HHI, 0-10000) per agency.

    Each award dict should include:
      `ministry_or_agency`, `contractor_id`, `contractor_name`, `award_value_inr`, `bidder_count`, `is_debarred`.
    """
    by_agency: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in awards:
        agency = str(row.get("ministry_or_agency") or "Unspecified Agency").strip()
        by_agency[agency].append(row)

    results: list[dict[str, Any]] = []
    for agency, rows in by_agency.items():
        if len(rows) < min_awards:
            continue
        contractor_vals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
        contractor_counts: dict[str, int] = defaultdict(int)
        contractor_names: dict[str, str] = {}
        single_bid_count = 0
        debarred_awards_count = 0
        total_val = Decimal("0")

        for r in rows:
            cid = str(r.get("contractor_id") or r.get("contractor_name") or "unknown")
            cname = str(r.get("contractor_name") or "Unknown Contractor")
            contractor_names[cid] = cname
            contractor_counts[cid] += 1
            raw_v = r.get("award_value_inr")
            try:
                v = Decimal(str(raw_v)) if raw_v not in (None, "") else Decimal("0")
            except InvalidOperation:
                v = Decimal("0")
            contractor_vals[cid] += v
            total_val += v
            if r.get("bidder_count") == 1:
                single_bid_count += 1
            if r.get("is_debarred"):
                debarred_awards_count += 1

        # Compute HHI by value share when value > 0, else by award count share
        hhi = 0.0
        top_cid = ""
        top_share = 0.0
        for cid, count in contractor_counts.items():
            if total_val > 0:
                share_pct = float((contractor_vals[cid] / total_val) * Decimal("100"))
            else:
                share_pct = (count / len(rows)) * 100.0
            hhi += share_pct * share_pct
            if share_pct > top_share:
                top_share = share_pct
                top_cid = cid

        repeat_winners = sum(1 for c in contractor_counts.values() if c >= 2)
        concentration_risk = (
            "HIGH" if (hhi >= 2500.0 or top_share >= 50.0) else ("MEDIUM" if hhi >= 1500.0 else "LOW")
        )

        results.append(
            {
                "ministry_or_agency": agency,
                "total_awards": len(rows),
                "unique_contractors": len(contractor_counts),
                "repeat_winners_count": repeat_winners,
                "total_value_inr": total_val.quantize(Decimal("0.01")),
                "top_contractor_id": top_cid,
                "top_contractor_name": contractor_names.get(top_cid, "Unknown"),
                "top_contractor_share_pct": round(top_share, 2),
                "hhi_score": round(hhi, 1),
                "single_bidder_awards": single_bid_count,
                "debarred_contractor_awards": debarred_awards_count,
                "concentration_risk": concentration_risk,
            }
        )

    results.sort(key=lambda x: (x["hhi_score"], float(x["total_value_inr"])), reverse=True)
    return results


# ---------------------------------------------------------------------------
# 1. CPPP / GeM Award of Contract (AOC) Scraper
# ---------------------------------------------------------------------------
def parse_cppp_aoc_html_items(
    html_bytes: bytes,
    base_origin: str = "https://eprocure.gov.in",
    max_items: int = 20,
    page_url: str | None = None,
) -> list[RawSignalItem]:
    """Parse CPPP / GeM Award of Contract (AOC) HTML tables into `RawSignalItem` records."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    for tr in soup.find_all("tr"):
        cells = [
            " ".join(td.get_text(" ", strip=True).split())
            for td in tr.find_all(["td", "th"])
        ]
        if len(cells) < 3:
            continue
        joined = " | ".join(cells)
        low = joined.lower()
        # Skip header rows
        if "awarded to" in low and ("tender" in low or "contract" in low) and len(cells) >= 3:
            if not any(ch.isdigit() for ch in joined):
                continue
        if any(skip in low for skip in ("sl.no", "s.no", "sno", "organisation chain")) and not any(
            k in low for k in ("ltd", "limited", "infra", "construction", "projects", "engineering", "m/s", "crore", "lakh")
        ):
            continue

        # Identify link, contractor name, agency, tender ref, value, bidder count, date
        anchor = tr.find("a", href=True)
        href = str(anchor["href"]).strip() if anchor else ""
        resolved_url = (
            urljoin(fallback_url, href)
            if href and not href.lower().startswith("javascript") and href != "#"
            else fallback_url
        )

        # Heuristic column extraction across CPPP AOC layouts (Title, Ref/Org, Contractor, Value, Date, Bidders)
        contractor_name: str | None = None
        title: str | None = None
        agency: str | None = None
        award_date_obj: date | None = None
        bidder_count: int | None = None

        for cell in cells:
            c_low = cell.lower()
            if award_date_obj is None:
                parsed_d = parse_indian_date_str(cell)
                if parsed_d is not None and len(cell) <= 25:
                    award_date_obj = parsed_d
                    continue
            if bidder_count is None:
                bm = _BIDDER_COUNT_RE.search(cell)
                if bm:
                    bidder_count = int(bm.group(1))
                    continue
                if cell.isdigit() and 1 <= int(cell) <= 50 and len(cells) >= 5:
                    bidder_count = int(cell)
                    continue
            if contractor_name is None and any(
                k in c_low
                for k in (
                    "pvt",
                    "private",
                    "limited",
                    "ltd",
                    "llp",
                    "m/s",
                    "infra",
                    "builders",
                    "constructions",
                    "enterprises",
                    "solutions",
                    "consortium",
                    "jv",
                )
            ):
                if not any(gov in c_low for gov in ("ministry of", "authority of india", "department of", "railways")):
                    contractor_name = clean_canonical_name(cell)
                    continue
            if agency is None and any(
                gov in c_low
                for gov in ("ministry", "nhai", "railways", "cpwd", "pwd", "aiims", "ntpc", "department", "authority", "gem", "municipal")
            ):
                agency = cell[:190]
                continue
            if title is None and len(cell) >= 22:
                title = cell[:280]

        if not contractor_name or not title:
            continue

        amount = extract_inr_amount(joined)
        if bidder_count is None and _SINGLE_BIDDER_RE.search(joined):
            bidder_count = 1

        ref_m = _TENDER_REF_RE.search(joined)
        tender_ref = ref_m.group(1).upper() if ref_m else None
        award_ref = f"AOC-{_short_hash(f'{contractor_name}|{title}|{tender_ref or resolved_url}')}"
        if award_ref in seen:
            continue
        seen.add(award_ref)

        reg_m = _CIN_OR_GSTIN_RE.search(joined)
        reg_id = reg_m.group(1) if reg_m else None
        geo_res = extract_indian_state(joined)
        state = geo_res[0] if isinstance(geo_res, tuple) else geo_res
        sector = _extract_sector_from_text(f"{title} {agency or ''}")
        severity = "RED_FLAG_AWARD" if bidder_count == 1 else "CONTRACT_AWARD"
        pub_dt = (
            datetime(award_date_obj.year, award_date_obj.month, award_date_obj.day, tzinfo=timezone.utc)
            if award_date_obj
            else datetime.now(timezone.utc)
        )

        signals.append(
            RawSignalItem(
                external_id=award_ref,
                title=f"Award of Contract: {title[:220]} — {contractor_name}",
                summary=(
                    f"Awarded to {contractor_name}"
                    + (f" by {agency}" if agency else "")
                    + (f" (Bidders: {bidder_count})" if bidder_count is not None else "")
                    + f". {joined[:320]}"
                ),
                source_url=resolved_url,
                signal_type="CONTRACT_AWARD",
                ministry_or_agency=agency or "Central Public Procurement Portal (CPPP)",
                state=state,
                amount_inr=amount,
                severity_or_tag=severity,
                published_at=pub_dt,
                metadata={
                    "portal": "eprocure.gov.in",
                    "feed": "html",
                    "data_provenance": PROVENANCE_OFFICIAL,
                    "award_ref_no": award_ref,
                    "tender_ref_no": tender_ref,
                    "contractor_name": contractor_name,
                    "normalized_contractor_name": normalize_contractor_name(contractor_name),
                    "registration_id": reg_id,
                    "entity_type": detect_entity_type(contractor_name),
                    "sector": sector,
                    "bidder_count": bidder_count,
                    "award_date": award_date_obj.isoformat() if award_date_obj else None,
                    "award_title": title,
                },
            )
        )
        if len(signals) >= max_items:
            break

    return signals


def _fallback_cppp_aoc_items() -> list[RawSignalItem]:
    """Offline development/testing sample AOC items (strictly tagged SAMPLE, blocked in production)."""
    samples = [
        (
            "AOC-FALLBACK-01",
            "NHAI/2026/UP/NH19-PKG4",
            "Four-Laning of NH-19 Agra-Aligarh Economic Corridor Package-IV (EPC)",
            "Vindhya Highways Infrastructure Pvt. Ltd.",
            "U45201DL2014PTC268412",
            "National Highways Authority of India (NHAI)",
            "Uttar Pradesh",
            Decimal("6840000000.00"),
            1,
            "2026-11-12",
            "https://eprocure.gov.in/cppp/resultoftendersnew",
        ),
        (
            "AOC-FALLBACK-02",
            "RVNL/2026/MH/ELECT-09",
            "2x25 kV Overhead Electrification & Kavach Signalling Works — Nagpur-Wardha Section",
            "Deccan Rail Systems Ltd.",
            "L29100MH2008PLC182341",
            "Ministry of Railways",
            "Maharashtra",
            Decimal("4125000000.00"),
            4,
            "2026-11-28",
            "https://eprocure.gov.in/cppp/resultoftendersnew",
        ),
        (
            "AOC-FALLBACK-03",
            "NHAI/2026/BR/NH31-PKG2",
            "Rehabilitation & Upgradation of NH-31 Bakhtiyarpur-Mokama Bridge Approaches",
            "Vindhya Highways Infrastructure Pvt. Ltd.",
            "U45201DL2014PTC268412",
            "National Highways Authority of India (NHAI)",
            "Bihar",
            Decimal("3290000000.00"),
            1,
            "2026-12-04",
            "https://eprocure.gov.in/cppp/resultoftendersnew",
        ),
        (
            "AOC-FALLBACK-04",
            "GEM/2026/B/5189402",
            "Supply & Installation of 128-Slice CT Scanners for AIIMS Regional Trauma Centres",
            "Bharat MedTech Diagnostics Pvt. Ltd.",
            "GEM-MED-2026-041",
            "Ministry of Health and Family Welfare",
            "Delhi",
            Decimal("895000000.00"),
            3,
            "2026-12-09",
            "https://gem.gov.in/",
        ),
    ]
    out: list[RawSignalItem] = []
    for eid, tref, title, cname, reg_id, agency, state, val, bidders, adate, url in samples:
        out.append(
            RawSignalItem(
                external_id=eid,
                title=f"Award of Contract: {title} — {cname}",
                summary=f"Awarded to {cname} by {agency} (Bidders: {bidders}) for {title}.",
                source_url=url,
                signal_type="CONTRACT_AWARD",
                ministry_or_agency=agency,
                state=state,
                amount_inr=val,
                severity_or_tag="RED_FLAG_AWARD" if bidders == 1 else "CONTRACT_AWARD",
                published_at=None,
                metadata={
                    "portal": "eprocure.gov.in",
                    "fallback": True,
                    "is_sample": True,
                    "data_provenance": PROVENANCE_SAMPLE,
                    "award_ref_no": eid,
                    "tender_ref_no": tref,
                    "contractor_name": cname,
                    "normalized_contractor_name": normalize_contractor_name(cname),
                    "registration_id": reg_id,
                    "entity_type": detect_entity_type(cname),
                    "sector": _extract_sector_from_text(f"{title} {agency}"),
                    "bidder_count": bidders,
                    "award_date": adate,
                    "award_title": title,
                },
            )
        )
    return out


def scrape_cppp_aoc_live(
    client: PoliteLiveScraper,
    max_items: int = 20,
) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    """Scrape live Award of Contract (AOC) tables from CPPP (eprocure.gov.in)."""
    targets = (
        ("https://eprocure.gov.in/epublish/app?page=ResultOfTenders&service=page", "https://eprocure.gov.in"),
        ("https://www.ireps.gov.in/html/misc/awardedSupplyContractZonalRly.html", "https://www.ireps.gov.in"),
        ("https://eprocure.gov.in/epublish/app", "https://eprocure.gov.in"),
    )
    last_status: int | None = None
    last_err: str | None = None
    for url, origin in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                items = parse_cppp_aoc_html_items(resp.body, origin, max_items=max_items, page_url=resp.url)
                if items:
                    return ("LIVE_HTTP", resp.status_code, items, None)
            except Exception as exc:
                last_err = f"AOC HTML parse error: {exc}"
        elif resp.error:
            last_err = resp.error
    return ("FALLBACK_CACHE", last_status, _fallback_cppp_aoc_items(), last_err)


# ---------------------------------------------------------------------------
# 2. Debarment & Blacklist Watchlist Scraper (CPPP / GeM / NHAI / Railways)
# ---------------------------------------------------------------------------
def parse_debarment_html_items(
    html_bytes: bytes,
    base_origin: str = "https://eprocure.gov.in",
    *,
    authority_hint: str | None = None,
    max_items: int = 20,
    page_url: str | None = None,
    as_of_date: date | None = None,
) -> list[RawSignalItem]:
    """Parse CPPP / GeM / NHAI / Railways debarment tables or circular links into `RawSignalItem` records."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    today = as_of_date or date.today()
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    default_authority = authority_hint or (
        "National Highways Authority of India (NHAI)"
        if "nhai" in base_origin.lower()
        else "Ministry of Railways"
        if "indianrailways" in base_origin.lower()
        else "Government e-Marketplace (GeM)"
        if "gem.gov.in" in base_origin.lower()
        else "Central Public Procurement Portal (CPPP)"
    )

    for tr in soup.find_all("tr"):
        cells = [
            " ".join(td.get_text(" ", strip=True).split())
            for td in tr.find_all(["td", "th"])
        ]
        if len(cells) < 2:
            continue
        joined = " | ".join(cells)
        low = joined.lower()
        if any(hdr in low for hdr in ("name of firm", "debarred bidder", "bidder name", "seller name", "sl. no", "s.no")) and not any(
            k in low for k in ("ltd", "limited", "infra", "m/s", "pvt", "consortium", "builders", "enterprises", "llp", "co.")
        ):
            continue

        contractor_name: str | None = None
        reason_text: str | None = None
        authority: str = default_authority
        dates_found: list[date] = []
        order_ref: str | None = None

        for cell in cells:
            c_low = cell.lower()
            d_val = parse_indian_date_str(cell)
            if d_val is not None and len(cell) <= 28:
                dates_found.append(d_val)
                continue
            if contractor_name is None and any(
                k in c_low
                for k in (
                    "pvt",
                    "private",
                    "limited",
                    "ltd",
                    "llp",
                    "m/s",
                    "infra",
                    "builders",
                    "constructions",
                    "enterprises",
                    "solutions",
                    "consortium",
                    "jv",
                    "agency",
                    "associates",
                )
            ):
                if not any(gov in c_low for gov in ("ministry of", "authority of india", "department of")):
                    contractor_name = clean_canonical_name(cell)
                    continue
            if any(gov in c_low for gov in ("nhai", "railways", "ministry", "cpwd", "gem", "department of expenditure")):
                authority = cell[:190]
                continue
            if order_ref is None and re.search(r"[A-Z]{2,}[/-][A-Z0-9/-]{3,}", cell) and len(cell) <= 60:
                order_ref = cell.strip()
                continue
            if len(cell) >= 18 and (reason_text is None or len(cell) > len(reason_text)):
                reason_text = cell

        if not contractor_name:
            continue

        anchor = tr.find("a", href=True)
        href = str(anchor["href"]).strip() if anchor else ""
        resolved_url = (
            urljoin(fallback_url, href)
            if href and not href.lower().startswith("javascript") and href != "#"
            else fallback_url
        )

        reason_summary = scrub_text(reason_text or joined).cleaned_text[:500]
        reason_cat, severity = classify_debarment_reason(reason_summary)

        order_date = dates_found[0] if dates_found else None
        start_date = dates_found[0] if dates_found else None
        end_date = dates_found[-1] if len(dates_found) >= 2 else None
        if end_date is None and start_date is not None:
            dur_m = _DURATION_YEARS_RE.search(joined)
            if dur_m:
                yrs = int(dur_m.group(1))
                try:
                    end_date = date(start_date.year + yrs, start_date.month, start_date.day)
                except ValueError:
                    end_date = date(start_date.year + yrs, start_date.month, 28)

        is_active = True if (end_date is None or end_date >= today) else False
        ref_key = order_ref or f"DEB-{_short_hash(f'{authority}|{contractor_name}|{order_date or reason_summary[:60]}')}"
        if ref_key in seen:
            continue
        seen.add(ref_key)

        geo_res = extract_indian_state(joined)
        state = geo_res[0] if isinstance(geo_res, tuple) else geo_res
        reg_m = _CIN_OR_GSTIN_RE.search(joined)
        reg_id = reg_m.group(1) if reg_m else None
        pub_dt = (
            datetime(order_date.year, order_date.month, order_date.day, tzinfo=timezone.utc)
            if order_date
            else datetime.now(timezone.utc)
        )

        signals.append(
            RawSignalItem(
                external_id=ref_key[:160],
                title=f"Debarment Order ({authority}): {contractor_name} — {reason_cat.replace('_', ' ').title()}",
                summary=reason_summary,
                source_url=resolved_url,
                signal_type="DEBARMENT_ORDER",
                ministry_or_agency=authority,
                state=state,
                amount_inr=extract_inr_amount(joined),
                severity_or_tag="DEBARMENT_RED_FLAG" if is_active else "DEBARMENT_EXPIRED",
                published_at=pub_dt,
                metadata={
                    "portal": base_origin,
                    "feed": "html",
                    "data_provenance": PROVENANCE_OFFICIAL,
                    "order_ref_no": ref_key[:160],
                    "contractor_name": contractor_name,
                    "normalized_contractor_name": normalize_contractor_name(contractor_name),
                    "registration_id": reg_id,
                    "entity_type": detect_entity_type(contractor_name),
                    "issuing_authority": authority,
                    "reason_category": reason_cat,
                    "reason_summary": reason_summary,
                    "severity": severity,
                    "order_date": order_date.isoformat() if order_date else None,
                    "debarment_start_date": start_date.isoformat() if start_date else None,
                    "debarment_end_date": end_date.isoformat() if end_date else None,
                    "is_active": is_active,
                },
            )
        )
        if len(signals) >= max_items:
            break

    return signals


def _fallback_debarment_items() -> list[RawSignalItem]:
    """Offline development/testing sample debarment orders (strictly tagged SAMPLE, blocked in production)."""
    samples = [
        (
            "NHAI/DEB/2026/041",
            "Vindhya Highways Infrastructure Pvt. Ltd.",
            "U45201DL2014PTC268412",
            "National Highways Authority of India (NHAI)",
            "SAFETY_VIOLATION",
            "CRITICAL",
            "Debarred for 2 years across NHAI EPC bids following bridge pier distress and substandard concrete mix findings in Uttar Pradesh.",
            "2026-10-15",
            "2026-10-15",
            "2028-10-15",
            True,
            "Uttar Pradesh",
            "https://nhai.gov.in/",
        ),
        (
            "GEM/SUSP/2026/8812",
            "Apex Eastern Logistics & Supplies LLP",
            "GEM-SUP-2024-881",
            "Government e-Marketplace (GeM)",
            "FORGERY_FRAUD",
            "CRITICAL",
            "Suspended from GeM procurement portal for 3 years for submitting forged OEM authorization certificates.",
            "2026-09-01",
            "2026-09-01",
            "2029-09-01",
            True,
            "West Bengal",
            "https://gem.gov.in/",
        ),
        (
            "IR/VIG/BAN/2023/118",
            "Deccan Rail Systems Ltd.",
            "L29100MH2008PLC182341",
            "Ministry of Railways",
            "POOR_PERFORMANCE",
            "HIGH",
            "Historical 2-year debarment for delayed signalling commissioning in Maharashtra (ban period expired in 2025).",
            "2023-05-10",
            "2023-05-10",
            "2025-05-10",
            False,
            "Maharashtra",
            "https://indianrailways.gov.in/",
        ),
    ]
    out: list[RawSignalItem] = []
    for ref, cname, reg_id, auth, rcat, sev, rsum, odate, sdate, edate, active, state, url in samples:
        out.append(
            RawSignalItem(
                external_id=ref,
                title=f"Debarment Order ({auth}): {cname} — {rcat.replace('_', ' ').title()}",
                summary=rsum,
                source_url=url,
                signal_type="DEBARMENT_ORDER",
                ministry_or_agency=auth,
                state=state,
                amount_inr=None,
                severity_or_tag="DEBARMENT_RED_FLAG" if active else "DEBARMENT_EXPIRED",
                published_at=None,
                metadata={
                    "portal": url,
                    "fallback": True,
                    "is_sample": True,
                    "data_provenance": PROVENANCE_SAMPLE,
                    "order_ref_no": ref,
                    "contractor_name": cname,
                    "normalized_contractor_name": normalize_contractor_name(cname),
                    "registration_id": reg_id,
                    "entity_type": detect_entity_type(cname),
                    "issuing_authority": auth,
                    "reason_category": rcat,
                    "reason_summary": rsum,
                    "severity": sev,
                    "order_date": odate,
                    "debarment_start_date": sdate,
                    "debarment_end_date": edate,
                    "is_active": active,
                },
            )
        )
    return out


GEM_DEFAULTER_API_URL = "https://gem.gov.in/defaulter/get_seller_data"
GEM_DEFAULTER_REFERER = "https://gem.gov.in/incidentmanagement/sellers"


def parse_gem_defaulter_json_items(
    json_bytes: bytes,
    *,
    status_type: str = "Overall_GeMSuspension",
    max_items: int = 20,
    source_url: str = GEM_DEFAULTER_REFERER,
) -> list[RawSignalItem]:
    """Parse GeM Incident Management DataTables JSON (`aaData`) into `RawSignalItem` records.

    Live row shape from `POST https://gem.gov.in/defaulter/get_seller_data`:
      `[entity_name, seller_id, action_type]`
    e.g. `["A V VALVES LTD", "46E7190000852251", "Debarred for NUMALIGARH REFINERY Limited"]`
    or   `["3RD DIMENSION", "8ACK200001680242", "Overall GeM Suspension"]`.
    """
    import hashlib
    import json

    payload = json.loads(json_bytes.decode("utf-8", errors="ignore"))
    rows = payload.get("aaData") or []
    if not isinstance(rows, list):
        return []

    signals: list[RawSignalItem] = []
    seen_keys: set[tuple[str, str]] = set()
    tag_re = re.compile(r"<[^>]+>")
    debarred_for_re = re.compile(r"debarred\s+for\s+(.+)", re.IGNORECASE)

    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            continue
        raw_name = " ".join(tag_re.sub(" ", str(row[0] or "")).split())
        seller_id = " ".join(tag_re.sub(" ", str(row[1] or "")).split())
        action_text = " ".join(tag_re.sub(" ", str(row[2] or "")).split())
        if not raw_name or not seller_id:
            continue

        dedupe_key = (seller_id.upper(), action_text.lower())
        if dedupe_key in seen_keys:
            continue
        seen_keys.add(dedupe_key)

        contractor_name = clean_canonical_name(raw_name)
        m_auth = debarred_for_re.search(action_text)
        if m_auth:
            authority = m_auth.group(1).strip(" .,-")
            ref_prefix = "GEM/DEB"
            digest = hashlib.sha1(f"{seller_id}:{authority.lower()}".encode("utf-8")).hexdigest()[:6].upper()
            order_ref = f"{ref_prefix}/{seller_id}/{digest}"
            severity = "CRITICAL"
            reason_summary = f"Active buyer-specific debarment listed on GeM Incident Management: {action_text} (Seller ID: {seller_id})."
        else:
            authority = "Government e-Marketplace (GeM)"
            order_ref = f"GEM/SUSP/{seller_id}"
            severity = "HIGH"
            reason_summary = f"Active suspension listed on GeM Incident Management: {action_text or status_type.replace('_', ' ')} (Seller ID: {seller_id})."

        reason_cat = classify_debarment_reason(action_text or status_type)
        signals.append(
            RawSignalItem(
                external_id=order_ref[:160],
                title=f"Debarment Order ({authority}): {contractor_name} — {action_text or status_type.replace('_', ' ')}",
                summary=reason_summary,
                source_url=f"{source_url}/{status_type}" if status_type else source_url,
                signal_type="DEBARMENT_ORDER",
                ministry_or_agency=authority,
                state=(geo_res[0] if isinstance((geo_res := extract_indian_state(f"{contractor_name} {authority} {action_text}")), tuple) else geo_res),
                amount_inr=None,
                severity_or_tag="DEBARMENT_RED_FLAG",
                published_at=None,
                metadata={
                    "portal": "gem.gov.in",
                    "feed": "datatables_json",
                    "data_provenance": PROVENANCE_OFFICIAL,
                    "gem_status_type": status_type,
                    "order_ref_no": order_ref[:160],
                    "contractor_name": contractor_name,
                    "normalized_contractor_name": normalize_contractor_name(contractor_name),
                    "registration_id": seller_id,
                    "entity_type": detect_entity_type(contractor_name),
                    "issuing_authority": authority,
                    "reason_category": reason_cat,
                    "reason_summary": reason_summary,
                    "severity": severity,
                    "order_date": None,
                    "debarment_start_date": None,
                    "debarment_end_date": None,
                    "is_active": True,
                },
            )
        )
        if len(signals) >= max_items:
            break

    return signals


def scrape_debarment_watchlists_live(
    client: PoliteLiveScraper,
    max_items: int = 20,
) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    """Scrape live debarment / suspension lists from GeM Incident Management JSON API (with HTML fallback)."""
    collected: list[RawSignalItem] = []
    seen_ids: set[str] = set()
    last_status: int | None = None
    errors: list[str] = []

    def _append_unique(items: list[RawSignalItem]) -> None:
        for item in items:
            if item.external_id not in seen_ids:
                seen_ids.add(item.external_id)
                collected.append(item)

    # Primary: GeM Incident Management DataTables JSON endpoint
    if hasattr(client, "post_form"):
        buyer_quota = max(5, max_items // 2)
        fetch_len = str(min(100, max(20, max_items * 3)))
        gem_feeds = (
            ("Suspended", "Buyer_Specific_Debarment", buyer_quota),
            ("Suspended", "Overall_GeMSuspension", max_items),
        )
        for status, statustype, quota in gem_feeds:
            remaining = max_items - len(collected)
            if remaining <= 0:
                break
            resp = client.post_form(
                GEM_DEFAULTER_API_URL,
                data={
                    "draw": "1",
                    "start": "0",
                    "length": fetch_len,
                    "status": status,
                    "statustype": statustype,
                },
                headers={"Referer": GEM_DEFAULTER_REFERER},
            )
            last_status = resp.status_code
            if resp.ok and resp.body:
                try:
                    parsed = parse_gem_defaulter_json_items(
                        resp.body,
                        status_type=statustype,
                        max_items=min(quota, remaining),
                    )
                    _append_unique(parsed)
                except Exception as exc:
                    errors.append(f"gem.gov.in/{statustype}: {exc}")
            elif resp.error:
                errors.append(f"gem.gov.in/{statustype}: {resp.error}")

        if collected:
            return ("LIVE_HTTP", last_status, collected[:max_items], "; ".join(errors) if errors else None)

    # Secondary: HTML fallback targets
    targets = (
        ("https://eprocure.gov.in/epublish/app?page=FrontEndDebarmentList&service=page", "https://eprocure.gov.in", "Central Public Procurement Portal (CPPP)"),
        ("https://gem.gov.in/incidentmanagement/sellers", "https://gem.gov.in", "Government e-Marketplace (GeM)"),
        ("https://gem.gov.in/incidentmanagement/non-compliance-suspended-sellers", "https://gem.gov.in", "Government e-Marketplace (GeM)"),
    )
    for url, origin, auth in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                parsed = parse_debarment_html_items(
                    resp.body,
                    origin,
                    authority_hint=auth,
                    max_items=max(6, max_items - len(collected)),
                    page_url=resp.url,
                )
                _append_unique(parsed)
                if len(collected) >= max_items:
                    break
            except Exception as exc:
                errors.append(f"{origin}: {exc}")
        elif resp.error:
            errors.append(f"{origin}: {resp.error}")

    if collected:
        return ("LIVE_HTTP", last_status, collected[:max_items], "; ".join(errors) if errors else None)
    return ("FALLBACK_CACHE", last_status, _fallback_debarment_items(), "; ".join(errors) if errors else None)


# ---------------------------------------------------------------------------
# 3. Cross-Wiring Engine: Signals -> Contractors / Awards / Debarments / EntityLinks
# ---------------------------------------------------------------------------
def crosswire_contractors_from_signals(
    session: Any,
    signals: list[Any],
    raw_doc_id: uuid.UUID | None,
) -> dict[str, int]:
    """Upsert `Contractor`, `ContractAward`, `DebarmentOrder`, recompute risk scores, and create `entity_links`."""
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.db.models import (
        ContractAward,
        Contractor,
        DebarmentOrder,
        EntityLink,
        GeoRegion,
        ScrapedSignal,
        Tender,
    )
    from services.connectors.db_utils import get_or_create_department

    stats = {
        "contractors_upserted": 0,
        "awards_upserted": 0,
        "debarments_upserted": 0,
        "entity_links_created": 0,
        "red_flag_awards_detected": 0,
    }

    if not signals:
        return stats

    geo_lookup: dict[str, uuid.UUID] = {
        g.name.strip().lower(): g.region_id
        for g in session.execute(select(GeoRegion).where(GeoRegion.level == "STATE")).scalars().all()
    }
    cag_signals = list(
        session.execute(
            select(ScrapedSignal).where(ScrapedSignal.scraper_code == "cag_audit_reports")
        ).scalars().all()
    )
    touched_contractor_ids: set[uuid.UUID] = set()

    def _add_link(from_type: str, from_id: uuid.UUID, to_type: str, to_id: uuid.UUID, rel: str, conf: float = 0.92) -> None:
        res = session.execute(
            pg_insert(EntityLink)
            .values(
                link_id=uuid.uuid4(),
                from_type=from_type,
                from_id=from_id,
                to_type=to_type,
                to_id=to_id,
                relation_type=rel,
                confidence_score=conf,
            )
            .on_conflict_do_nothing(constraint="uq_entity_links_edge")
        )
        if res.rowcount:
            stats["entity_links_created"] += 1

    def _get_or_create_contractor(
        cname: str,
        *,
        reg_id: str | None,
        entity_type: str,
        state: str | None,
        sector: str | None,
        provenance: str,
    ) -> Contractor:
        norm = normalize_contractor_name(cname)
        existing = session.execute(
            select(Contractor).where(Contractor.normalized_name == norm)
        ).scalar_one_or_none()
        if existing is not None:
            if reg_id and not existing.registration_id:
                existing.registration_id = reg_id
            if state and not existing.headquarters_state:
                existing.headquarters_state = state
            if sector and not existing.primary_sector:
                existing.primary_sector = sector
            if provenance == PROVENANCE_OFFICIAL:
                existing.data_provenance = PROVENANCE_OFFICIAL
            return existing

        row = Contractor(
            contractor_id=uuid.uuid4(),
            canonical_name=clean_canonical_name(cname),
            normalized_name=norm,
            registration_id=reg_id,
            entity_type=entity_type,
            headquarters_state=state,
            primary_sector=sector,
            data_provenance=provenance,
            metadata_json={"risk_flags": []},
        )
        session.add(row)
        session.flush()
        stats["contractors_upserted"] += 1
        return row

    for sig in signals:
        meta = dict(getattr(sig, "raw_metadata_json", None) or {})
        cname = str(meta.get("contractor_name") or "").strip()
        if not cname:
            continue
        provenance = classify_signal_provenance(meta, external_id=getattr(sig, "external_id", None))
        contractor = _get_or_create_contractor(
            cname,
            reg_id=meta.get("registration_id"),
            entity_type=str(meta.get("entity_type") or detect_entity_type(cname)),
            state=getattr(sig, "state", None),
            sector=meta.get("sector"),
            provenance=provenance,
        )
        touched_contractor_ids.add(contractor.contractor_id)

        dept_id = getattr(sig, "department_id", None)
        if dept_id is None and getattr(sig, "ministry_or_agency", None):
            dept = get_or_create_department(
                session,
                name=sig.ministry_or_agency,
                ministry_or_state=sig.ministry_or_agency,
                level="CENTRAL",
            )
            dept_id = dept.department_id

        sig_id = getattr(sig, "signal_id", None)
        if sig_id:
            _add_link("CONTRACTOR", contractor.contractor_id, "SCRAPED_SIGNAL", sig_id, "LINKED_SIGNAL", 1.0)
        if getattr(sig, "state", None) and sig.state.strip().lower() in geo_lookup:
            _add_link("CONTRACTOR", contractor.contractor_id, "GEO_REGION", geo_lookup[sig.state.strip().lower()], "OPERATES_IN_REGION", 0.9)

        if sig.signal_type == "CONTRACT_AWARD":
            award_ref = str(meta.get("award_ref_no") or sig.external_id)[:160]
            tender_ref = str(meta.get("tender_ref_no") or "").strip() or None
            matched_tender = (
                session.execute(select(Tender).where(Tender.official_ref_no == tender_ref)).scalar_one_or_none()
                if tender_ref
                else None
            )
            existing_award = session.execute(
                select(ContractAward).where(ContractAward.award_ref_no == award_ref)
            ).scalar_one_or_none()
            if existing_award is None:
                award_row = ContractAward(
                    award_id=uuid.uuid4(),
                    award_ref_no=award_ref,
                    tender_ref_no=tender_ref,
                    tender_id=matched_tender.tender_id if matched_tender else None,
                    contractor_id=contractor.contractor_id,
                    department_id=dept_id,
                    ministry_or_agency=sig.ministry_or_agency,
                    title=str(meta.get("award_title") or sig.title),
                    sector=meta.get("sector") or _extract_sector_from_text(sig.title),
                    state=sig.state,
                    award_value_inr=sig.amount_inr,
                    bidder_count=meta.get("bidder_count"),
                    award_date=parse_indian_date_str(meta.get("award_date")),
                    completion_status="AWARDED",
                    portal_source=sig.scraper_code,
                    source_url=sig.source_url,
                    source_doc_id=raw_doc_id,
                    data_provenance=provenance,
                    metadata_json={"signal_id": str(sig_id) if sig_id else None},
                )
                session.add(award_row)
                session.flush()
                stats["awards_upserted"] += 1

            if matched_tender is not None:
                _add_link("CONTRACTOR", contractor.contractor_id, "TENDER", matched_tender.tender_id, "WON_TENDER", 1.0)
            if dept_id is not None:
                _add_link("CONTRACTOR", contractor.contractor_id, "DEPARTMENT", dept_id, "AWARDED_BY_DEPARTMENT", 0.95)

        elif sig.signal_type == "DEBARMENT_ORDER":
            order_ref = str(meta.get("order_ref_no") or sig.external_id)[:160]
            existing_deb = session.execute(
                select(DebarmentOrder).where(DebarmentOrder.order_ref_no == order_ref)
            ).scalar_one_or_none()
            if existing_deb is None:
                deb_row = DebarmentOrder(
                    debarment_id=uuid.uuid4(),
                    order_ref_no=order_ref,
                    contractor_id=contractor.contractor_id,
                    issuing_authority=str(meta.get("issuing_authority") or sig.ministry_or_agency or "CPPP"),
                    department_id=dept_id,
                    reason_category=str(meta.get("reason_category") or "OTHER"),
                    reason_summary=str(meta.get("reason_summary") or sig.summary or sig.title),
                    order_date=parse_indian_date_str(meta.get("order_date")),
                    debarment_start_date=parse_indian_date_str(meta.get("debarment_start_date")),
                    debarment_end_date=parse_indian_date_str(meta.get("debarment_end_date")),
                    is_active=bool(meta.get("is_active", True)),
                    severity=str(meta.get("severity") or "HIGH"),
                    state=sig.state,
                    portal_source=sig.scraper_code,
                    source_url=sig.source_url,
                    source_doc_id=raw_doc_id,
                    data_provenance=provenance,
                    metadata_json={"signal_id": str(sig_id) if sig_id else None},
                )
                session.add(deb_row)
                session.flush()
                stats["debarments_upserted"] += 1

            if dept_id is not None:
                _add_link("CONTRACTOR", contractor.contractor_id, "DEPARTMENT", dept_id, "DEBARRED_BY_DEPARTMENT", 1.0)

    # Recompute rollup metrics, CAG cross-links, and risk scores for all touched contractors
    for cid in touched_contractor_ids:
        contractor = session.get(Contractor, cid)
        if contractor is None:
            continue
        awards = list(session.execute(select(ContractAward).where(ContractAward.contractor_id == cid)).scalars().all())
        debarments = list(session.execute(select(DebarmentOrder).where(DebarmentOrder.contractor_id == cid)).scalars().all())

        active_debs = [d for d in debarments if d.is_active]
        hist_debs = [d for d in debarments if not d.is_active]
        total_val = sum((a.award_value_inr or Decimal("0") for a in awards), Decimal("0"))
        single_bids = sum(1 for a in awards if a.bidder_count == 1)
        single_bid_ratio = (single_bids / len(awards)) if awards else 0.0

        # Check if any contract was awarded during an active debarment window
        awarded_while_debarred = False
        for a in awards:
            if a.award_date is None:
                continue
            for d in debarments:
                s_d = d.debarment_start_date or d.order_date
                e_d = d.debarment_end_date
                if s_d and a.award_date >= s_d and (e_d is None or a.award_date <= e_d):
                    awarded_while_debarred = True
                    stats["red_flag_awards_detected"] += 1
                    break

        # Link CAG audit reports mentioning this contractor's normalized tokens
        cag_links = 0
        key_tokens = [tok for tok in contractor.normalized_name.split() if len(tok) >= 4][:2]
        if key_tokens:
            for csig in cag_signals:
                hay = f"{csig.title} {csig.summary or ''}".lower()
                if all(tok in hay for tok in key_tokens):
                    _add_link("CONTRACTOR", cid, "SCRAPED_SIGNAL", csig.signal_id, "LINKED_CAG_AUDIT", 0.85)
                    cag_links += 1

        score, level, flags = compute_contractor_risk(
            active_debarments=len(active_debs),
            historical_debarments=len(hist_debs),
            awarded_while_debarred=awarded_while_debarred,
            single_bid_ratio=single_bid_ratio,
            cag_audit_links=cag_links,
        )
        contractor.total_awards_count = len(awards)
        contractor.total_award_value_inr = total_val.quantize(Decimal("0.01"))
        contractor.active_debarments_count = len(active_debs)
        contractor.historical_debarments_count = len(hist_debs)
        contractor.is_debarred = len(active_debs) > 0
        contractor.risk_score = score
        contractor.risk_level = level
        contractor.metadata_json = {
            **(contractor.metadata_json or {}),
            "risk_flags": flags,
            "single_bidder_awards": single_bids,
            "cag_audit_links": cag_links,
            "awarded_while_debarred": awarded_while_debarred,
        }

    session.flush()
    return stats
