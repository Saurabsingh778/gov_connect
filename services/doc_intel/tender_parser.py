"""Structured Indian government tender & corrigendum field parser.

Normalizes Indian currency units (Crore, Lakh, Lac, Rs., INR, ₹), Indian date
formats (DD-MM-YYYY, DD-Mon-YYYY, ISO-8601) with IST (+05:30) timezone, and
corrigendum lineage into validated `ExtractedTender` Pydantic objects.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from services.doc_intel.pii_scrubber import scrub_text
from services.doc_intel.schemas import ExtractedTender, ProvenanceRef, TenderStatus

IST = timezone(timedelta(hours=5, minutes=30))

CURRENCY_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(crores?|crs?\.?|lakhs?|lacs?|thousands?|k)?\b",
    re.IGNORECASE,
)

UNIT_MULTIPLIERS: dict[str, Decimal] = {
    "crore": Decimal("10000000"),
    "crores": Decimal("10000000"),
    "cr": Decimal("10000000"),
    "crs": Decimal("10000000"),
    "lakh": Decimal("100000"),
    "lakhs": Decimal("100000"),
    "lac": Decimal("100000"),
    "lacs": Decimal("100000"),
    "thousand": Decimal("1000"),
    "thousands": Decimal("1000"),
    "k": Decimal("1000"),
}

DATE_FORMATS = (
    "%d-%b-%Y %I:%M %p",
    "%d-%b-%Y %H:%M",
    "%d-%b-%Y",
    "%d-%B-%Y %I:%M %p",
    "%d-%B-%Y %H:%M",
    "%d-%B-%Y",
    "%d %b %Y %I:%M %p",
    "%d %b %Y %H:%M",
    "%d %b %Y",
    "%d %B %Y",
    "%d-%m-%Y %I:%M %p",
    "%d-%m-%Y %H:%M",
    "%d-%m-%Y",
    "%d/%m/%Y %I:%M %p",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)

ROMAN_TO_INT = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}

REF_NO_PATTERNS = (
    re.compile(r"(?:tender\s*(?:ref(?:erence)?\.?\s*no\.?|id)|nit\s*no\.?|e-?tender\s*no\.?)\s*[:\-]\s*([A-Za-z0-9/_\-.]{4,120})", re.IGNORECASE),
    re.compile(r"\b(20\d{2}_[A-Z0-9]{2,20}_\d{4,10}_\d+)\b"),
)

EST_VALUE_PATTERNS = (
    re.compile(r"(?:estimated\s*(?:cost|value)|tender\s*value|put\s*to\s*tender)\s*(?:in\s*₹|in\s*rs\.?)?\s*[:\-]?\s*([^\n;]{3,60})", re.IGNORECASE),
)

EMD_PATTERNS = (
    re.compile(r"(?:emd\s*(?:amount|fee)?|earnest\s*money(?:\s*deposit)?)\s*(?:in\s*₹|in\s*rs\.?)?\s*[:\-]?\s*([^\n;]{3,60})", re.IGNORECASE),
)

BID_OPEN_PATTERNS = (
    re.compile(r"(?:bid\s*opening\s*date|publish(?:ed)?\s*date|document\s*download\s*start\s*date)\s*[:\-]?\s*([0-9A-Za-z:/\-\s]{8,30})", re.IGNORECASE),
)

BID_CLOSE_PATTERNS = (
    re.compile(r"(?:bid\s*(?:submission\s*)?(?:end|closing|close)\s*date|last\s*date\s*(?:of|for)\s*submission|revised\s*closing\s*date)\s*[:\-]?\s*([0-9A-Za-z:/\-\s]{8,30})", re.IGNORECASE),
)

DEPT_PATTERNS = (
    re.compile(r"(?:organi[sz]ation\s*chain|issuing\s*(?:department|authority)|department|ministry)\s*[:\-]\s*([^\n]{3,160})", re.IGNORECASE),
)

CORRIGENDUM_RE = re.compile(
    r"\b(?:corrigendum|addendum|amendment)\s*(?:no\.?\s*)?[-#:]?\s*(\d+|[IVX]{1,4})?\b",
    re.IGNORECASE,
)

PARENT_REF_RE = re.compile(
    r"(?:original\s*(?:tender|nit)\s*(?:ref\.?\s*no\.?|no\.?)|parent\s*ref(?:erence)?\s*no\.?)\s*[:\-]\s*([A-Za-z0-9/_\-.]{4,120})",
    re.IGNORECASE,
)


def parse_indian_currency_inr(text: str | None) -> Decimal | None:
    """Parse Indian currency expressions like '₹ 14.85 Crore', 'Rs. 50 Lakh', or '2,50,000' into INR Decimal."""
    if not text:
        return None
    cleaned = text.strip()
    if not cleaned or cleaned.lower() in {"na", "n/a", "nil", "none", "-", "0"}:
        return Decimal("0.00") if cleaned == "0" else None

    match = CURRENCY_RE.search(cleaned)
    if not match:
        return None

    num_str = match.group(1).replace(",", "")
    unit_raw = (match.group(2) or "").strip().rstrip(".").lower()

    try:
        base = Decimal(num_str)
    except InvalidOperation:
        return None

    multiplier = UNIT_MULTIPLIERS.get(unit_raw, Decimal("1"))
    return (base * multiplier).quantize(Decimal("0.01"))


def parse_indian_date(text: str | None) -> datetime | None:
    """Parse common Indian government portal date/timestamp strings into timezone-aware IST datetimes."""
    if not text:
        return None
    raw = " ".join(text.strip().split())
    if not raw or raw.lower() in {"na", "n/a", "-", "nil"}:
        return None

    # Strip trailing timezone words like IST
    cleaned = re.sub(r"\bIST\b", "", raw, flags=re.IGNORECASE).strip(" ,;-")

    # Try ISO-8601 first
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=IST)
    except ValueError:
        pass

    # Extract a candidate date substring if surrounded by trailing text
    date_candidate = re.match(
        r"^(\d{1,2}[-/\s](?:[A-Za-z]{3,9}|\d{1,2})[-/\s]\d{4}(?:\s+\d{1,2}:\d{2}(?:\s*[APMapm]{2})?)?|\d{4}-\d{2}-\d{2}(?:\s+\d{2}:\d{2}(?::\d{2})?)?)",
        cleaned,
    )
    candidate = date_candidate.group(1).strip() if date_candidate else cleaned

    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(candidate, fmt)
            return dt.replace(tzinfo=IST)
        except ValueError:
            continue
    return None


def detect_corrigendum(title: str, text: str = "") -> tuple[bool, int, str | None]:
    """Detect whether a notice is a corrigendum, its version number, and optional parent NIT ref."""
    combined = f"{title}\n{text}"
    m = CORRIGENDUM_RE.search(combined)
    if not m:
        return False, 1, None

    corr_num = 1
    token = (m.group(1) or "").strip().upper()
    if token.isdigit():
        corr_num = max(1, int(token))
    elif token in ROMAN_TO_INT:
        corr_num = ROMAN_TO_INT[token]

    # Version 1 is original notice; Corrigendum 1 -> version 2, Corrigendum 2 -> version 3
    version_num = corr_num + 1

    parent_match = PARENT_REF_RE.search(combined)
    parent_ref = parent_match.group(1).strip() if parent_match else None
    return True, version_num, parent_ref


def _first_match(patterns: tuple[re.Pattern[str], ...], text: str) -> str | None:
    for pat in patterns:
        m = pat.search(text)
        if m:
            return m.group(1).strip()
    return None


def extract_tender_fields(
    text: str,
    source_code: str,
    source_url: str,
    raw_doc_sha256: str,
    fallback_title: str | None = None,
    fallback_ref_no: str | None = None,
    fallback_department: str | None = None,
    state: str | None = None,
    district: str | None = None,
    page_number: int | None = 1,
    captured_at: datetime | None = None,
) -> ExtractedTender:
    """Extract and validate a canonical `ExtractedTender` from notice text with DPDP scrubbing."""
    clean_text = scrub_text(text).cleaned_text

    ref_no = _first_match(REF_NO_PATTERNS, clean_text) or fallback_ref_no
    if not ref_no:
        ref_no = f"AUTO-{raw_doc_sha256[:12].upper()}"

    lines = [ln.strip() for ln in clean_text.splitlines() if len(ln.strip()) >= 8]
    title = fallback_title or (lines[0] if lines else f"Government Tender {ref_no}")
    title = scrub_text(title).cleaned_text[:500]

    dept = _first_match(DEPT_PATTERNS, clean_text) or fallback_department or "Government of India"
    dept = scrub_text(dept).cleaned_text[:255]

    est_raw = _first_match(EST_VALUE_PATTERNS, clean_text)
    emd_raw = _first_match(EMD_PATTERNS, clean_text)
    open_raw = _first_match(BID_OPEN_PATTERNS, clean_text)
    close_raw = _first_match(BID_CLOSE_PATTERNS, clean_text)

    est_val = parse_indian_currency_inr(est_raw)
    emd_val = parse_indian_currency_inr(emd_raw)
    open_dt = parse_indian_date(open_raw)
    close_dt = parse_indian_date(close_raw)

    # Guard against noisy date parse inversions
    if open_dt and close_dt and close_dt < open_dt:
        open_dt = None

    is_corr, version_num, parent_ref = detect_corrigendum(title, clean_text)
    status = TenderStatus.EXTENDED if is_corr else TenderStatus.OPEN

    return ExtractedTender(
        official_ref_no=ref_no[:160],
        title=title if len(title) >= 5 else f"Tender {ref_no}",
        department_name=dept if len(dept) >= 2 else "Government of India",
        state=state,
        district=district,
        estimated_value_inr=est_val,
        emd_amount_inr=emd_val,
        bid_open_date=open_dt,
        bid_close_date=close_dt,
        status=status,
        version_num=version_num,
        is_corrigendum=is_corr,
        parent_ref_no=parent_ref,
        provenance=ProvenanceRef(
            source_code=source_code,
            source_url=source_url,
            raw_doc_sha256=raw_doc_sha256,
            page_number=page_number,
            captured_at=captured_at or datetime.now(timezone.utc),
        ),
    )
