"""Phase 10.1 Live CGA Monthly Accounts Scraper (cga.nic.in).

Scrapes Controller General of Accounts (CGA) monthly Union Government Accounts at a Glance
(HTML tables & official PDF releases), extracts actual YTD Receipts, Capital Expenditure
burn vs. Budget Estimate (BE), Fiscal Deficit run-rate, Interest Payments, and State Tax
Devolution, and upgrades Wave 5 `fiscal_flows` from `ESTIMATE` toward live `OFFICIAL` actuals.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from urllib.parse import urljoin

from services.connectors.provenance import (
    OFFICIAL_CGA_TAG,
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    classify_signal_provenance,
)
from services.connectors.wave5.money_flow_connector import CRORE
from services.doc_intel.pdf_extractor import extract_pdf_bytes
from services.doc_intel.pii_scrubber import scrub_text
from services.scrapers.engine import PoliteLiveScraper, RawSignalItem, parse_rss_datetime

_MONTHS: tuple[tuple[str, str], ...] = (
    ("april", "APR"),
    ("may", "MAY"),
    ("june", "JUN"),
    ("july", "JUL"),
    ("august", "AUG"),
    ("september", "SEP"),
    ("october", "OCT"),
    ("november", "NOV"),
    ("december", "DEC"),
    ("january", "JAN"),
    ("february", "FEB"),
    ("march", "MAR"),
)

_FY_RE = re.compile(r"\b(?:FY\s*)?(20\d{2})\s*[-–]\s*(\d{2,4})\b", re.IGNORECASE)
_NUM_RE = re.compile(r"([0-9][0-9,]*(?:\.[0-9]+)?)")

# Map CGA line-item labels -> canonical metric keys
_CGA_METRIC_MATCHERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("total_receipts", ("total receipts",)),
    ("net_tax_revenue", ("tax revenue (net to centre)", "net tax revenue", "tax revenue (net)")),
    ("non_tax_revenue", ("non-tax revenue", "non tax revenue")),
    ("total_expenditure", ("total expenditure",)),
    ("revenue_expenditure", ("on revenue account", "revenue expenditure")),
    ("capital_expenditure", ("on capital account", "capital expenditure", "capex")),
    ("interest_payments", ("of which interest payments", "interest payments")),
    ("fiscal_deficit", ("fiscal deficit",)),
    ("revenue_deficit", ("revenue deficit",)),
    ("tax_devolution_to_states", ("devolution of share of taxes", "transfers to state governments", "tax devolution")),
)


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _parse_decimal(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    m = _NUM_RE.search(str(raw))
    if not m:
        return None
    try:
        return Decimal(m.group(1).replace(",", ""))
    except Exception:
        return None


def _detect_month(text: str) -> tuple[str, str]:
    low = text.lower()
    if "provisional accounts for" in low:
        return ("Provisional Annual", "PROV")
    # Prefer explicit CGA report heading ("AS AT THE END OF AUGUST 2026" / "UPTO OCTOBER 2026")
    # so sidebar navigation links listing all months do not override the actual report month.
    for pat in (
        r"as\s+at\s+the\s+end\s+of\s+([a-z]+)",
        r"actuals@?\s+upto\s+([a-z]+)",
        r"up\s*to\s+([a-z]+)\s+20\d{2}",
    ):
        m = re.search(pat, low)
        if m:
            tok = m.group(1).strip()
            for full_name, short in _MONTHS:
                if tok == full_name or tok == short.lower():
                    return (full_name.title(), short)
    found: tuple[str, str] | None = None
    for full_name, short in _MONTHS:
        if re.search(rf"\b{full_name}\b|\b{short.lower()}\b", low):
            found = (full_name.title(), short)
    return found or ("Latest", "YTD")


def _detect_fy(text: str, default: str = "FY2026-27") -> str:
    m = _FY_RE.search(text)
    if not m:
        return default
    y1 = int(m.group(1))
    y2 = m.group(2)[-2:]
    if 2015 <= y1 <= 2030:
        return f"FY{y1}-{y2}"
    return default


def extract_cga_monthly_metrics(
    text: str,
    tables: list[list[list[str]]] | None = None,
) -> dict[str, Any]:
    """Extract official Union Government CGA Monthly Accounts metrics (in INR Crore & % of BE)."""
    month_label, month_short = _detect_month(text)
    fy = _detect_fy(text)
    metrics: dict[str, dict[str, Any]] = {}

    def _record_metric(key: str, be_cr: Decimal | None, actual_cr: Decimal | None, pct_be: float | None) -> None:
        if actual_cr is None:
            return
        if pct_be is None and be_cr and be_cr > 0:
            pct_be = round(float(actual_cr / be_cr * Decimal("100")), 2)
        metrics[key] = {
            "budget_estimate_cr": float(be_cr) if be_cr is not None else None,
            "actual_cr": float(actual_cr),
            "pct_of_be": round(pct_be, 2) if pct_be is not None else None,
        }

    # 1. Structured tables (CGA "Accounts at a Glance": [Sl.No |] Item | BE/RE | Actuals | % of BE)
    for tbl in tables or []:
        for row in tbl:
            if not row or len(row) < 2:
                continue
            c0 = " ".join(str(row[0] or "").split()).strip()
            c1 = " ".join(str(row[1] or "").split()).strip() if len(row) > 1 else ""
            # CGA HTML tables frequently put serial numbers ("2.", "7.", "12.", "(a)") in column 0
            if re.fullmatch(r"(?:\d{1,2}\.?|\([a-z0-9]{1,3}\)|[ivx]+\.?)", c0.lower()) and c1:
                label = c1.lower()
                value_cells = row[2:]
            else:
                label = c0.lower()
                value_cells = row[1:]
            if not label:
                continue
            matched_key = next(
                (k for k, triggers in _CGA_METRIC_MATCHERS if any(t in label for t in triggers)),
                None,
            )
            if not matched_key:
                continue
            nums = [_parse_decimal(c) for c in value_cells]
            nums_clean = [n for n in nums if n is not None]
            if len(nums_clean) >= 3:
                be_val, act_val, pct_val = nums_clean[0], nums_clean[1], float(nums_clean[2])
                _record_metric(matched_key, be_val, act_val, pct_val if 0 <= pct_val <= 300 else None)
            elif len(nums_clean) == 2:
                be_val, act_val = nums_clean[0], nums_clean[1]
                _record_metric(matched_key, be_val, act_val, None)
            elif len(nums_clean) == 1:
                _record_metric(matched_key, None, nums_clean[0], None)

    # 2. Line-by-line text extraction fallback (handles pdfplumber text lines & press summaries)
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split()).strip()
        if len(line) < 10:
            continue
        low = line.lower()
        for key, triggers in _CGA_METRIC_MATCHERS:
            if key in metrics:
                continue
            if not any(t in low for t in triggers):
                continue
            # Extract numbers appearing AFTER the matched label
            idx = max(low.find(t) + len(t) for t in triggers if t in low)
            tail = line[idx:]
            nums = [Decimal(m.replace(",", "")) for m in _NUM_RE.findall(tail)]
            if len(nums) >= 3 and nums[0] > 100 and nums[1] > 100 and nums[2] <= Decimal("300"):
                _record_metric(key, nums[0], nums[1], float(nums[2]))
            elif len(nums) >= 2 and nums[0] > 100 and nums[1] <= Decimal("300") and "%" in tail:
                _record_metric(key, None, nums[0], float(nums[1]))
            elif len(nums) >= 2 and nums[0] > 100 and nums[1] > 100:
                _record_metric(key, nums[0], nums[1], None)
            elif len(nums) == 1 and nums[0] > 100:
                _record_metric(key, None, nums[0], None)

    return {
        "fiscal_year": fy,
        "month_label": month_label,
        "period_code": f"YTD_{month_short}",
        "metrics": metrics,
    }


def _build_cga_signal(
    parsed: dict[str, Any],
    *,
    source_url: str,
    title_hint: str | None = None,
    feed_kind: str = "html",
    published_at: datetime | None = None,
    pdf_sha256: str | None = None,
) -> RawSignalItem:
    fy = parsed["fiscal_year"]
    month_label = parsed["month_label"]
    period_code = parsed["period_code"]
    metrics: dict[str, dict[str, Any]] = parsed["metrics"]

    fd = metrics.get("fiscal_deficit")
    capex = metrics.get("capital_expenditure")
    receipts = metrics.get("total_receipts")
    tot_exp = metrics.get("total_expenditure")

    title = (
        title_hint.strip()
        if title_hint and len(title_hint.strip()) >= 18
        else f"CGA Monthly Accounts ({fy} up to {month_label}): Union Receipts, Capex Burn & Fiscal Deficit Actuals"
    )[:300]

    summary_parts: list[str] = [f"Official Controller General of Accounts (CGA) {fy} accounts up to {month_label}."]
    if receipts:
        pct = f" ({receipts['pct_of_be']}% of BE)" if receipts.get("pct_of_be") is not None else ""
        summary_parts.append(f"Total Receipts: ₹{receipts['actual_cr']:,.0f} Cr{pct}.")
    if tot_exp:
        pct = f" ({tot_exp['pct_of_be']}% of BE)" if tot_exp.get("pct_of_be") is not None else ""
        summary_parts.append(f"Total Expenditure: ₹{tot_exp['actual_cr']:,.0f} Cr{pct}.")
    if capex:
        pct = f" ({capex['pct_of_be']}% of BE)" if capex.get("pct_of_be") is not None else ""
        summary_parts.append(f"Capex Burn: ₹{capex['actual_cr']:,.0f} Cr{pct}.")
    if fd:
        pct = f" ({fd['pct_of_be']}% of BE)" if fd.get("pct_of_be") is not None else ""
        summary_parts.append(f"Fiscal Deficit: ₹{fd['actual_cr']:,.0f} Cr{pct}.")

    primary_amount: Decimal | None = None
    if tot_exp:
        primary_amount = (Decimal(str(tot_exp["actual_cr"])) * CRORE).quantize(Decimal("0.01"))
    elif fd:
        primary_amount = (Decimal(str(fd["actual_cr"])) * CRORE).quantize(Decimal("0.01"))

    severity = "FISCAL_ACTUAL"
    if fd and fd.get("pct_of_be") is not None and float(fd["pct_of_be"]) >= 75.0:
        severity = "HIGH_IMPACT"

    return RawSignalItem(
        external_id=f"CGA-{fy}-{period_code}-{_short_hash(source_url)}",
        title=title,
        summary=" ".join(summary_parts)[:580],
        source_url=source_url,
        signal_type="CGA_MONTHLY_ACTUAL",
        ministry_or_agency="Controller General of Accounts (Ministry of Finance)",
        state=None,
        amount_inr=primary_amount,
        severity_or_tag=severity,
        published_at=published_at or datetime.now(timezone.utc),
        metadata={
            "portal": "cga.nic.in",
            "feed": feed_kind,
            "fiscal_year": fy,
            "month_label": month_label,
            "period_code": period_code,
            "cga_metrics": metrics,
            "pdf_sha256": pdf_sha256,
            "data_provenance": PROVENANCE_OFFICIAL,
        },
    )


def parse_cga_pdf_bytes(
    pdf_bytes: bytes,
    *,
    source_url: str,
    title_hint: str | None = None,
    published_at: datetime | None = None,
) -> RawSignalItem | None:
    """Parse an official CGA Monthly Accounts PDF into a structured OFFICIAL RawSignalItem."""
    extracted = extract_pdf_bytes(pdf_bytes, enable_ocr_fallback=False)
    all_tables: list[list[list[str]]] = []
    for page in extracted.pages:
        all_tables.extend(page.tables)

    parsed = extract_cga_monthly_metrics(f"{title_hint or ''}\n{extracted.full_text}", all_tables)
    if not parsed["metrics"]:
        return None
    return _build_cga_signal(
        parsed,
        source_url=source_url,
        title_hint=title_hint,
        feed_kind="pdf",
        published_at=published_at,
        pdf_sha256=extracted.sha256_hash,
    )


def parse_cga_html_items(
    html_bytes: bytes,
    base_origin: str = "https://cga.nic.in",
    *,
    max_items: int = 12,
    page_url: str | None = None,
    client: PoliteLiveScraper | None = None,
    fetch_pdfs: bool = True,
) -> list[RawSignalItem]:
    """Parse CGA Monthly Accounts HTML tables and linked official PDF statements."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    signals: list[RawSignalItem] = []
    seen_urls: set[str] = set()

    # 1. Extract tables directly embedded in the HTML page
    html_tables: list[list[list[str]]] = []
    for tbl in soup.find_all("table"):
        rows: list[list[str]] = []
        for tr in tbl.find_all("tr"):
            cells = [" ".join(c.get_text(" ", strip=True).split()) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if rows:
            html_tables.append(rows)

    page_text = scrub_text(soup.get_text("\n", strip=True)).cleaned_text
    direct_parsed = extract_cga_monthly_metrics(page_text, html_tables)
    if direct_parsed["metrics"]:
        return [
            _build_cga_signal(
                direct_parsed,
                source_url=fallback_url,
                feed_kind="html",
            )
        ]

    # 1b. CGA wraps Accounts at a Glance tables inside <iframe src="/writereaddata/MonthAccount/.../DATA....htm">
    if client is not None:
        for iframe in soup.find_all("iframe", src=True):
            iframe_src = str(iframe["src"]).strip()
            if not iframe_src or iframe_src.lower().startswith("javascript"):
                continue
            iframe_url = urljoin(fallback_url, iframe_src)
            if iframe_url in seen_urls:
                continue
            seen_urls.add(iframe_url)
            if_resp = client.fetch(iframe_url, check_robots=False)
            if if_resp.ok and if_resp.body:
                if_soup = BeautifulSoup(if_resp.body.decode("utf-8", errors="ignore"), "html.parser")
                if_tables: list[list[list[str]]] = []
                for tbl in if_soup.find_all("table"):
                    rows: list[list[str]] = []
                    for tr in tbl.find_all("tr"):
                        cells = [" ".join(c.get_text(" ", strip=True).split()) for c in tr.find_all(["th", "td"])]
                        if any(cells):
                            rows.append(cells)
                    if rows:
                        if_tables.append(rows)
                if_text = scrub_text(if_soup.get_text("\n", strip=True)).cleaned_text
                if_parsed = extract_cga_monthly_metrics(if_text, if_tables)
                if if_parsed["metrics"]:
                    sig = _build_cga_signal(
                        if_parsed,
                        source_url=fallback_url,
                        feed_kind="iframe_html",
                    )
                    sig.metadata["iframe_url"] = iframe_url
                    return [sig]

    # 2. Discover monthly PDF or report links on CGA portal
    pdfs_fetched = 0
    max_pdfs = min(max_items, 6)
    for a in soup.find_all("a", href=True):
        if len(signals) >= max_items:
            break
        text = " ".join(a.get_text(" ", strip=True).split())
        href = str(a["href"]).strip()
        low = f"{text} {href}".lower()
        if not any(k in low for k in ("monthly", "accounts at a glance", "union government", "fiscal", "glance", ".pdf")):
            continue
        if href in ("", "#") or href.lower().startswith("javascript"):
            continue
        resolved = urljoin(fallback_url, href)
        if resolved in seen_urls:
            continue
        seen_urls.add(resolved)

        if fetch_pdfs and client is not None and resolved.lower().endswith(".pdf") and pdfs_fetched < max_pdfs:
            pdf_resp = client.fetch(resolved, check_robots=False)
            if pdf_resp.ok and pdf_resp.body and pdf_resp.body[:4] == b"%PDF":
                try:
                    pdfs_fetched += 1
                    item = parse_cga_pdf_bytes(pdf_resp.body, source_url=pdf_resp.url, title_hint=text or None)
                    if item is not None:
                        signals.append(item)
                        continue
                except Exception:
                    pass

        if len(text) >= 16 and any(m[0] in low for m in _MONTHS):
            parsed_link = extract_cga_monthly_metrics(text)
            if parsed_link["metrics"]:
                signals.append(
                    _build_cga_signal(
                        parsed_link,
                        source_url=resolved,
                        title_hint=text,
                        feed_kind="html",
                        published_at=parse_rss_datetime(text),
                    )
                )

    return signals[:max_items]


def _fallback_cga_accounts_items() -> list[RawSignalItem]:
    """Offline development-only CGA sample (strictly blocked in production via allow_sample_data)."""
    sample_metrics = {
        "total_receipts": {"budget_estimate_cr": 3651547.0, "actual_cr": 2184600.0, "pct_of_be": 59.83},
        "net_tax_revenue": {"budget_estimate_cr": 2837409.0, "actual_cr": 1628450.0, "pct_of_be": 57.39},
        "total_expenditure": {"budget_estimate_cr": 5347315.0, "actual_cr": 3048200.0, "pct_of_be": 57.00},
        "revenue_expenditure": {"budget_estimate_cr": 4125494.0, "actual_cr": 2384100.0, "pct_of_be": 57.79},
        "capital_expenditure": {"budget_estimate_cr": 1221821.0, "actual_cr": 664100.0, "pct_of_be": 54.35},
        "fiscal_deficit": {"budget_estimate_cr": 1695768.0, "actual_cr": 863600.0, "pct_of_be": 50.93},
        "interest_payments": {"budget_estimate_cr": 1403972.0, "actual_cr": 782400.0, "pct_of_be": 55.73},
        "tax_devolution_to_states": {"budget_estimate_cr": 1526255.0, "actual_cr": 918500.0, "pct_of_be": 60.18},
    }
    return [
        RawSignalItem(
            external_id="CGA-FALLBACK-01",
            title="CGA Monthly Accounts (FY2026-27 up to November): Union Capex ₹6.64L Cr (54.4% BE) & Fiscal Deficit 50.9% BE",
            summary="Offline sample CGA Accounts at a Glance: Total Receipts ₹21.85L Cr (59.8% BE), Total Expenditure ₹30.48L Cr (57.0% BE), Capex ₹6.64L Cr (54.4% BE), Fiscal Deficit ₹8.64L Cr (50.9% BE).",
            source_url="https://cga.nic.in/MonthlyReport/Published/",
            signal_type="CGA_MONTHLY_ACTUAL",
            ministry_or_agency="Controller General of Accounts (Ministry of Finance)",
            state=None,
            amount_inr=(Decimal("3048200") * CRORE).quantize(Decimal("0.01")),
            severity_or_tag="FISCAL_ACTUAL",
            published_at=None,
            metadata={
                "portal": "cga.nic.in",
                "fiscal_year": "FY2026-27",
                "month_label": "November",
                "period_code": "YTD_NOV",
                "cga_metrics": sample_metrics,
                "fallback": True,
                "is_sample": True,
                "data_provenance": PROVENANCE_SAMPLE,
            },
        )
    ]


def scrape_cga_accounts_live(
    client: PoliteLiveScraper,
    max_items: int = 12,
) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    """Fetch live CGA Monthly Accounts from cga.nic.in."""
    targets = (
        "https://cga.nic.in/MonthlyReport/Published/11/2026-2027.aspx",
        "https://cga.nic.in/MonthlyReport/Published/10/2026-2027.aspx",
        "https://cga.nic.in/MonthlyReport/Published/9/2026-2027.aspx",
        "https://cga.nic.in/MonthlyReport/Published/8/2026-2027.aspx",
        "https://cga.nic.in/MonthlyReport/Published/3/2025-2026.aspx",
        "https://cga.nic.in/MonthlyReport/Published/",
    )
    collected: list[RawSignalItem] = []
    last_status: int | None = None
    errors: list[str] = []

    for url in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                items = parse_cga_html_items(
                    resp.body,
                    "https://cga.nic.in",
                    max_items=max(4, max_items - len(collected)),
                    page_url=resp.url,
                    client=client,
                    fetch_pdfs=True,
                )
                rich_items = [it for it in items if (it.metadata or {}).get("cga_metrics")]
                collected.extend(rich_items)
                if len(collected) >= min(4, max_items):
                    break
            except Exception as exc:
                errors.append(f"{url}: {exc}")
        elif resp.error:
            errors.append(f"{url}: {resp.error}")

    if collected:
        return ("LIVE_HTTP", last_status, collected[:max_items], "; ".join(errors) if errors else None)
    return ("FALLBACK_CACHE", last_status, _fallback_cga_accounts_items(), "; ".join(errors) if errors else None)


def upgrade_fiscal_flows_from_cga(
    session: Any,
    signals: list[Any],
    raw_doc_id: uuid.UUID | None = None,
) -> dict[str, int]:
    """Cross-wire OFFICIAL CGA Monthly Accounts actuals into `fiscal_flows` & `entity_links`.

    Strictly ignores SAMPLE fallback signals so offline development samples never overwrite
    curated Union Budget ledgers.
    """
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.db.models import EntityLink, FiscalFlow

    rows_upserted = 0
    annual_upgraded = 0
    links_created = 0

    metric_mapping: tuple[tuple[str, str, str, str, str], ...] = (
        ("total_receipts", "EARNING", "Total Union Receipts (CGA YTD Actual)", "CGA_MONTHLY_ACTUAL", "CGA.RECEIPTS"),
        ("net_tax_revenue", "EARNING", "Net Tax Revenue to Centre (CGA YTD Actual)", "DIRECT_TAX", "CGA.NET_TAX"),
        ("fiscal_deficit", "BORROWING", "Fiscal Deficit / Net Borrowing (CGA YTD Actual)", "SOVEREIGN_BOND", "CGA.FISCAL_DEFICIT"),
        ("total_expenditure", "EXPENDITURE", "Total Union Expenditure (CGA YTD Actual)", "CGA_MONTHLY_ACTUAL", "CGA.TOTAL_EXP"),
        ("revenue_expenditure", "EXPENDITURE", "Revenue Expenditure (CGA YTD Actual)", "TREASURY_GRANT", "CGA.REV_EXP"),
        ("capital_expenditure", "ALLOCATION", "Capital Expenditure Burn (CGA YTD Actual)", "CAPEX_INFRA", "CGA.CAPEX"),
        ("interest_payments", "EXPENDITURE", "Interest Payments (CGA YTD Actual)", "DEBT_SERVICING", "CGA.INTEREST"),
        ("tax_devolution_to_states", "EXPENDITURE", "States' Share of Taxes (CGA YTD Actual)", "TAX_DEVOLUTION", "CGA.DEVOLUTION"),
    )

    for sig in signals:
        meta = dict(getattr(sig, "raw_metadata_json", None) or {})
        if classify_signal_provenance(meta, external_id=getattr(sig, "external_id", None)) != PROVENANCE_OFFICIAL:
            continue

        cga_metrics = meta.get("cga_metrics")
        if not isinstance(cga_metrics, dict) or not cga_metrics:
            continue

        fy = str(meta.get("fiscal_year") or "FY2026-27")
        month_label = str(meta.get("month_label") or "Latest")
        period_code = str(meta.get("period_code") or "YTD_LATEST")[:16]
        src_url = str(getattr(sig, "source_url", "") or "https://cga.nic.in/")
        citation_tag = f"{OFFICIAL_CGA_TAG}: {month_label} {fy} | {src_url}]"

        for key, stage, category, method, flow_code in metric_mapping:
            m = cga_metrics.get(key)
            if not isinstance(m, dict) or m.get("actual_cr") is None:
                continue
            actual_inr = (Decimal(str(m["actual_cr"])) * CRORE).quantize(Decimal("0.01"))
            be_inr = (
                (Decimal(str(m["budget_estimate_cr"])) * CRORE).quantize(Decimal("0.01"))
                if m.get("budget_estimate_cr") is not None
                else None
            )
            pct_be = float(m["pct_of_be"]) if m.get("pct_of_be") is not None else None

            existing = session.execute(
                select(FiscalFlow).where(
                    FiscalFlow.fiscal_year == fy,
                    FiscalFlow.period == period_code,
                    FiscalFlow.estimate_type == "CGA_MONTHLY_ACTUAL",
                    FiscalFlow.flow_stage == stage,
                    FiscalFlow.category == category,
                    FiscalFlow.method == method,
                )
            ).scalar_one_or_none()

            if existing is None:
                flow = FiscalFlow(
                    flow_id=uuid.uuid4(),
                    fiscal_year=fy,
                    period=period_code,
                    estimate_type="CGA_MONTHLY_ACTUAL",
                    flow_stage=stage,
                    category=category,
                    sub_category=f"Up to {month_label} ({pct_be:.1f}% of BE)" if pct_be is not None else f"Up to {month_label}",
                    method=method,
                    flow_code=f"{flow_code}.{period_code}",
                    depth_level=1,
                    ministry_name="Ministry of Finance (CGA)",
                    account_type="CAPITAL" if key == "capital_expenditure" else "REVENUE",
                    amount_inr=actual_inr,
                    budget_estimate_inr=be_inr,
                    actual_inr=actual_inr,
                    share_pct=pct_be,
                    notes=citation_tag,
                    source_doc_id=raw_doc_id,
                )
                session.add(flow)
                session.flush()
                flow_id = flow.flow_id
            else:
                existing.amount_inr = actual_inr
                existing.actual_inr = actual_inr
                existing.budget_estimate_inr = be_inr
                existing.share_pct = pct_be
                existing.notes = citation_tag
                if raw_doc_id is not None:
                    existing.source_doc_id = raw_doc_id
                flow_id = existing.flow_id
            rows_upserted += 1

            if getattr(sig, "signal_id", None) is not None:
                res = session.execute(
                    pg_insert(EntityLink)
                    .values(
                        link_id=uuid.uuid4(),
                        from_type="SCRAPED_SIGNAL",
                        from_id=sig.signal_id,
                        to_type="FISCAL_FLOW",
                        to_id=flow_id,
                        relation_type="UPGRADES_FISCAL_ACTUAL",
                        confidence_score=0.98,
                    )
                    .on_conflict_do_nothing(constraint="uq_entity_links_edge")
                )
                if res.rowcount:
                    links_created += 1

        # Stamp matching ANNUAL Level-1 FiscalFlow rows with YTD actual_inr & OFFICIAL CGA citation
        annual_rows = (
            session.execute(
                select(FiscalFlow).where(
                    FiscalFlow.fiscal_year == fy,
                    FiscalFlow.period == "ANNUAL",
                    FiscalFlow.depth_level == 1,
                )
            )
            .scalars()
            .all()
        )
        for ar in annual_rows:
            cat_low = ar.category.lower()
            matched_actual_cr: float | None = None
            if ar.flow_stage == "BORROWING" and "fiscal_deficit" in cga_metrics:
                matched_actual_cr = cga_metrics["fiscal_deficit"]["actual_cr"]
            elif "interest" in cat_low and "interest_payments" in cga_metrics:
                matched_actual_cr = cga_metrics["interest_payments"]["actual_cr"]
            elif "states" in cat_low and "tax" in cat_low and "tax_devolution_to_states" in cga_metrics:
                matched_actual_cr = cga_metrics["tax_devolution_to_states"]["actual_cr"]
            elif ar.flow_stage == "EARNING" and "non-tax" in cat_low and "non_tax_revenue" in cga_metrics:
                matched_actual_cr = cga_metrics["non_tax_revenue"]["actual_cr"]
            elif ar.flow_stage == "EARNING" and "tax" in cat_low and "net_tax_revenue" in cga_metrics:
                matched_actual_cr = cga_metrics["net_tax_revenue"]["actual_cr"]
            elif ar.flow_stage in ("ALLOCATION", "EXPENDITURE") and ("capital" in cat_low or "capex" in cat_low) and "capital_expenditure" in cga_metrics:
                matched_actual_cr = cga_metrics["capital_expenditure"]["actual_cr"]
            elif ar.flow_stage == "EXPENDITURE" and "revenue" in cat_low and "revenue_expenditure" in cga_metrics:
                matched_actual_cr = cga_metrics["revenue_expenditure"]["actual_cr"]
            if matched_actual_cr is not None:
                ar.actual_inr = (Decimal(str(matched_actual_cr)) * CRORE).quantize(Decimal("0.01"))
                if OFFICIAL_CGA_TAG not in (ar.notes or ""):
                    ar.notes = f"{(ar.notes or '').strip()} {citation_tag}".strip()
                annual_upgraded += 1

    return {
        "cga_rows_upserted": rows_upserted,
        "annual_flows_upgraded": annual_upgraded,
        "entity_links_created": links_created,
    }
