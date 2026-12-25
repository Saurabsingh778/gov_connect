"""Phase 10.4 Live RBI Weekly SDL & G-Sec Borrowing Yields Scraper & Cross-Wiring Engine.

Scrapes Reserve Bank of India (rbi.org.in) weekly State Government Securities (SGS / SDL)
and Government of India Dated Securities (G-Sec) Full Auction Result press releases,
extracts state-by-state cut-off yields, weighted average yields, notified/accepted amounts,
bid-cover ratios, and computes basis-point (bps) spreads over the 10-year G-Sec benchmark.

Cross-wires live OFFICIAL auction rows into:
  - `sovereign_yield_auctions`
  - `public_debt_instruments` (upgrading live borrowing yields & maturities)
  - `entity_links` (SCRAPED_SIGNAL / SOVEREIGN_YIELD_AUCTION -> GEO_REGION, PUBLIC_DEBT_INSTRUMENT, STATE_FISCAL_TRANSFER)
"""

from __future__ import annotations

import hashlib
import re
import urllib.parse
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from html import unescape
from typing import Any

from services.connectors.provenance import (
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
)
from services.scrapers.engine import (
    PoliteLiveScraper,
    RawSignalItem,
    parse_rss_feed,
)

CRORE = Decimal("10000000")
DEFAULT_10Y_GSEC_BENCHMARK_PCT = 6.95

RBI_DEBT_MANAGER_INDEX_URLS: tuple[str, ...] = (
    "https://www.rbi.org.in/scripts/FS_PressRelease.aspx?fn=2757",
    "https://m.rbi.org.in/scripts/FS_PressRelease.aspx?fn=2757",
)
RBI_RSS_URLS: tuple[str, ...] = (
    "https://www.rbi.org.in/pressreleases_rss.xml",
    "https://rbi.org.in/pressreleases_rss.xml",
)
RBI_PRESS_INDEX_URL = "https://www.rbi.org.in/scripts/FS_PressRelease.aspx?fn=2757"
RBI_GENERIC_PRESS_INDEX_URL = "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx"

# RBI press release tables often squish or abbreviate Indian state names.
RBI_STATE_NORMALIZATION: dict[str, str] = {
    "ANDHRA": "Andhra Pradesh",
    "ANDHRA PRADESH": "Andhra Pradesh",
    "ANDHRAPRADESH": "Andhra Pradesh",
    "ARUNACHAL": "Arunachal Pradesh",
    "ARUNACHAL PR": "Arunachal Pradesh",
    "ARUNACHAL PRADESH": "Arunachal Pradesh",
    "ARUNACHALPRADESH": "Arunachal Pradesh",
    "ASSAM": "Assam",
    "BIHAR": "Bihar",
    "CHHATTISGARH": "Chhattisgarh",
    "CHATTISGARH": "Chhattisgarh",
    "DELHI": "Delhi",
    "NCT OF DELHI": "Delhi",
    "GOA": "Goa",
    "GUJARAT": "Gujarat",
    "HARYANA": "Haryana",
    "HIMACHAL": "Himachal Pradesh",
    "HIMACHAL PR": "Himachal Pradesh",
    "HIMACHAL PRADESH": "Himachal Pradesh",
    "HIMACHALPRADESH": "Himachal Pradesh",
    "JAMMU AND KASHMIR": "Jammu and Kashmir",
    "JAMMU & KASHMIR": "Jammu and Kashmir",
    "JAMMU KASHMIR": "Jammu and Kashmir",
    "J & K": "Jammu and Kashmir",
    "JHARKHAND": "Jharkhand",
    "KARNATAKA": "Karnataka",
    "KERALA": "Kerala",
    "MADHYA PRADESH": "Madhya Pradesh",
    "MADHYAPRADESH": "Madhya Pradesh",
    "MADHYA PR": "Madhya Pradesh",
    "MAHARASHTRA": "Maharashtra",
    "MANIPUR": "Manipur",
    "MEGHALAYA": "Meghalaya",
    "MIZORAM": "Mizoram",
    "NAGALAND": "Nagaland",
    "ODISHA": "Odisha",
    "ORISSA": "Odisha",
    "PUDUCHERRY": "Puducherry",
    "PONDICHERRY": "Puducherry",
    "PUNJAB": "Punjab",
    "RAJASTHAN": "Rajasthan",
    "SIKKIM": "Sikkim",
    "TAMIL NADU": "Tamil Nadu",
    "TAMILNADU": "Tamil Nadu",
    "TELANGANA": "Telangana",
    "TRIPURA": "Tripura",
    "UTTAR PRADESH": "Uttar Pradesh",
    "UTTARPRADESH": "Uttar Pradesh",
    "UTTARAKHAND": "Uttarakhand",
    "UTTARANCHAL": "Uttarakhand",
    "WEST BENGAL": "West Bengal",
    "WESTBENGAL": "West Bengal",
}

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_SGS_HEADER_RE = re.compile(
    r"^(?:(?:\d+\.\d+\s*%\s*)?)([A-Z][A-Z\s&\.]{2,35}?)\s+(?:SGS|SDL)\s+(\d{4})\*?$",
    re.IGNORECASE,
)
_GSEC_HEADER_RE = re.compile(
    r"^(?:(?:NEW\s+)?(?:\d+\.\d+\s*%\s*)?(?:GOI\s+)?(?:GS|FRB|SGRB|GOVERNMENT\s+STOCK)\s*,?\s*(\d{4}))\*?$",
    re.IGNORECASE,
)
_TENOR_YEARS_RE = re.compile(r"(\d{1,2})\s*-?\s*years?", re.IGNORECASE)
_MATURITY_YEAR_RE = re.compile(r"\b(20[2-7]\d)\b")
_RBI_PR_LINK_RE = re.compile(
    r'<a\b[^>]*href=["\']([^"\']*(?:FS_PressRelease|BS_PressReleaseDisplay)\.aspx\?[^"\']*prid=\d+[^"\']*)["\'][^>]*>(.*?)</a>',
    flags=re.IGNORECASE | re.DOTALL,
)
_PRID_RE = re.compile(r"prid=(\d+)", flags=re.IGNORECASE)


@dataclass
class ParsedYieldAuctionRow:
    auction_ref_no: str
    instrument_category: str  # SDL, GSEC, TBILL
    security_name: str
    state: str | None
    fiscal_year: str
    auction_date: date | None
    maturity_year: int | None
    tenor_years: int | None
    is_reissue: bool
    notified_amount_cr: Decimal | None
    accepted_amount_cr: Decimal | None
    competitive_bids_received_cr: Decimal | None
    cut_off_yield_pct: float | None
    weighted_avg_yield_pct: float | None
    cut_off_price_inr: float | None
    benchmark_gsec_10y_yield_pct: float | None = None
    spread_over_gsec_bps: float | None = None
    bid_cover_ratio: float | None = None
    source_url: str = RBI_PRESS_INDEX_URL
    data_provenance: str = PROVENANCE_OFFICIAL


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12].upper()


def _clean_cell(raw_html: str) -> str:
    text = unescape(_TAG_RE.sub(" ", raw_html))
    return _WS_RE.sub(" ", text).strip()


def _extract_table_grids(html: str) -> list[list[list[str]]]:
    """Extract per-table row/cell grids using BeautifulSoup so nested ASP.NET layout tables never corrupt inner tables."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    grids: list[list[list[str]]] = []
    for table in soup.find_all("table"):
        grid: list[list[str]] = []
        for tr in table.find_all("tr"):
            if tr.find_parent("table") is not table:
                continue
            cells = [
                _WS_RE.sub(" ", c.get_text(" ", strip=True)).strip()
                for c in tr.find_all(["th", "td"], recursive=False)
            ]
            if cells and any(cells):
                grid.append(cells)
        if grid:
            grids.append(grid)
    return grids


def _parse_float(val: str | None) -> float | None:
    if not val:
        return None
    cleaned = val.replace(",", "").replace("%", "").replace("₹", "").strip()
    if cleaned in ("", "-", "--", "NA", "N/A", "NIL", "Nil"):
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _parse_decimal(val: str | None) -> Decimal | None:
    f = _parse_float(val)
    if f is None:
        return None
    return Decimal(f"{f:.4f}").normalize()


def _parse_price_and_yield_cell(val: str | None) -> tuple[float | None, float | None]:
    """Parse combined RBI 'Cut off Price (₹)/ Yield (%)' cells like '97.77/7.9996', '97.59/7.1378%', '8.05', or '-'."""
    if not val:
        return (None, None)
    cleaned = val.strip()
    if cleaned in ("", "-", "--", "NA", "N/A", "NIL", "Nil"):
        return (None, None)
    if "/" in cleaned:
        parts = [p.strip() for p in cleaned.split("/") if p.strip()]
        if len(parts) >= 2:
            price = _parse_float(parts[0])
            yld = _parse_float(parts[1])
            return (price, yld)
    single = _parse_float(cleaned)
    if single is None:
        return (None, None)
    # Sovereign bond yields in India are < 25%; clean prices are near par (~50-150)
    if 0.0 < single < 25.0:
        return (None, single)
    return (single, None)


def normalize_rbi_state_name(raw_state: str | None) -> str | None:
    if not raw_state:
        return None
    cleaned = _WS_RE.sub(" ", re.sub(r"[^A-Za-z&\s]", " ", raw_state)).strip().upper()
    if not cleaned:
        return None
    if cleaned in RBI_STATE_NORMALIZATION:
        return RBI_STATE_NORMALIZATION[cleaned]
    compact = cleaned.replace(" ", "")
    if compact in RBI_STATE_NORMALIZATION:
        return RBI_STATE_NORMALIZATION[compact]
    for key, canonical in RBI_STATE_NORMALIZATION.items():
        if key == cleaned or key.replace(" ", "") == compact:
            return canonical
    return cleaned.title()


def derive_indian_fiscal_year(d: date | None) -> str:
    ref = d or datetime.now(timezone.utc).date()
    start_year = ref.year if ref.month >= 4 else ref.year - 1
    end_short = str((start_year + 1) % 100).zfill(2)
    return f"FY{start_year}-{end_short}"


def parse_rbi_date(text: str) -> date | None:
    """Extract auction/release date from RBI press release header or body."""
    patterns = (
        r"held\s+on\s+([A-Za-z]+\s+\d{1,2},?\s+\d{4})",
        r"held\s+on\s+(\d{1,2}\s+[A-Za-z]+,?\s+\d{4})",
        r"Date\s*:\s*([A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})",
        r"Date\s*:\s*(\d{1,2}[-/][A-Za-z]{3}[-/]\d{4})",
    )
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if not m:
            continue
        candidate = m.group(1).replace(",", "").strip()
        for fmt in ("%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y", "%d-%b-%Y", "%d/%b/%Y"):
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    return None


def _is_auction_press_release_title(title: str) -> bool:
    low = title.lower()
    if any(
        k in low
        for k in (
            "state government securities - full auction result",
            "state government securities - auction result",
            "result of yield/price based auction of state government securities",
            "auction of state government securities",
            "dated securities - full auction result",
            "government stock - full auction result",
            "government stock - auction results",
            "government stock",
            "auction of government of india dated securities",
            "result of auction",
            "treasury bills",
        )
    ):
        if "switch" in low or "buyback" in low or "underwriting" in low:
            return False
        # Prefer results & auctions, skip indicative calendars
        return "calendar" not in low or "result" in low
    return False


def _detect_security_header(cell: str) -> tuple[str, str | None, int | None] | None:
    """Detect if a table cell is an RBI SGS/SDL or G-Sec security column header.

    Returns `(instrument_category, state_or_none, maturity_year_or_none)` or None.
    """
    clean = cell.strip().rstrip(".")
    if not clean or len(clean) > 80:
        return None
    sgs_m = _SGS_HEADER_RE.match(clean)
    if sgs_m:
        state_norm = normalize_rbi_state_name(sgs_m.group(1))
        mat_year = int(sgs_m.group(2))
        return ("SDL", state_norm, mat_year)
    gsec_m = _GSEC_HEADER_RE.match(clean)
    if gsec_m:
        return ("GSEC", None, int(gsec_m.group(1)))
    if re.search(r"\b(?:91|182|364)\s*-?\s*day\s+t-?bill", clean, flags=re.IGNORECASE):
        return ("TBILL", None, None)
    return None


def parse_rbi_full_auction_html(
    html_bytes: bytes,
    source_url: str,
    *,
    default_date: date | None = None,
) -> list[ParsedYieldAuctionRow]:
    """Parse RBI's transposed multi-block 'Full Auction Result' HTML tables (SGS/SDL & G-Sec)."""
    html = html_bytes.decode("utf-8", errors="ignore")
    plain_text = _clean_cell(html)
    auction_dt = parse_rbi_date(plain_text) or default_date
    fy = derive_indian_fiscal_year(auction_dt)

    # Extract per-table grids cleanly (nested ASP.NET layout tables cannot corrupt inner auction tables)
    table_grids = _extract_table_grids(html)
    grid: list[list[str]] = [row for tbl in table_grids for row in tbl]

    parsed: list[ParsedYieldAuctionRow] = []
    active_block: list[dict[str, Any]] = []
    current_section = ""

    def _flush_block() -> None:
        nonlocal active_block
        for entry in active_block:
            sec_name = entry["security_name"]
            cat = entry["instrument_category"]
            state = entry["state"]
            mat_year = entry["maturity_year"]
            tenor = entry.get("tenor_years")
            if tenor is None and mat_year and auction_dt:
                diff = mat_year - auction_dt.year
                if 1 <= diff <= 50:
                    tenor = diff
            notified = entry.get("notified_cr")
            comp_acc = entry.get("comp_accepted_cr")
            noncomp_acc = entry.get("noncomp_accepted_cr")
            total_acc = entry.get("total_accepted_cr")
            accepted: Decimal | None = None
            if comp_acc is not None or noncomp_acc is not None:
                accepted = (comp_acc or Decimal("0")) + (noncomp_acc or Decimal("0"))
            elif total_acc is not None:
                accepted = total_acc
            elif entry.get("cut_off_yield_pct") is not None and notified is not None:
                accepted = notified

            comp_recv = entry.get("comp_received_cr")
            bid_cover: float | None = None
            if comp_recv is not None and notified is not None and notified > 0:
                bid_cover = round(float(comp_recv / notified), 2)

            # Skip rows that have neither notified amount nor yield (malformed/empty headers)
            if notified is None and entry.get("cut_off_yield_pct") is None:
                continue

            dt_slug = auction_dt.isoformat() if auction_dt else fy
            sec_slug = re.sub(r"[^A-Z0-9]+", "-", sec_name.upper()).strip("-")[:50]
            ref_no = f"RBI-{cat}-{dt_slug}-{sec_slug}"

            parsed.append(
                ParsedYieldAuctionRow(
                    auction_ref_no=ref_no[:155],
                    instrument_category=cat,
                    security_name=sec_name.rstrip("*").strip(),
                    state=state,
                    fiscal_year=fy,
                    auction_date=auction_dt,
                    maturity_year=mat_year,
                    tenor_years=tenor,
                    is_reissue=bool(entry.get("is_reissue", False)),
                    notified_amount_cr=notified,
                    accepted_amount_cr=accepted,
                    competitive_bids_received_cr=comp_recv,
                    cut_off_yield_pct=entry.get("cut_off_yield_pct"),
                    weighted_avg_yield_pct=entry.get("weighted_avg_yield_pct"),
                    cut_off_price_inr=entry.get("cut_off_price_inr"),
                    bid_cover_ratio=bid_cover,
                    source_url=source_url,
                    data_provenance=PROVENANCE_OFFICIAL,
                )
            )
        active_block = []

    for row in grid:
        # Check if this row defines a new horizontal block of security headers
        detected_cols: list[tuple[int, str, str, str | None, int | None]] = []
        for idx, cell in enumerate(row):
            det = _detect_security_header(cell)
            if det:
                detected_cols.append((idx, cell.strip().rstrip("."), det[0], det[1], det[2]))

        if detected_cols:
            _flush_block()
            active_block = [
                {
                    "col_idx": idx,
                    "security_name": name,
                    "instrument_category": cat,
                    "state": st,
                    "maturity_year": my,
                }
                for idx, name, cat, st, my in detected_cols
            ]
            current_section = ""
            continue

        if not active_block:
            continue

        # Align values for each security in active_block; take all cells to the left as the row label
        # so multi-column labels (e.g. "I." | "Notified Amount") work even when header used colspan.
        n_sec = len(active_block)
        if len(row) < n_sec + 1:
            # Handle section header rows (e.g. "Competitive Bids Received" spanning across columns)
            section_txt = " ".join(c for c in row if c).strip().lower()
            if "competitive bids received" in section_txt and "non-competitive" not in section_txt:
                current_section = "COMP_RECEIVED"
            elif "non-competitive bids received" in section_txt:
                current_section = "NONCOMP_RECEIVED"
            elif "competitive bids accepted" in section_txt and "non-competitive" not in section_txt:
                current_section = "COMP_ACCEPTED"
            elif "non-competitive bids accepted" in section_txt:
                current_section = "NONCOMP_ACCEPTED"
            elif "partial allotment" in section_txt:
                current_section = "PARTIAL"
            continue

        label_cells = row[:-n_sec]
        label = " ".join(c for c in label_cells if c).strip()
        label_low = label.lower()

        if "competitive bids received" in label_low and "non-competitive" not in label_low:
            current_section = "COMP_RECEIVED"
        elif "non-competitive bids received" in label_low:
            current_section = "NONCOMP_RECEIVED"
        elif "competitive bids accepted" in label_low and "non-competitive" not in label_low:
            current_section = "COMP_ACCEPTED"
        elif "non-competitive bids accepted" in label_low:
            current_section = "NONCOMP_ACCEPTED"
        elif "partial allotment" in label_low:
            current_section = "PARTIAL"

        values = row[-n_sec:]

        for entry, val in zip(active_block, values, strict=False):
            if "notified amount" in label_low:
                entry["notified_cr"] = _parse_decimal(val)
            elif "tenor" in label_low:
                if "re-issue" in val.lower() or "reissue" in val.lower():
                    entry["is_reissue"] = True
                tm = _TENOR_YEARS_RE.search(val)
                if tm:
                    entry["tenor_years"] = int(tm.group(1))
                elif entry.get("maturity_year") and auction_dt:
                    diff = int(entry["maturity_year"]) - auction_dt.year
                    if 1 <= diff <= 50:
                        entry["tenor_years"] = diff
            elif ("cut-off price" in label_low or "cut off price" in label_low) and (
                "yield" in label_low or "/" in val
            ):
                price_val, yield_val = _parse_price_and_yield_cell(val)
                if price_val is not None:
                    entry["cut_off_price_inr"] = price_val
                if yield_val is not None:
                    entry["cut_off_yield_pct"] = yield_val
            elif "cut-off yield" in label_low or "cut off yield" in label_low or "implicit yield" in label_low:
                price_val, yield_val = _parse_price_and_yield_cell(val)
                if price_val is not None and entry.get("cut_off_price_inr") is None:
                    entry["cut_off_price_inr"] = price_val
                if yield_val is not None:
                    entry["cut_off_yield_pct"] = yield_val
            elif "weighted average yield" in label_low:
                entry["weighted_avg_yield_pct"] = _parse_float(val)
            elif "cut-off price" in label_low or "cut off price" in label_low:
                entry["cut_off_price_inr"] = _parse_float(val)
            elif "amount accepted" in label_low:
                entry["total_accepted_cr"] = _parse_decimal(val)
            elif "(ii)" in label_low or "amount" in label_low:
                if current_section == "COMP_RECEIVED":
                    entry["comp_received_cr"] = _parse_decimal(val)
                elif current_section == "COMP_ACCEPTED":
                    entry["comp_accepted_cr"] = _parse_decimal(val)
                elif current_section == "NONCOMP_ACCEPTED":
                    entry["noncomp_accepted_cr"] = _parse_decimal(val)

    _flush_block()

    # Fallback 1: RBI 'Result of Yield/Price Based Auction of State Government Securities' 6-column table
    if not parsed:
        parsed = parse_rbi_sdl_yield_price_result_html(html_bytes, source_url, default_date=auction_dt)

    # Fallback 2: row-wise G-Sec / SDL summary tables
    if not parsed:
        parsed = parse_rbi_auction_summary_html(html_bytes, source_url, default_date=auction_dt)

    return parsed


def parse_rbi_sdl_yield_price_result_html(
    html_bytes: bytes,
    source_url: str,
    *,
    default_date: date | None = None,
) -> list[ParsedYieldAuctionRow]:
    """Parse RBI's 6-column 'Result of Yield/Price Based Auction of State Government Securities' table.

    Handles multi-tranche continuation rows (blank Sr. No / State/UT inheriting the previous state),
    footnote markers (*, #, $, @) on state names, combined 'price/yield' cells (e.g. '97.77/7.9996'),
    yield-only cells (e.g. '8.05'), rejected tranches ('-'), and Re-issue vs numeric tenor cells.
    """
    html = html_bytes.decode("utf-8", errors="ignore")
    plain_text = _clean_cell(html)
    auction_dt = parse_rbi_date(plain_text) or default_date
    fy = derive_indian_fiscal_year(auction_dt)

    table_grids = _extract_table_grids(html)
    all_grid_rows = [row for tbl in table_grids for row in tbl]
    header_map: dict[str, int] = {}
    results: list[ParsedYieldAuctionRow] = []
    last_state: str | None = None
    seen_refs: dict[str, int] = {}

    for cells in all_grid_rows:
        if len(cells) < 4:
            continue
        low_cells = [c.lower() for c in cells]

        # Detect the 6-column SDL Yield/Price header row
        if any("state" in c for c in low_cells) and any("tenor" in c for c in low_cells) and any(
            "yield" in c or "cut off" in c or "cut-off" in c for c in low_cells
        ):
            header_map = {}
            for idx, c in enumerate(low_cells):
                if "state" in c:
                    header_map["state"] = idx
                elif "raised" in c or "notified" in c:
                    header_map["notified"] = idx
                elif "accepted" in c:
                    header_map["accepted"] = idx
                elif "yield" in c or "cut off" in c or "cut-off" in c:
                    header_map["price_yield"] = idx
                elif "tenor" in c:
                    header_map["tenor"] = idx
            last_state = None
            continue

        if not header_map or "state" not in header_map or "tenor" not in header_map:
            continue

        # Handle continuation rows where rowspan on Sr. No / State/UT may shift cell indices
        expected_cols = max(header_map.values()) + 1
        if len(cells) < expected_cols:
            pad = expected_cols - len(cells)
            cells = [""] * pad + cells

        raw_state = cells[header_map["state"]].strip()
        first_non_empty = next((c for c in cells if c), "")
        if raw_state.lower().startswith("total") or first_non_empty.lower().startswith("total"):
            break
        if first_non_empty.startswith(("*", "#", "$", "@")) and len(first_non_empty) > 25:
            break

        if raw_state:
            cleaned_state = re.sub(r"[*#$@^†‡]+", "", raw_state).strip()
            state_norm = normalize_rbi_state_name(cleaned_state)
            if state_norm:
                last_state = state_norm
        state = last_state
        if not state:
            continue

        notified = (
            _parse_decimal(cells[header_map["notified"]])
            if "notified" in header_map and header_map["notified"] < len(cells)
            else None
        )
        accepted = (
            _parse_decimal(cells[header_map["accepted"]])
            if "accepted" in header_map and header_map["accepted"] < len(cells)
            else None
        )
        price_val, yield_val = (
            _parse_price_and_yield_cell(cells[header_map["price_yield"]])
            if "price_yield" in header_map and header_map["price_yield"] < len(cells)
            else (None, None)
        )
        tenor_cell = cells[header_map["tenor"]].strip() if header_map["tenor"] < len(cells) else ""

        if notified is None and accepted is None and yield_val is None:
            continue

        is_reissue = "re-issue" in tenor_cell.lower() or "reissue" in tenor_cell.lower()
        mat_year: int | None = None
        tenor_years: int | None = None

        ym = _MATURITY_YEAR_RE.search(tenor_cell)
        if ym:
            mat_year = int(ym.group(1))
            if auction_dt and 1 <= (mat_year - auction_dt.year) <= 50:
                tenor_years = mat_year - auction_dt.year
        else:
            tm = _TENOR_YEARS_RE.search(tenor_cell) or re.fullmatch(r"0?(\d{1,2})", tenor_cell)
            if tm:
                tenor_years = int(tm.group(1))
                if auction_dt and 1 <= tenor_years <= 50:
                    mat_year = auction_dt.year + tenor_years

        sec_name = (
            f"{state.upper()} SGS {mat_year}"
            if mat_year
            else (f"{state.upper()} SGS {tenor_years}Y" if tenor_years else f"{state.upper()} SGS")
        )
        dt_slug = auction_dt.isoformat() if auction_dt else fy
        sec_slug = re.sub(r"[^A-Z0-9]+", "-", sec_name.upper()).strip("-")[:50]
        base_ref = f"RBI-SDL-{dt_slug}-{sec_slug}"
        seen_refs[base_ref] = seen_refs.get(base_ref, 0) + 1
        ref_no = base_ref if seen_refs[base_ref] == 1 else f"{base_ref}-T{seen_refs[base_ref]}"

        results.append(
            ParsedYieldAuctionRow(
                auction_ref_no=ref_no[:155],
                instrument_category="SDL",
                security_name=sec_name,
                state=state,
                fiscal_year=fy,
                auction_date=auction_dt,
                maturity_year=mat_year,
                tenor_years=tenor_years,
                is_reissue=is_reissue,
                notified_amount_cr=notified,
                accepted_amount_cr=accepted,
                competitive_bids_received_cr=None,
                cut_off_yield_pct=yield_val,
                weighted_avg_yield_pct=None,
                cut_off_price_inr=price_val,
                bid_cover_ratio=None,
                source_url=source_url,
                data_provenance=PROVENANCE_OFFICIAL,
            )
        )
    return results


def parse_rbi_auction_summary_html(
    html_bytes: bytes,
    source_url: str,
    *,
    default_date: date | None = None,
) -> list[ParsedYieldAuctionRow]:
    """Parse row-wise RBI G-Sec / SDL summary tables (Sr No | Security | Maturity | Notified Amount | Cut-off Yield)."""
    html = html_bytes.decode("utf-8", errors="ignore")
    plain_text = _clean_cell(html)
    auction_dt = parse_rbi_date(plain_text) or default_date
    fy = derive_indian_fiscal_year(auction_dt)

    table_grids = _extract_table_grids(html)
    all_grid_rows = [row for tbl in table_grids for row in tbl]
    header_map: dict[str, int] = {}
    results: list[ParsedYieldAuctionRow] = []

    for cells in all_grid_rows:
        if len(cells) < 3:
            continue
        low_cells = [c.lower() for c in cells]
        if any("security" in c or "state" in c for c in low_cells) and any(
            "notified" in c or "yield" in c or "amount" in c for c in low_cells
        ):
            header_map = {}
            for idx, c in enumerate(low_cells):
                if "security" in c or "nomenclature" in c:
                    header_map["security"] = idx
                elif "state" in c and "security" not in header_map:
                    header_map["state"] = idx
                elif "notified" in c:
                    header_map["notified"] = idx
                elif "accepted" in c:
                    header_map["accepted"] = idx
                elif "cut-off yield" in c or "cut off yield" in c or "yield" in c:
                    header_map["yield"] = idx
                elif "repayment" in c or "maturity" in c:
                    header_map["maturity"] = idx
            continue

        if not header_map:
            continue
        sec_idx = header_map.get("security", header_map.get("state"))
        if sec_idx is None or sec_idx >= len(cells):
            continue
        sec_name = cells[sec_idx].strip()
        if not sec_name or sec_name.lower() in ("total", "grand total"):
            continue

        det = _detect_security_header(sec_name)
        if det is None:
            if "gs" in sec_name.lower() or "sgrb" in sec_name.lower():
                ym = _MATURITY_YEAR_RE.search(sec_name)
                det = ("GSEC", None, int(ym.group(1)) if ym else None)
            elif "sgs" in sec_name.lower() or "sdl" in sec_name.lower():
                ym = _MATURITY_YEAR_RE.search(sec_name)
                st_guess = normalize_rbi_state_name(re.sub(r"\b(?:sgs|sdl|\d{4}|\d+\.\d+%)\b", "", sec_name, flags=re.IGNORECASE))
                det = ("SDL", st_guess, int(ym.group(1)) if ym else None)
            else:
                continue

        cat, state, mat_year = det
        if mat_year is None and "maturity" in header_map and header_map["maturity"] < len(cells):
            ym = _MATURITY_YEAR_RE.search(cells[header_map["maturity"]])
            if ym:
                mat_year = int(ym.group(1))

        notified = (
            _parse_decimal(cells[header_map["notified"]])
            if "notified" in header_map and header_map["notified"] < len(cells)
            else None
        )
        accepted = (
            _parse_decimal(cells[header_map["accepted"]])
            if "accepted" in header_map and header_map["accepted"] < len(cells)
            else None
        )
        cut_yield = (
            _parse_float(cells[header_map["yield"]])
            if "yield" in header_map and header_map["yield"] < len(cells)
            else None
        )
        # If coupon is present in security name like "6.57% GS 2033" and no cut-off yield column exists
        if cut_yield is None and cat == "GSEC":
            cm = re.search(r"(\d+\.\d+)\s*%", sec_name)
            if cm:
                cut_yield = float(cm.group(1))

        tenor = (mat_year - auction_dt.year) if (mat_year and auction_dt and 1 <= mat_year - auction_dt.year <= 50) else None
        dt_slug = auction_dt.isoformat() if auction_dt else fy
        sec_slug = re.sub(r"[^A-Z0-9]+", "-", sec_name.upper()).strip("-")[:50]
        results.append(
            ParsedYieldAuctionRow(
                auction_ref_no=f"RBI-{cat}-{dt_slug}-{sec_slug}"[:155],
                instrument_category=cat,
                security_name=sec_name,
                state=state,
                fiscal_year=fy,
                auction_date=auction_dt,
                maturity_year=mat_year,
                tenor_years=tenor,
                is_reissue="re-issue" in plain_text.lower(),
                notified_amount_cr=notified,
                accepted_amount_cr=accepted or notified,
                competitive_bids_received_cr=None,
                cut_off_yield_pct=cut_yield,
                weighted_avg_yield_pct=None,
                cut_off_price_inr=None,
                bid_cover_ratio=None,
                source_url=source_url,
                data_provenance=PROVENANCE_OFFICIAL,
            )
        )
    return results


def compute_gsec_benchmark_and_spreads(
    rows: list[ParsedYieldAuctionRow],
    *,
    fallback_benchmark_pct: float = DEFAULT_10Y_GSEC_BENCHMARK_PCT,
) -> float:
    """Determine 10-year G-Sec benchmark yield (%) and populate spread_over_gsec_bps on all rows."""
    gsec_10y_candidates = [
        r.cut_off_yield_pct
        for r in rows
        if r.instrument_category == "GSEC"
        and r.cut_off_yield_pct is not None
        and r.tenor_years is not None
        and 7 <= r.tenor_years <= 13
    ]
    if gsec_10y_candidates:
        benchmark = round(sum(gsec_10y_candidates) / len(gsec_10y_candidates), 4)
    else:
        any_gsec = [r.cut_off_yield_pct for r in rows if r.instrument_category == "GSEC" and r.cut_off_yield_pct is not None]
        benchmark = round(sum(any_gsec) / len(any_gsec), 4) if any_gsec else fallback_benchmark_pct

    for r in rows:
        r.benchmark_gsec_10y_yield_pct = benchmark
        if r.cut_off_yield_pct is not None:
            r.spread_over_gsec_bps = round((r.cut_off_yield_pct - benchmark) * 100.0, 1)
    return benchmark


def _auction_row_to_signal(row: ParsedYieldAuctionRow) -> RawSignalItem:
    is_sample = row.data_provenance == PROVENANCE_SAMPLE
    amt_cr = row.accepted_amount_cr if row.accepted_amount_cr is not None else row.notified_amount_cr
    amt_inr = (amt_cr * CRORE) if amt_cr is not None else None
    yield_str = f"{row.cut_off_yield_pct:.2f}%" if row.cut_off_yield_pct is not None else "No Allotment"
    spread_str = (
        f" (+{row.spread_over_gsec_bps:.0f} bps vs 10Y G-Sec)"
        if (row.instrument_category == "SDL" and row.spread_over_gsec_bps is not None)
        else ""
    )
    amt_str = f"₹{float(amt_cr):,.0f} Cr" if amt_cr is not None else "Notified"
    tenor_str = f"{row.tenor_years}Y" if row.tenor_years else (f"Mat {row.maturity_year}" if row.maturity_year else "")

    if row.instrument_category == "SDL" and row.state:
        title = f"RBI SDL Auction ({row.state}): {row.security_name} @ {yield_str}{spread_str} — {amt_str}"
    else:
        title = f"RBI G-Sec Auction: {row.security_name} @ {yield_str} — {amt_str}"

    summary = (
        f"RBI weekly {row.instrument_category} auction ({row.fiscal_year}"
        f"{f', {row.auction_date.isoformat()}' if row.auction_date else ''}): "
        f"{row.security_name} ({tenor_str}) cut-off yield {yield_str}"
        f"{f', weighted avg {row.weighted_avg_yield_pct:.2f}%' if row.weighted_avg_yield_pct is not None else ''}"
        f"{f', bid-cover {row.bid_cover_ratio:.2f}x' if row.bid_cover_ratio is not None else ''}"
        f", accepted {amt_str}."
    )

    severity = (
        "HIGH_YIELD_SPREAD"
        if (row.instrument_category == "SDL" and (row.spread_over_gsec_bps or 0) >= 100.0)
        else "SOVEREIGN_DEBT"
    )

    pub_dt = (
        datetime(row.auction_date.year, row.auction_date.month, row.auction_date.day, tzinfo=timezone.utc)
        if (row.auction_date and not is_sample)
        else None
    )

    return RawSignalItem(
        external_id=row.auction_ref_no,
        title=title[:480],
        summary=summary[:600],
        source_url=row.source_url,
        signal_type="SOVEREIGN_YIELD_AUCTION",
        ministry_or_agency="Reserve Bank of India (RBI)",
        state=row.state,
        amount_inr=amt_inr,
        severity_or_tag=severity,
        published_at=pub_dt,
        metadata={
            "portal": "rbi.org.in",
            "auction_ref_no": row.auction_ref_no,
            "instrument_category": row.instrument_category,
            "security_name": row.security_name,
            "state": row.state,
            "fiscal_year": row.fiscal_year,
            "auction_date": row.auction_date.isoformat() if row.auction_date else None,
            "maturity_year": row.maturity_year,
            "tenor_years": row.tenor_years,
            "is_reissue": row.is_reissue,
            "notified_amount_cr": str(row.notified_amount_cr) if row.notified_amount_cr is not None else None,
            "accepted_amount_cr": str(row.accepted_amount_cr) if row.accepted_amount_cr is not None else None,
            "cut_off_yield_pct": row.cut_off_yield_pct,
            "weighted_avg_yield_pct": row.weighted_avg_yield_pct,
            "cut_off_price_inr": row.cut_off_price_inr,
            "benchmark_gsec_10y_yield_pct": row.benchmark_gsec_10y_yield_pct,
            "spread_over_gsec_bps": row.spread_over_gsec_bps,
            "bid_cover_ratio": row.bid_cover_ratio,
            "fallback": is_sample,
            "is_sample": is_sample,
            "data_provenance": row.data_provenance,
        },
    )


def _fallback_rbi_yield_items() -> list[RawSignalItem]:
    """Development-only sample SDL & G-Sec auction rows (blocked in production & scheduled runs)."""
    sample_rows = [
        ParsedYieldAuctionRow(
            auction_ref_no="RBI-GSEC-SAMPLE-10Y-2036",
            instrument_category="GSEC",
            security_name="6.95% GS 2036",
            state=None,
            fiscal_year="FY2026-27",
            auction_date=None,
            maturity_year=2036,
            tenor_years=10,
            is_reissue=True,
            notified_amount_cr=Decimal("14000"),
            accepted_amount_cr=Decimal("14000"),
            competitive_bids_received_cr=Decimal("36400"),
            cut_off_yield_pct=6.95,
            weighted_avg_yield_pct=6.938,
            cut_off_price_inr=100.00,
            bid_cover_ratio=2.60,
            source_url=RBI_PRESS_INDEX_URL,
            data_provenance=PROVENANCE_SAMPLE,
        ),
        ParsedYieldAuctionRow(
            auction_ref_no="RBI-SDL-SAMPLE-MAHARASHTRA-2036",
            instrument_category="SDL",
            security_name="MAHARASHTRA SGS 2036",
            state="Maharashtra",
            fiscal_year="FY2026-27",
            auction_date=None,
            maturity_year=2036,
            tenor_years=10,
            is_reissue=False,
            notified_amount_cr=Decimal("2500"),
            accepted_amount_cr=Decimal("2500"),
            competitive_bids_received_cr=Decimal("7850"),
            cut_off_yield_pct=7.48,
            weighted_avg_yield_pct=7.462,
            cut_off_price_inr=100.00,
            bid_cover_ratio=3.14,
            source_url=RBI_PRESS_INDEX_URL,
            data_provenance=PROVENANCE_SAMPLE,
        ),
        ParsedYieldAuctionRow(
            auction_ref_no="RBI-SDL-SAMPLE-UTTAR-PRADESH-2038",
            instrument_category="SDL",
            security_name="UTTAR PRADESH SGS 2038",
            state="Uttar Pradesh",
            fiscal_year="FY2026-27",
            auction_date=None,
            maturity_year=2038,
            tenor_years=12,
            is_reissue=True,
            notified_amount_cr=Decimal("2000"),
            accepted_amount_cr=Decimal("2000"),
            competitive_bids_received_cr=Decimal("5820"),
            cut_off_yield_pct=7.64,
            weighted_avg_yield_pct=7.625,
            cut_off_price_inr=99.42,
            bid_cover_ratio=2.91,
            source_url=RBI_PRESS_INDEX_URL,
            data_provenance=PROVENANCE_SAMPLE,
        ),
        ParsedYieldAuctionRow(
            auction_ref_no="RBI-SDL-SAMPLE-TAMIL-NADU-2036",
            instrument_category="SDL",
            security_name="TAMIL NADU SGS 2036",
            state="Tamil Nadu",
            fiscal_year="FY2026-27",
            auction_date=None,
            maturity_year=2036,
            tenor_years=10,
            is_reissue=False,
            notified_amount_cr=Decimal("2000"),
            accepted_amount_cr=Decimal("2000"),
            competitive_bids_received_cr=Decimal("6410"),
            cut_off_yield_pct=7.52,
            weighted_avg_yield_pct=7.508,
            cut_off_price_inr=100.00,
            bid_cover_ratio=3.21,
            source_url=RBI_PRESS_INDEX_URL,
            data_provenance=PROVENANCE_SAMPLE,
        ),
        ParsedYieldAuctionRow(
            auction_ref_no="RBI-SDL-SAMPLE-PUNJAB-2041",
            instrument_category="SDL",
            security_name="PUNJAB SGS 2041",
            state="Punjab",
            fiscal_year="FY2026-27",
            auction_date=None,
            maturity_year=2041,
            tenor_years=15,
            is_reissue=True,
            notified_amount_cr=Decimal("1000"),
            accepted_amount_cr=Decimal("1000"),
            competitive_bids_received_cr=Decimal("2410"),
            cut_off_yield_pct=8.04,
            weighted_avg_yield_pct=8.019,
            cut_off_price_inr=98.60,
            bid_cover_ratio=2.41,
            source_url=RBI_PRESS_INDEX_URL,
            data_provenance=PROVENANCE_SAMPLE,
        ),
    ]
    compute_gsec_benchmark_and_spreads(sample_rows)
    return [_auction_row_to_signal(r) for r in sample_rows]


def _extract_rbi_pr_links_from_html(html: str, base_url: str) -> list[tuple[str, str]]:
    from bs4 import BeautifulSoup

    found: list[tuple[str, str]] = []
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a"):
        href = str(a.get("href") or "").strip()
        onclick = str(a.get("onclick") or "").strip()
        clean_title = _WS_RE.sub(" ", a.get_text(" ", strip=True)).strip()
        if not clean_title or not _is_auction_press_release_title(clean_title):
            continue
        target_url: str | None = None
        if _PRID_RE.search(href):
            target_url = urllib.parse.urljoin(base_url, unescape(href))
        elif _PRID_RE.search(onclick):
            prid = _PRID_RE.search(onclick).group(1)
            target_url = f"https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid={prid}"
        if target_url:
            found.append((clean_title, target_url))
    if not found:
        for href, text in _RBI_PR_LINK_RE.findall(html):
            clean_title = _clean_cell(text)
            if not clean_title or not _is_auction_press_release_title(clean_title):
                continue
            full_url = urllib.parse.urljoin(base_url, unescape(href).strip())
            found.append((clean_title, full_url))
    return found


def _dedupe_key_for_rbi_url(url: str) -> str:
    m = _PRID_RE.search(url)
    return f"prid:{m.group(1)}" if m else url


def scrape_rbi_sdl_gsec_yields_live(
    client: PoliteLiveScraper,
    max_items: int = 30,
) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    """Discover recent RBI SDL & G-Sec auction press releases via Debt Manager index + RSS and parse yield tables."""
    candidate_links: list[tuple[str, str]] = []
    seen_keys: set[str] = set()
    last_status: int | None = None
    errors: list[str] = []

    def _add_candidate(title: str, link: str) -> None:
        key = _dedupe_key_for_rbi_url(link)
        if key not in seen_keys:
            seen_keys.add(key)
            candidate_links.append((title, link))

    # Step 1: Primary discovery via RBI "Banker and Debt Manager to Government" press release index (fn=2757)
    for idx_url in RBI_DEBT_MANAGER_INDEX_URLS:
        resp = client.fetch(idx_url)
        if resp.status_code:
            last_status = resp.status_code
        if resp.ok and resp.body:
            html = resp.body.decode("utf-8", errors="ignore")
            extracted = _extract_rbi_pr_links_from_html(html, resp.url or idx_url)
            for title, full_url in extracted:
                _add_candidate(title, full_url)
            if extracted:
                break
        elif resp.error:
            errors.append(f"{idx_url}: {resp.error}")

    # Step 2: Supplement / fallback via RBI RSS feed if we don't yet have both SDL & G-Sec candidates
    has_sdl = any("state government" in t.lower() for t, _ in candidate_links)
    has_gsec = any(
        ("government stock" in t.lower() or "dated securities" in t.lower()) for t, _ in candidate_links
    )
    if not (has_sdl and has_gsec):
        for rss_url in RBI_RSS_URLS:
            resp = client.fetch(rss_url)
            if resp.status_code:
                last_status = resp.status_code
            if resp.ok and resp.body:
                try:
                    added_any = False
                    for entry in parse_rss_feed(resp.body):
                        title = entry.get("title") or ""
                        link = (entry.get("link") or "").strip()
                        if link and _is_auction_press_release_title(title):
                            _add_candidate(title, link)
                            added_any = True
                    if added_any:
                        break
                except Exception as exc:
                    errors.append(f"RSS parse error: {exc}")
            elif resp.error:
                errors.append(f"{rss_url}: {resp.error}")

    # Step 3: Last-resort fallback via generic RBI Press Releases HTML listing
    if not candidate_links:
        resp = client.fetch(RBI_GENERIC_PRESS_INDEX_URL)
        if resp.status_code:
            last_status = resp.status_code
        if resp.ok and resp.body:
            html = resp.body.decode("utf-8", errors="ignore")
            for title, full_url in _extract_rbi_pr_links_from_html(html, resp.url or RBI_GENERIC_PRESS_INDEX_URL):
                _add_candidate(title, full_url)
        elif resp.error:
            errors.append(f"Press index: {resp.error}")

    # Partition into SDL & G-Sec queues, prioritizing Full Auction Result & Cut-off Result pages
    def _rank_sdl(pair: tuple[str, str]) -> int:
        low = pair[0].lower()
        if "result of yield/price" in low:
            return 0
        if "full auction result" in low:
            return 1
        if "result" in low:
            return 2
        return 3

    def _rank_gsec(pair: tuple[str, str]) -> int:
        low = pair[0].lower()
        if "cut-off" in low or "cut off" in low:
            return 0
        if "full auction result" in low:
            return 1
        if "result" in low:
            return 2
        return 3

    sdl_links = [p for p in candidate_links if "state government" in p[0].lower()]
    gsec_links = [
        p
        for p in candidate_links
        if ("government stock" in p[0].lower() or "dated securities" in p[0].lower())
        and "state government" not in p[0].lower()
    ]
    sdl_links.sort(key=_rank_sdl)
    gsec_links.sort(key=_rank_gsec)

    # Fetch up to 2 latest G-Sec result pages + up to 3 latest SDL result pages so live 10Y G-Sec
    # benchmark yields are always captured alongside state SDL tranches.
    selected_links: list[tuple[str, str]] = []
    selected_links.extend(gsec_links[:2])
    selected_links.extend(sdl_links[:3])
    if not selected_links:
        selected_links = candidate_links[:4]

    all_rows: list[ParsedYieldAuctionRow] = []
    for _title, url in selected_links:
        resp = client.fetch(url)
        if resp.status_code:
            last_status = resp.status_code
        if not (resp.ok and resp.body):
            if resp.error:
                errors.append(f"{url}: {resp.error}")
            continue
        try:
            page_rows = parse_rbi_full_auction_html(resp.body, source_url=resp.url or url)
            all_rows.extend(page_rows)
        except Exception as exc:
            errors.append(f"Parse {url}: {exc}")

    if all_rows:
        # Deduplicate by auction_ref_no preserving first (richest) occurrence
        deduped: dict[str, ParsedYieldAuctionRow] = {}
        for r in all_rows:
            if r.auction_ref_no not in deduped:
                deduped[r.auction_ref_no] = r
        all_deduped = list(deduped.values())
        # Compute live 10Y G-Sec benchmark & bps spreads across ALL parsed rows before slicing
        compute_gsec_benchmark_and_spreads(all_deduped)
        # Keep G-Sec benchmark rows + top SDL rows within max_items
        gsec_rows = [r for r in all_deduped if r.instrument_category == "GSEC"]
        other_rows = [r for r in all_deduped if r.instrument_category != "GSEC"]
        gsec_cap = min(len(gsec_rows), max(3, max_items // 4))
        final_rows = gsec_rows[:gsec_cap] + other_rows[: max(0, max_items - gsec_cap)]
        signals = [_auction_row_to_signal(r) for r in final_rows]
        return ("LIVE_HTTP", last_status, signals, None)

    diag = f"No RBI SDL/G-Sec auction result tables parsed (candidates={len(candidate_links)}, fetched={len(selected_links)})"
    return (
        "FALLBACK_CACHE",
        last_status,
        _fallback_rbi_yield_items()[:max_items],
        "; ".join(errors) if errors else diag,
    )


def crosswire_rbi_yields_from_signals(
    session: Any,
    signals: list[Any],
    raw_doc_id: uuid.UUID | None = None,
) -> dict[str, int]:
    """Upsert `sovereign_yield_auctions`, upgrade `public_debt_instruments` on OFFICIAL runs, and create `entity_links`."""
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.db.models import (
        EntityLink,
        GeoRegion,
        PublicDebtInstrument,
        SovereignYieldAuction,
        StateFiscalTransfer,
    )

    stats = {
        "auctions_upserted": 0,
        "debt_instruments_upserted": 0,
        "entity_links_created": 0,
    }

    geo_lookup: dict[str, uuid.UUID] = {
        g.name.strip().lower(): g.region_id
        for g in session.execute(select(GeoRegion).where(GeoRegion.level == "STATE")).scalars().all()
    }
    transfer_lookup: dict[tuple[str, str], uuid.UUID] = {
        (t.fiscal_year, t.state.strip().lower()): t.transfer_id
        for t in session.execute(select(StateFiscalTransfer)).scalars().all()
    }

    def _link(from_type: str, from_id: uuid.UUID, to_type: str, to_id: uuid.UUID, relation: str, conf: float = 0.92) -> None:
        res = session.execute(
            pg_insert(EntityLink)
            .values(
                link_id=uuid.uuid4(),
                from_type=from_type,
                from_id=from_id,
                to_type=to_type,
                to_id=to_id,
                relation_type=relation,
                confidence_score=conf,
            )
            .on_conflict_do_nothing(constraint="uq_entity_links_edge")
        )
        if res.rowcount:
            stats["entity_links_created"] += 1

    for sig in signals:
        meta = dict(getattr(sig, "raw_metadata_json", None) or {})
        ref_no = str(meta.get("auction_ref_no") or getattr(sig, "external_id", "")).strip()
        if not ref_no:
            continue

        cat = str(meta.get("instrument_category") or "SDL").upper()
        sec_name = str(meta.get("security_name") or getattr(sig, "title", "")[:190]).strip()
        state = normalize_rbi_state_name(meta.get("state") or getattr(sig, "state", None))
        fy = str(meta.get("fiscal_year") or derive_indian_fiscal_year(None))
        auc_date_raw = meta.get("auction_date")
        auc_date: date | None = None
        if isinstance(auc_date_raw, str) and auc_date_raw:
            try:
                auc_date = date.fromisoformat(auc_date_raw[:10])
            except ValueError:
                auc_date = None

        notified_cr = _parse_decimal(meta.get("notified_amount_cr"))
        accepted_cr = _parse_decimal(meta.get("accepted_amount_cr"))
        notified_inr = (notified_cr * CRORE) if notified_cr is not None else None
        accepted_inr = (accepted_cr * CRORE) if accepted_cr is not None else getattr(sig, "amount_inr", None)

        prov = str(meta.get("data_provenance") or PROVENANCE_OFFICIAL)
        if meta.get("fallback") or meta.get("is_sample") or meta.get("mode") == "FALLBACK_CACHE":
            prov = PROVENANCE_SAMPLE

        stmt = (
            pg_insert(SovereignYieldAuction)
            .values(
                auction_id=uuid.uuid4(),
                auction_ref_no=ref_no[:160],
                instrument_category=cat[:24],
                security_name=sec_name[:200],
                state=state,
                fiscal_year=fy[:16],
                auction_date=auc_date,
                maturity_year=meta.get("maturity_year"),
                tenor_years=meta.get("tenor_years"),
                is_reissue=bool(meta.get("is_reissue", False)),
                notified_amount_inr=notified_inr,
                accepted_amount_inr=accepted_inr,
                cut_off_yield_pct=meta.get("cut_off_yield_pct"),
                weighted_avg_yield_pct=meta.get("weighted_avg_yield_pct"),
                cut_off_price_inr=meta.get("cut_off_price_inr"),
                benchmark_gsec_10y_yield_pct=meta.get("benchmark_gsec_10y_yield_pct"),
                spread_over_gsec_bps=meta.get("spread_over_gsec_bps"),
                bid_cover_ratio=meta.get("bid_cover_ratio"),
                portal_source="rbi_sdl_gsec_yields",
                source_url=getattr(sig, "source_url", None),
                source_doc_id=raw_doc_id,
                data_provenance=prov,
                metadata_json=meta,
            )
            .on_conflict_do_update(
                index_elements=["auction_ref_no"],
                set_={
                    "accepted_amount_inr": accepted_inr,
                    "cut_off_yield_pct": meta.get("cut_off_yield_pct"),
                    "weighted_avg_yield_pct": meta.get("weighted_avg_yield_pct"),
                    "cut_off_price_inr": meta.get("cut_off_price_inr"),
                    "benchmark_gsec_10y_yield_pct": meta.get("benchmark_gsec_10y_yield_pct"),
                    "spread_over_gsec_bps": meta.get("spread_over_gsec_bps"),
                    "bid_cover_ratio": meta.get("bid_cover_ratio"),
                    "data_provenance": prov,
                    "source_doc_id": raw_doc_id,
                    "metadata_json": meta,
                },
            )
            .returning(SovereignYieldAuction.auction_id)
        )
        auction_id = session.execute(stmt).scalar_one()
        stats["auctions_upserted"] += 1

        sig_id = getattr(sig, "signal_id", None)
        if sig_id:
            _link("SCRAPED_SIGNAL", sig_id, "SOVEREIGN_YIELD_AUCTION", auction_id, "RECORDS_YIELD_AUCTION", 1.0)

        if state and state.lower() in geo_lookup:
            region_id = geo_lookup[state.lower()]
            _link("SOVEREIGN_YIELD_AUCTION", auction_id, "GEO_REGION", region_id, "STATE_BORROWING_COST", 0.98)
            if (fy, state.lower()) in transfer_lookup:
                _link(
                    "SOVEREIGN_YIELD_AUCTION",
                    auction_id,
                    "STATE_FISCAL_TRANSFER",
                    transfer_lookup[(fy, state.lower())],
                    "COMPLEMENTS_DEVOLUTION",
                    0.9,
                )

        # Upgrade / upsert live OFFICIAL auction tranches into public_debt_instruments
        if prov == PROVENANCE_OFFICIAL and accepted_inr is not None and accepted_inr > 0:
            inst_code = f"RBI-{cat}-{_short_hash(ref_no)}"[:80]
            inst_type = "STATE_SDL" if cat == "SDL" else ("TBILL" if cat == "TBILL" else "DOMESTIC_GSEC")
            lender_label = (
                f"RBI Weekly SDL Auction — {state}" if (cat == "SDL" and state) else "RBI Weekly G-Sec Market Auction"
            )
            purpose_str = (
                f"[OFFICIAL RBI AUCTION] {sec_name} ({auc_date.isoformat() if auc_date else fy}) · "
                f"Cut-off Yield: {meta.get('cut_off_yield_pct')}%"
                + (
                    f" · Spread: +{meta.get('spread_over_gsec_bps')} bps vs 10Y G-Sec"
                    if meta.get("spread_over_gsec_bps") is not None and cat == "SDL"
                    else ""
                )
            )
            debt_stmt = (
                pg_insert(PublicDebtInstrument)
                .values(
                    instrument_id=uuid.uuid4(),
                    fiscal_year=fy[:16],
                    instrument_code=inst_code,
                    lender_or_market=lender_label[:200],
                    instrument_type=inst_type,
                    principal_inr=accepted_inr,
                    interest_rate_pct=meta.get("cut_off_yield_pct"),
                    maturity_year=meta.get("maturity_year"),
                    purpose=purpose_str,
                    source_doc_id=raw_doc_id,
                )
                .on_conflict_do_update(
                    constraint="uq_public_debt_fy_code",
                    set_={
                        "principal_inr": accepted_inr,
                        "interest_rate_pct": meta.get("cut_off_yield_pct"),
                        "maturity_year": meta.get("maturity_year"),
                        "purpose": purpose_str,
                        "source_doc_id": raw_doc_id,
                    },
                )
                .returning(PublicDebtInstrument.instrument_id)
            )
            debt_id = session.execute(debt_stmt).scalar_one()
            stats["debt_instruments_upserted"] += 1
            _link("SOVEREIGN_YIELD_AUCTION", auction_id, "PUBLIC_DEBT_INSTRUMENT", debt_id, "UPDATES_DEBT_INSTRUMENT", 0.95)

    return stats
