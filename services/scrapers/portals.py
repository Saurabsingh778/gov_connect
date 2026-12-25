"""Phase 9 Live Indian Government Portal Scrapers (PIB, RBI, CAG, DoPT/PESB).

Each scraper attempts live RSS/HTML extraction from the official government portal first,
tags Indian states & ₹ Crore figures automatically, applies DPDP Act 2023 PII scrubbing,
and cleanly reports LIVE_RSS / LIVE_HTTP vs FALLBACK_CACHE mode in `scraper_runs`.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from services.connectors.provenance import (
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    allow_sample_data,
)
from services.scrapers.engine import (
    PoliteLiveScraper,
    RawSignalItem,
    parse_rss_datetime,
    parse_rss_feed,
    persist_scraped_batch,
)
from services.scrapers.cga_accounts import scrape_cga_accounts_live
from services.scrapers.contractors import scrape_cppp_aoc_live, scrape_debarment_watchlists_live
from services.scrapers.districts_clearances import (
    scrape_district_works_live,
    scrape_nhai_land_gazettes_live,
    scrape_parivesh_clearances_live,
)
from services.scrapers.parliament_qa import scrape_parliament_qa_live
from services.scrapers.rbi_yields import scrape_rbi_sdl_gsec_yields_live


@dataclass(frozen=True)
class ScraperSpec:
    scraper_code: str
    display_name: str
    portal_url: str
    signal_type: str
    description: str
    runner: Callable[[PoliteLiveScraper, int], tuple[str, int | None, list[RawSignalItem], str | None]]


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _classify_pib_severity(title: str, summary: str) -> str:
    low = f"{title} {summary}".lower()
    if any(k in low for k in ("cabinet", "ccea", "approves", "sanctions", "lakh crore")):
        return "CABINET_DECISION"
    if any(k in low for k in ("crore", "highway", "railway", "semiconductor", "metro", "port", "defence")):
        return "HIGH_IMPACT"
    return "ROUTINE"


def _classify_rbi_severity(title: str, summary: str) -> str:
    low = f"{title} {summary}".lower()
    if any(k in low for k in ("auction", "government stock", "treasury bill", "t-bill", "sdl", "state government securities", "borrowing")):
        return "SOVEREIGN_DEBT"
    if any(k in low for k in ("monetary policy", "repo rate", "mpc", "crr", "slr")):
        return "HIGH_IMPACT"
    return "ROUTINE"


def _extract_ministry_from_pib(title: str, category: str | None) -> str:
    if category and len(category) > 3:
        return category[:190]
    for candidate in (
        "Ministry of Finance",
        "Ministry of Railways",
        "Ministry of Defence",
        "Ministry of Home Affairs",
        "Ministry of Road Transport and Highways",
        "Ministry of Power",
        "Ministry of Electronics and Information Technology",
        "Ministry of Health and Family Welfare",
        "Ministry of Agriculture and Farmers Welfare",
        "Cabinet Secretariat",
    ):
        short = candidate.replace("Ministry of ", "").lower()
        if short in title.lower():
            return candidate
    return "Press Information Bureau (Government of India)"


# ---------------------------------------------------------------------------
# 1. PIB Live Press Releases RSS Scraper
# ---------------------------------------------------------------------------
def parse_pib_rss_items(xml_bytes: bytes, max_items: int = 25) -> list[RawSignalItem]:
    parsed = parse_rss_feed(xml_bytes)
    signals: list[RawSignalItem] = []
    for row in parsed[:max_items]:
        title = row["title"]
        desc = row["description"] or title
        link = row["link"] or "https://pib.gov.in/"
        ext_id = f"PIB-{_short_hash(row['guid'] or link or title)}"
        signals.append(
            RawSignalItem(
                external_id=ext_id,
                title=title,
                summary=desc[:600],
                source_url=link,
                signal_type="POLICY_RELEASE",
                ministry_or_agency=_extract_ministry_from_pib(title, row.get("category")),
                severity_or_tag=_classify_pib_severity(title, desc),
                published_at=parse_rss_datetime(row.get("pub_date")),
                metadata={"portal": "pib.gov.in", "feed": "rss", "data_provenance": PROVENANCE_OFFICIAL},
            )
        )
    return signals


def _fallback_pib_items() -> list[RawSignalItem]:
    samples = [
        (
            "PIB-FALLBACK-01",
            "Cabinet approves ₹18,658 crore multi-tracking Railway projects across Maharashtra, Odisha and Chhattisgarh",
            "Cabinet Committee on Economic Affairs (CCEA) sanctioned 3 major railway capacity expansion corridors to decongest freight routes.",
            "Ministry of Railways",
            "CABINET_DECISION",
            "https://pib.gov.in/PressReleasePage.aspx",
        ),
        (
            "PIB-FALLBACK-02",
            "Ministry of Road Transport & Highways sanctions ₹11,420 crore 6-lane Greenfield National Highway corridor in Uttar Pradesh and Bihar",
            "Bharatmala Pariyojana Phase II highway upgrade to reduce freight transit times by 40% across Eastern Uttar Pradesh.",
            "Ministry of Road Transport and Highways",
            "HIGH_IMPACT",
            "https://pib.gov.in/PressReleasePage.aspx",
        ),
        (
            "PIB-FALLBACK-03",
            "Department of Expenditure releases ₹1.27 lakh crore Tax Devolution instalment to State Governments for capital works",
            "Advance devolution tranche disbursed to accelerate state-level infrastructure and social welfare expenditure.",
            "Ministry of Finance",
            "HIGH_IMPACT",
            "https://pib.gov.in/PressReleasePage.aspx",
        ),
    ]
    return [
        RawSignalItem(
            external_id=eid,
            title=t,
            summary=s,
            source_url=u,
            signal_type="POLICY_RELEASE",
            ministry_or_agency=m,
            severity_or_tag=sev,
            published_at=None,
            metadata={"portal": "pib.gov.in", "fallback": True, "is_sample": True, "data_provenance": PROVENANCE_SAMPLE},
        )
        for eid, t, s, m, sev, u in samples
    ]


def scrape_pib_live(client: PoliteLiveScraper, max_items: int = 25) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    urls = (
        "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3",
        "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1",
    )
    last_status: int | None = None
    last_err: str | None = None
    for url in urls:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                items = parse_pib_rss_items(resp.body, max_items=max_items)
                if items:
                    return ("LIVE_RSS", resp.status_code, items, None)
            except Exception as exc:
                last_err = f"XML parse error: {exc}"
        else:
            last_err = resp.error
    return ("FALLBACK_CACHE", last_status, _fallback_pib_items(), last_err)


# ---------------------------------------------------------------------------
# 2. RBI Live Press Releases & Sovereign Debt Auctions RSS Scraper
# ---------------------------------------------------------------------------
def parse_rbi_rss_items(xml_bytes: bytes, max_items: int = 25) -> list[RawSignalItem]:
    parsed = parse_rss_feed(xml_bytes)
    signals: list[RawSignalItem] = []
    for row in parsed[:max_items]:
        title = row["title"]
        desc = row["description"] or title
        link = row["link"] or "https://www.rbi.org.in/"
        ext_id = f"RBI-{_short_hash(row['guid'] or link or title)}"
        signals.append(
            RawSignalItem(
                external_id=ext_id,
                title=title,
                summary=desc[:600],
                source_url=link,
                signal_type="RBI_MONETARY_DEBT",
                ministry_or_agency="Reserve Bank of India (RBI)",
                severity_or_tag=_classify_rbi_severity(title, desc),
                published_at=parse_rss_datetime(row.get("pub_date")),
                metadata={"portal": "rbi.org.in", "feed": "rss", "data_provenance": PROVENANCE_OFFICIAL},
            )
        )
    return signals


def _fallback_rbi_items() -> list[RawSignalItem]:
    samples = [
        (
            "RBI-FALLBACK-01",
            "Auction of Government of India Dated Securities (G-Sec) for notified amount of ₹32,000 crore",
            "Central Government market borrowing tranche under FY2026-27 sovereign issuance calendar (10-yr & 30-yr benchmarks).",
            "SOVEREIGN_DEBT",
            "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx",
        ),
        (
            "RBI-FALLBACK-02",
            "Auction of State Government Securities (SGS / SDL) across 12 States for ₹24,800 crore",
            "Includes borrowing tranches for Uttar Pradesh, Maharashtra, Tamil Nadu, Karnataka and Rajasthan.",
            "SOVEREIGN_DEBT",
            "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx",
        ),
        (
            "RBI-FALLBACK-03",
            "Treasury Bills (91-day, 182-day and 364-day T-Bills) Indicative Auction Result: ₹27,000 crore",
            "Short-term cash management borrowing for Consolidated Fund of India.",
            "SOVEREIGN_DEBT",
            "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx",
        ),
    ]
    return [
        RawSignalItem(
            external_id=eid,
            title=t,
            summary=s,
            source_url=u,
            signal_type="RBI_MONETARY_DEBT",
            ministry_or_agency="Reserve Bank of India (RBI)",
            severity_or_tag=sev,
            published_at=None,
            metadata={"portal": "rbi.org.in", "fallback": True, "is_sample": True, "data_provenance": PROVENANCE_SAMPLE},
        )
        for eid, t, s, sev, u in samples
    ]


def scrape_rbi_live(client: PoliteLiveScraper, max_items: int = 25) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    urls = (
        "https://www.rbi.org.in/pressreleases_rss.xml",
        "https://www.rbi.org.in/notifications_rss.xml",
    )
    last_status: int | None = None
    last_err: str | None = None
    for url in urls:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                items = parse_rbi_rss_items(resp.body, max_items=max_items)
                if items:
                    return ("LIVE_RSS", resp.status_code, items, None)
            except Exception as exc:
                last_err = f"XML parse error: {exc}"
        else:
            last_err = resp.error
    return ("FALLBACK_CACHE", last_status, _fallback_rbi_items(), last_err)


# ---------------------------------------------------------------------------
# 3. CAG Audit Reports Live HTML Scraper (cag.gov.in)
# ---------------------------------------------------------------------------
def parse_cag_html_items(html_bytes: bytes, max_items: int = 20) -> list[RawSignalItem]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text(" ", strip=True).split())
        href = str(a["href"]).strip()
        if len(text) < 24:
            continue
        low = text.lower()
        if not any(k in low for k in ("report no.", "audit", "union government", "performance audit", "compliance audit", "finances")):
            continue
        if href.startswith("/"):
            href = f"https://cag.gov.in{href}"
        elif not href.startswith("http"):
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)

        ext_id = f"CAG-{_short_hash(href + text)}"
        signals.append(
            RawSignalItem(
                external_id=ext_id,
                title=text[:300],
                summary=f"Tabled Comptroller & Auditor General of India audit report: {text[:450]}",
                source_url=href,
                signal_type="CAG_AUDIT_FINDING",
                ministry_or_agency="Comptroller and Auditor General of India (CAG)",
                severity_or_tag="AUDIT_RED_FLAG",
                published_at=datetime.now(timezone.utc),
                metadata={"portal": "cag.gov.in", "feed": "html", "data_provenance": PROVENANCE_OFFICIAL},
            )
        )
        if len(signals) >= max_items:
            break
    return signals


def _fallback_cag_items() -> list[RawSignalItem]:
    samples = [
        (
            "CAG-FALLBACK-01",
            "CAG Performance Audit Report on Bharatmala Pariyojana Phase-I Highway Corridors (Cost Escalation ₹1.42 lakh crore)",
            "Highlights DPR appraisal gaps, bidding deviations, and toll-plaza compliance observations across National Highway packages.",
            "Ministry of Road Transport and Highways",
            "https://cag.gov.in/en/audit-report",
        ),
        (
            "CAG-FALLBACK-02",
            "CAG Compliance Audit on Union Government Direct Taxes & GST Refund Processing (₹6,840 crore revenue observations)",
            "Examines systemic IT validation controls and input tax credit verification across CBDT and CBIC zones.",
            "Ministry of Finance",
            "https://cag.gov.in/en/audit-report",
        ),
        (
            "CAG-FALLBACK-03",
            "CAG Performance Audit on Indian Railways Derailment Prevention & Track Renewal Fund Utilisation (₹4,210 crore shortfall)",
            "Evaluates Rashtriya Rail Sanraksha Kosh (RRSK) allocation vs actual utilisation and safety-category Group C vacancies.",
            "Ministry of Railways",
            "https://cag.gov.in/en/audit-report",
        ),
        (
            "CAG-FALLBACK-04",
            "CAG State Finances Audit Report — Uttar Pradesh & Maharashtra Off-Budget Borrowings and Grant Utilisation",
            "Reviews Finance Commission grant absorption, committed salary/pension expenditure ratios, and pending utilisation certificates.",
            "Comptroller and Auditor General of India (CAG)",
            "https://cag.gov.in/en/audit-report",
        ),
    ]
    return [
        RawSignalItem(
            external_id=eid,
            title=t,
            summary=s,
            source_url=u,
            signal_type="CAG_AUDIT_FINDING",
            ministry_or_agency=m,
            severity_or_tag="AUDIT_RED_FLAG",
            published_at=None,
            metadata={"portal": "cag.gov.in", "fallback": True, "is_sample": True, "data_provenance": PROVENANCE_SAMPLE},
        )
        for eid, t, s, m, u in samples
    ]


def scrape_cag_live(client: PoliteLiveScraper, max_items: int = 20) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    url = "https://cag.gov.in/en/audit-report"
    resp = client.fetch(url)
    if resp.ok and resp.body:
        try:
            items = parse_cag_html_items(resp.body, max_items=max_items)
            if items:
                return ("LIVE_HTTP", resp.status_code, items, None)
        except Exception as exc:
            return ("FALLBACK_CACHE", resp.status_code, _fallback_cag_items(), f"HTML parse error: {exc}")
    return ("FALLBACK_CACHE", resp.status_code, _fallback_cag_items(), resp.error)


# ---------------------------------------------------------------------------
# 4. DoPT & PESB Live Postings / PSU Board Selections HTML Scraper
# ---------------------------------------------------------------------------
def parse_dopt_pesb_html_items(
    html_bytes: bytes,
    base_origin: str,
    max_items: int = 20,
    page_url: str | None = None,
) -> list[RawSignalItem]:
    from urllib.parse import urljoin

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    keywords = (
        "director",
        "chairman",
        "managing director",
        "cmd",
        "cpse",
        "pesb",
        "appointment",
        "posting",
        "empanelment",
        "transfer",
        "ias",
        "ips",
        "secretary",
        "board",
        "selection",
        "recommendation",
        "vacancy",
        "limited",
        "nigam",
        "corporation",
        "order",
        "circular",
        "निदेशक",
        "अध्यक्ष",
        "सीपीएसई",
    )

    def _add_item(title_text: str, link_url: str, summary_text: str | None = None) -> None:
        clean = " ".join(title_text.split()).strip()
        if len(clean) < 18:
            return
        key = clean.lower()
        if key in seen:
            return
        seen.add(key)
        low = key
        is_psu = "pesb" in base_origin.lower() or any(
            w in low for w in ("cmd", "director", "cpse", "limited", "nigam", "corporation", "निदेशक", "सीपीएसई")
        )
        ext_id = f"POST-{_short_hash(link_url + clean)}"
        signals.append(
            RawSignalItem(
                external_id=ext_id,
                title=clean[:300],
                summary=(summary_text or f"Official public posting/board notice scraped from {base_origin}: {clean}")[:480],
                source_url=link_url,
                signal_type="PSU_BOARD_ORDER" if is_psu else "POSTING_ORDER",
                ministry_or_agency=(
                    "Public Enterprises Selection Board (PESB)"
                    if is_psu
                    else "Department of Personnel and Training (DoPT)"
                ),
                severity_or_tag="POSTING_CHANGE",
                published_at=datetime.now(timezone.utc),
                metadata={"portal": base_origin, "feed": "html", "data_provenance": PROVENANCE_OFFICIAL},
            )
        )

    for tr in soup.find_all("tr"):
        cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all("td")]
        cells = [c for c in cells if c and len(c) > 1]
        if len(cells) < 2:
            continue
        row_text = " — ".join(cells[:4])
        low = row_text.lower()
        if not any(k in low for k in keywords):
            continue
        row_href = fallback_url
        a_tag = tr.find("a", href=True)
        if a_tag:
            raw_href = str(a_tag["href"]).strip()
            if raw_href and not raw_href.startswith("#") and not raw_href.lower().startswith("javascript"):
                row_href = urljoin(fallback_url, raw_href)
        _add_item(row_text, row_href, f"PESB board-level table entry: {' | '.join(cells[:6])}")
        if len(signals) >= max_items:
            return signals

    for a in soup.find_all("a", href=True):
        anchor_text = " ".join(a.get_text(" ", strip=True).split())
        href = str(a["href"]).strip()
        if len(anchor_text) < 20:
            continue
        low = anchor_text.lower()
        if not any(k in low for k in keywords):
            continue
        if href in ("", "#") or href.lower().startswith("javascript"):
            if len(anchor_text) < 35:
                continue
            resolved_href = fallback_url
        else:
            resolved_href = urljoin(fallback_url, href)
        _add_item(anchor_text, resolved_href)
        if len(signals) >= max_items:
            break

    return signals


def _fallback_dopt_pesb_items() -> list[RawSignalItem]:
    samples = [
        (
            "POST-FALLBACK-01",
            "PESB Selection Result: Recommendation for post of Director (Finance), NTPC Limited (Schedule A Maharatna CPSE)",
            "Public Enterprises Selection Board recommendation forwarded to Appointments Committee of the Cabinet (ACC).",
            "PSU_BOARD_ORDER",
            "Public Enterprises Selection Board (PESB)",
            "https://pesb.gov.in/",
        ),
        (
            "POST-FALLBACK-02",
            "DoPT Office Memorandum: Central Staffing Scheme Joint Secretary & Director Level Empanelment Circular",
            "Updated DPDP-safe public cadre circular for All India Services (IAS/IPS/IFoS) and Central Services Group A.",
            "POSTING_ORDER",
            "Department of Personnel and Training (DoPT)",
            "https://dopt.gov.in/whats-new",
        ),
        (
            "POST-FALLBACK-03",
            "PESB Vacancy Circular: Chairman & Managing Director, Bharat Electronics Limited (BEL) — Ministry of Defence",
            "Open board-level leadership recruitment notice for Navratna Defence PSU.",
            "PSU_BOARD_ORDER",
            "Public Enterprises Selection Board (PESB)",
            "https://pesb.gov.in/",
        ),
    ]
    return [
        RawSignalItem(
            external_id=eid,
            title=t,
            summary=s,
            source_url=u,
            signal_type=stype,
            ministry_or_agency=m,
            severity_or_tag="POSTING_CHANGE",
            published_at=None,
            metadata={"portal": "pesb.gov.in / dopt.gov.in", "fallback": True, "is_sample": True, "data_provenance": PROVENANCE_SAMPLE},
        )
        for eid, t, s, stype, m, u in samples
    ]


def scrape_dopt_pesb_live(client: PoliteLiveScraper, max_items: int = 20) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    targets = (
        ("https://pesb.gov.in/en/Home/AdvertisVacancy", "https://pesb.gov.in"),
        ("https://pesb.gov.in/en/Home/RecommendationsArchive", "https://pesb.gov.in"),
        ("https://pesb.gov.in/en/Home/Index", "https://pesb.gov.in"),
        ("https://pesb.gov.in/", "https://pesb.gov.in"),
    )
    collected: list[RawSignalItem] = []
    last_status: int | None = None
    errors: list[str] = []

    for url, origin in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                collected.extend(
                    parse_dopt_pesb_html_items(
                        resp.body,
                        origin,
                        max_items=max(6, max_items - len(collected)),
                        page_url=resp.url,
                    )
                )
                if len(collected) >= max_items:
                    break
            except Exception as exc:
                errors.append(f"{origin}: {exc}")
        elif resp.error:
            errors.append(f"{origin}: {resp.error}")

    if collected:
        return ("LIVE_HTTP", last_status, collected[:max_items], "; ".join(errors) if errors else None)
    return ("FALLBACK_CACHE", last_status, _fallback_dopt_pesb_items(), "; ".join(errors) if errors else None)


# ---------------------------------------------------------------------------
# 5. CPPP & GeM Live Public Procurement Tenders Scraper
# ---------------------------------------------------------------------------
def parse_cppp_gem_html_items(
    html_bytes: bytes,
    base_origin: str,
    max_items: int = 20,
    page_url: str | None = None,
) -> list[RawSignalItem]:
    from urllib.parse import urljoin

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    keywords = (
        "tender",
        "bid",
        "procurement",
        "corrigendum",
        "construction",
        "supply",
        "works",
        "highway",
        "railway",
        "hospital",
        "solar",
        "smart",
        "maintenance",
        "nit",
        "rfp",
        "eoi",
        "gem/",
        "cppp",
    )

    def _add(title_text: str, link_url: str, org_name: str | None = None, summary_text: str | None = None) -> None:
        clean = " ".join(title_text.split()).strip()
        if len(clean) < 18:
            return
        key = clean.lower()
        if key in seen:
            return
        seen.add(key)
        is_gem = "gem.gov.in" in base_origin.lower() or "gem/" in key
        agency = org_name or ("Government e-Marketplace (GeM)" if is_gem else "Central Public Procurement Portal (CPPP)")
        severity = "HIGH_IMPACT" if any(w in key for w in ("crore", "corrigendum", "highway", "railway", "metro", "defence")) else "TENDER_NOTICE"
        signals.append(
            RawSignalItem(
                external_id=f"TND-{_short_hash(link_url + clean)}",
                title=clean[:300],
                summary=(summary_text or f"Live public procurement notice from {agency}: {clean}")[:480],
                source_url=link_url,
                signal_type="TENDER_ALERT",
                ministry_or_agency=agency[:180],
                severity_or_tag=severity,
                published_at=datetime.now(timezone.utc),
                metadata={"portal": base_origin, "feed": "html", "data_provenance": PROVENANCE_OFFICIAL},
            )
        )

    for tr in soup.find_all("tr"):
        cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all("td")]
        cells = [c for c in cells if c and len(c) > 1]
        if len(cells) < 2:
            continue
        joined = " — ".join(cells[:4])
        low = joined.lower()
        if not any(k in low for k in keywords):
            continue
        row_href = fallback_url
        a_tag = tr.find("a", href=True)
        if a_tag:
            raw_href = str(a_tag["href"]).strip()
            if raw_href and not raw_href.startswith("#") and not raw_href.lower().startswith("javascript"):
                row_href = urljoin(fallback_url, raw_href)
        org = cells[2] if len(cells) >= 3 and len(cells[2]) >= 4 else None
        _add(joined, row_href, org_name=org, summary_text=f"CPPP/GeM tender table row: {' | '.join(cells[:6])}")
        if len(signals) >= max_items:
            return signals

    if signals:
        return signals

    for a in soup.find_all("a", href=True):
        anchor_text = " ".join(a.get_text(" ", strip=True).split())
        href = str(a["href"]).strip()
        if len(anchor_text) < 22:
            continue
        low = anchor_text.lower()
        if not any(k in low for k in keywords):
            continue
        resolved = fallback_url if (href in ("", "#") or href.lower().startswith("javascript")) else urljoin(fallback_url, href)
        _add(anchor_text, resolved)
        if len(signals) >= max_items:
            break

    return signals


def _fallback_cppp_gem_items() -> list[RawSignalItem]:
    samples = [
        (
            "TND-FALLBACK-01",
            "CPPP Active Tender: Four-Laning of NH-91 Corridor Package-III in Uttar Pradesh (Estimated Value Rs. 485 crore)",
            "Open e-Procurement NIT published on Central Public Procurement Portal by NHAI / MoRTH.",
            "Ministry of Road Transport and Highways",
            "https://eprocure.gov.in/cppp/latestactivetendersnew/cpppdata",
        ),
        (
            "TND-FALLBACK-02",
            "GeM Bulk Bid: Supply & Installation of 1,200 ICU Ventilators & Diagnostic Monitors for AIIMS Network (Rs. 162 crore)",
            "Government e-Marketplace (GeM) national healthcare procurement bid with reverse auction.",
            "Ministry of Health and Family Welfare",
            "https://bidplus.gem.gov.in/all-bids",
        ),
        (
            "TND-FALLBACK-03",
            "CPPP Corrigendum-1: Kavach Automatic Train Protection Signalling Works across Northern Railway Zone (Rs. 318 crore)",
            "Bid submission deadline extended by 14 days with updated technical BOQ on eprocure.gov.in.",
            "Ministry of Railways",
            "https://eprocure.gov.in/cppp/latestactivetendersnew/cpppdata",
        ),
        (
            "TND-FALLBACK-04",
            "GeM Bid Notice: 250 MW Grid-Connected Rooftop Solar Deployment for Central Government Buildings in Maharashtra (Rs. 210 crore)",
            "Renewable energy EPC tender floated on GeM under PM Surya Ghar / MNRE institutional framework.",
            "Ministry of New and Renewable Energy",
            "https://bidplus.gem.gov.in/all-bids",
        ),
    ]
    return [
        RawSignalItem(
            external_id=eid,
            title=t,
            summary=s,
            source_url=u,
            signal_type="TENDER_ALERT",
            ministry_or_agency=m,
            severity_or_tag="TENDER_NOTICE",
            published_at=None,
            metadata={"portal": "eprocure.gov.in / gem.gov.in", "fallback": True, "is_sample": True, "data_provenance": PROVENANCE_SAMPLE},
        )
        for eid, t, s, m, u in samples
    ]


def scrape_cppp_gem_live(client: PoliteLiveScraper, max_items: int = 20) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    targets = (
        ("https://eprocure.gov.in/cppp/latestactivetendersnew/cpppdata", "https://eprocure.gov.in"),
        ("https://eprocure.gov.in/cppp/", "https://eprocure.gov.in"),
        ("https://gem.gov.in/view_contracts", "https://gem.gov.in"),
    )
    collected: list[RawSignalItem] = []
    last_status: int | None = None
    errors: list[str] = []

    for url, origin in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                collected.extend(
                    parse_cppp_gem_html_items(
                        resp.body,
                        origin,
                        max_items=max(6, max_items - len(collected)),
                        page_url=resp.url,
                    )
                )
                if len(collected) >= max_items:
                    break
            except Exception as exc:
                errors.append(f"{origin}: {exc}")
        elif resp.error:
            errors.append(f"{origin}: {resp.error}")

    if collected:
        return ("LIVE_HTTP", last_status, collected[:max_items], "; ".join(errors) if errors else None)
    return ("FALLBACK_CACHE", last_status, _fallback_cppp_gem_items(), "; ".join(errors) if errors else None)


# ---------------------------------------------------------------------------
# 6. PRS Legislative Research & Parliament Bills Live Scraper
# ---------------------------------------------------------------------------
def parse_prs_bills_html_items(
    html_bytes: bytes,
    base_origin: str = "https://prsindia.org",
    max_items: int = 20,
    page_url: str | None = None,
) -> list[RawSignalItem]:
    from urllib.parse import urljoin

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or f"{base_origin}/billtrack"
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    for a in soup.find_all("a", href=True):
        anchor_text = " ".join(a.get_text(" ", strip=True).split())
        href = str(a["href"]).strip()
        if len(anchor_text) < 16:
            continue
        low = anchor_text.lower()
        href_low = href.lower()
        is_bill_link = (
            "/billtrack/" in href_low
            and not href_low.endswith("/billtrack/")
            and "/category/" not in href_low
        )
        if not (is_bill_link or "bill," in low or low.endswith("bill") or "amendment bill" in low):
            continue
        if any(skip in low for skip in ("all bills", "bill track", "prs legislative", "skip to main")):
            continue

        resolved = urljoin(fallback_url, href)
        key = anchor_text.lower()
        if key in seen:
            continue
        seen.add(key)

        parent_text = ""
        if a.parent:
            parent_text = " ".join(a.parent.get_text(" ", strip=True).split())
        summary = (
            parent_text[:450]
            if len(parent_text) > len(anchor_text) + 12
            else f"Parliamentary legislation tracked on PRS BillTrack: {anchor_text}"
        )
        signals.append(
            RawSignalItem(
                external_id=f"BILL-{_short_hash(resolved + anchor_text)}",
                title=anchor_text[:300],
                summary=summary,
                source_url=resolved,
                signal_type="PARLIAMENT_BILL",
                ministry_or_agency="Parliament of India / PRS BillTrack",
                severity_or_tag="LEGISLATIVE_BILL",
                published_at=datetime.now(timezone.utc),
                metadata={"portal": "prsindia.org", "feed": "html", "data_provenance": PROVENANCE_OFFICIAL},
            )
        )
        if len(signals) >= max_items:
            break
    return signals


def _fallback_prs_bills_items() -> list[RawSignalItem]:
    samples = [
        (
            "BILL-FALLBACK-01",
            "The Finance Bill, 2026 — Union Tax Proposals, Customs Rationalisation & Direct Tax Amendments",
            "Tracked on PRS BillTrack: Annual Money Bill implementing Union Budget FY2026-27 taxation proposals.",
            "https://prsindia.org/billtrack",
        ),
        (
            "BILL-FALLBACK-02",
            "The Banking Laws (Amendment) Bill — Governance, Cooperative Bank Audits & Depositor Nomination Reform",
            "Amends RBI Act 1934 and Banking Regulation Act 1949 to strengthen audit standards and investor protection.",
            "https://prsindia.org/billtrack",
        ),
        (
            "BILL-FALLBACK-03",
            "The Railways (Amendment) Bill — Statutory Empowerment of Railway Board & Safety Oversight",
            "Consolidates Railway Board governance framework under the Railways Act, 1989.",
            "https://prsindia.org/billtrack",
        ),
        (
            "BILL-FALLBACK-04",
            "The Coastal Shipping & Maritime Infrastructure Bill — Cabottage Licensing & Port Modernisation",
            "Streamlines coastal trade regulation and national maritime strategic planning.",
            "https://prsindia.org/billtrack",
        ),
    ]
    return [
        RawSignalItem(
            external_id=eid,
            title=t,
            summary=s,
            source_url=u,
            signal_type="PARLIAMENT_BILL",
            ministry_or_agency="Parliament of India / PRS BillTrack",
            severity_or_tag="LEGISLATIVE_BILL",
            published_at=None,
            metadata={"portal": "prsindia.org", "fallback": True, "is_sample": True, "data_provenance": PROVENANCE_SAMPLE},
        )
        for eid, t, s, u in samples
    ]


def scrape_prs_bills_live(client: PoliteLiveScraper, max_items: int = 20) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    targets = (
        "https://prsindia.org/billtrack",
        "https://prsindia.org/billtrack/category/all-bills",
    )
    last_status: int | None = None
    last_err: str | None = None
    for url in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                items = parse_prs_bills_html_items(resp.body, "https://prsindia.org", max_items=max_items, page_url=resp.url)
                if items:
                    return ("LIVE_HTTP", resp.status_code, items, None)
            except Exception as exc:
                last_err = f"HTML parse error: {exc}"
        else:
            last_err = resp.error
    return ("FALLBACK_CACHE", last_status, _fallback_prs_bills_items(), last_err)


# ---------------------------------------------------------------------------
# 7. Official Gazette of India & Supreme Court Notifications Scraper
# ---------------------------------------------------------------------------
def parse_gazette_sc_html_items(
    html_bytes: bytes,
    base_origin: str,
    max_items: int = 20,
    page_url: str | None = None,
) -> list[RawSignalItem]:
    from urllib.parse import urljoin

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    signals: list[RawSignalItem] = []
    seen: set[str] = set()

    keywords = (
        "gazette",
        "notification",
        "judgment",
        "judgement",
        "supreme court",
        "circular",
        "order",
        "bench",
        "constitution",
        "act",
        "rules",
        "amendment",
        "ordinance",
        "notice",
        "g.s.r",
        "s.o.",
        "राजपत्र",
        "अधिसूचना",
    )

    is_sci = "sci.gov.in" in base_origin.lower()
    agency = "Supreme Court of India" if is_sci else "Official Gazette of India (eGazette)"

    for a in soup.find_all("a", href=True):
        anchor_text = " ".join(a.get_text(" ", strip=True).split())
        href = str(a["href"]).strip()
        if len(anchor_text) < 20:
            continue
        low = anchor_text.lower()
        if not any(k in low for k in keywords):
            continue
        if any(skip in low for skip in ("skip to main", "screen reader", "accessibility", "privacy policy")):
            continue
        if href in ("", "#") or href.lower().startswith("javascript"):
            if len(anchor_text) < 35:
                continue
            resolved = fallback_url
        else:
            resolved = urljoin(fallback_url, href)

        key = anchor_text.lower()
        if key in seen:
            continue
        seen.add(key)

        signals.append(
            RawSignalItem(
                external_id=f"GAZ-{_short_hash(resolved + anchor_text)}",
                title=anchor_text[:300],
                summary=f"Official legal/statutory notice scraped from {agency}: {anchor_text[:440]}",
                source_url=resolved,
                signal_type="GAZETTE_JUDGMENT",
                ministry_or_agency=agency,
                severity_or_tag="LEGAL_GAZETTE",
                published_at=datetime.now(timezone.utc),
                metadata={"portal": base_origin, "feed": "html", "data_provenance": PROVENANCE_OFFICIAL},
            )
        )
        if len(signals) >= max_items:
            break
    return signals


def _fallback_gazette_sc_items() -> list[RawSignalItem]:
    samples = [
        (
            "GAZ-FALLBACK-01",
            "Gazette of India Extraordinary (G.S.R.): Digital Personal Data Protection (DPDP) Rules & Data Fiduciary Compliance Framework",
            "Statutory notification issued by Ministry of Electronics & IT under the DPDP Act, 2023.",
            "Official Gazette of India (eGazette)",
            "https://egazette.gov.in/",
        ),
        (
            "GAZ-FALLBACK-02",
            "Supreme Court of India Circular: Live-Streaming & Digital Cause-List Guidelines for Constitution Bench Hearings",
            "Official administrative circular issued by the Registry of the Supreme Court of India.",
            "Supreme Court of India",
            "https://www.sci.gov.in/notices-circulars/",
        ),
        (
            "GAZ-FALLBACK-03",
            "Gazette of India (S.O.): 16th Finance Commission Terms of Reference & State Devolution Notification",
            "Published in the Official Gazette regarding Union-State fiscal devolution grants.",
            "Official Gazette of India (eGazette)",
            "https://egazette.gov.in/",
        ),
        (
            "GAZ-FALLBACK-04",
            "Supreme Court Judgment Digest: Public Procurement Transparency & Judicial Review Thresholds in Infrastructure Tenders",
            "Constitutional & administrative law ruling governing public tender evaluation standards.",
            "Supreme Court of India",
            "https://www.sci.gov.in/notices-circulars/",
        ),
    ]
    return [
        RawSignalItem(
            external_id=eid,
            title=t,
            summary=s,
            source_url=u,
            signal_type="GAZETTE_JUDGMENT",
            ministry_or_agency=m,
            severity_or_tag="LEGAL_GAZETTE",
            published_at=None,
            metadata={"portal": "egazette.gov.in / sci.gov.in", "fallback": True, "is_sample": True, "data_provenance": PROVENANCE_SAMPLE},
        )
        for eid, t, s, m, u in samples
    ]


def scrape_gazette_sc_live(client: PoliteLiveScraper, max_items: int = 20) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    targets = (
        ("https://www.sci.gov.in/notices-circulars/", "https://www.sci.gov.in"),
        ("https://egazette.gov.in/", "https://egazette.gov.in"),
        ("https://www.indiacode.nic.in/", "https://www.indiacode.nic.in"),
    )
    collected: list[RawSignalItem] = []
    last_status: int | None = None
    errors: list[str] = []

    for url, origin in targets:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body:
            try:
                collected.extend(
                    parse_gazette_sc_html_items(
                        resp.body,
                        origin,
                        max_items=max(6, max_items - len(collected)),
                        page_url=resp.url,
                    )
                )
                if len(collected) >= max_items:
                    break
            except Exception as exc:
                errors.append(f"{origin}: {exc}")
        elif resp.error:
            errors.append(f"{origin}: {resp.error}")

    if collected:
        return ("LIVE_HTTP", last_status, collected[:max_items], "; ".join(errors) if errors else None)
    return ("FALLBACK_CACHE", last_status, _fallback_gazette_sc_items(), "; ".join(errors) if errors else None)


# ---------------------------------------------------------------------------
# Registry & Orchestrator (7 Live Civic Portals)
# ---------------------------------------------------------------------------
SCRAPER_REGISTRY: dict[str, ScraperSpec] = {
    "pib_press_releases": ScraperSpec(
        scraper_code="pib_press_releases",
        display_name="PIB Press Releases & Cabinet Decisions",
        portal_url="https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3",
        signal_type="POLICY_RELEASE",
        description="Live RSS scraper for Press Information Bureau Cabinet approvals, Ministry sanctions & ₹ Crore project announcements.",
        runner=scrape_pib_live,
    ),
    "rbi_press_releases": ScraperSpec(
        scraper_code="rbi_press_releases",
        display_name="RBI Sovereign Debt & Monetary Releases",
        portal_url="https://www.rbi.org.in/pressreleases_rss.xml",
        signal_type="RBI_MONETARY_DEBT",
        description="Live RSS scraper for Reserve Bank of India G-Sec/T-Bill/SDL borrowing auctions and monetary policy releases.",
        runner=scrape_rbi_live,
    ),
    "cag_audit_reports": ScraperSpec(
        scraper_code="cag_audit_reports",
        display_name="CAG Performance & Compliance Audits",
        portal_url="https://cag.gov.in/en/audit-report",
        signal_type="CAG_AUDIT_FINDING",
        description="Live HTML scraper for newly tabled Comptroller & Auditor General audit reports with automated red-flag tagging.",
        runner=scrape_cag_live,
    ),
    "dopt_pesb_postings": ScraperSpec(
        scraper_code="dopt_pesb_postings",
        display_name="DoPT Civil List & PESB PSU Board Postings",
        portal_url="https://pesb.gov.in/en/Home/AdvertisVacancy",
        signal_type="POSTING_ORDER",
        description="Live DPDP-scrubbed HTML scraper for DoPT posting circulars and PESB Maharatna/Navratna CPSE board selections.",
        runner=scrape_dopt_pesb_live,
    ),
    "cppp_gem_tenders": ScraperSpec(
        scraper_code="cppp_gem_tenders",
        display_name="CPPP & GeM Live Public Tenders",
        portal_url="https://eprocure.gov.in/cppp/latestactivetendersnew/cpppdata",
        signal_type="TENDER_ALERT",
        description="Live procurement scraper for Central Public Procurement Portal (CPPP) & GeM high-value infrastructure/health bids.",
        runner=scrape_cppp_gem_live,
    ),
    "prs_parliament_bills": ScraperSpec(
        scraper_code="prs_parliament_bills",
        display_name="PRS Legislative Research & Parliament Bills",
        portal_url="https://prsindia.org/billtrack",
        signal_type="PARLIAMENT_BILL",
        description="Live legislative tracker scraping active Parliament Bills, Finance Bills & statutory amendments from PRS BillTrack.",
        runner=scrape_prs_bills_live,
    ),
    "gazette_sc_notices": ScraperSpec(
        scraper_code="gazette_sc_notices",
        display_name="Official Gazette & Supreme Court Notices",
        portal_url="https://www.sci.gov.in/notices-circulars/",
        signal_type="GAZETTE_JUDGMENT",
        description="Live legal scraper for Supreme Court circulars/judgments and Official Gazette of India (eGazette) statutory rules.",
        runner=scrape_gazette_sc_live,
    ),
    "sansad_parliament_qa": ScraperSpec(
        scraper_code="sansad_parliament_qa",
        display_name="Parliamentary Q&A Disclosures (Lok Sabha & Rajya Sabha)",
        portal_url="https://sansad.in/ls/questions/questions-and-answers",
        signal_type="PARLIAMENT_QA",
        description="Phase 10.1 PDF & table scraper for Ministry-signed Lok Sabha & Rajya Sabha answers (vacancies, highway delays, MGNREGA dues) upgrading /workforce & /states/[state] to OFFICIAL.",
        runner=scrape_parliament_qa_live,
    ),
    "cga_monthly_accounts": ScraperSpec(
        scraper_code="cga_monthly_accounts",
        display_name="CGA Live Monthly Union Accounts (cga.nic.in)",
        portal_url="https://cga.nic.in/MonthlyReport/Published/",
        signal_type="CGA_MONTHLY_ACTUAL",
        description="Phase 10.1 live scraper for Controller General of Accounts monthly Union receipts, capex burn vs. BE, and fiscal deficit actuals upgrading /money-flow to OFFICIAL.",
        runner=scrape_cga_accounts_live,
    ),
    "cppp_award_of_contract": ScraperSpec(
        scraper_code="cppp_award_of_contract",
        display_name="CPPP & GeM Award of Contract (AOC)",
        portal_url="https://eprocure.gov.in/epublish/app?page=ResultOfTenders&service=page",
        signal_type="CONTRACT_AWARD",
        description="Phase 10.2 live scraper for Central Public Procurement Portal (CPPP) & GeM contract awards, winning contractors, award values, and single-bidder tracking.",
        runner=scrape_cppp_aoc_live,
    ),
    "debarment_watchlists": ScraperSpec(
        scraper_code="debarment_watchlists",
        display_name="Contractor Debarment & Banning Watchlists (CPPP / GeM / NHAI / Railways)",
        portal_url="https://eprocure.gov.in/epublish/app?page=FrontEndDebarmentList&service=page",
        signal_type="DEBARMENT_ORDER",
        description="Phase 10.2 live scraper for debarred/suspended bidders across CPPP, GeM, NHAI, and Indian Railways cross-wired into contractor risk scores & Watchlist red-flag alerts.",
        runner=scrape_debarment_watchlists_live,
    ),
    "district_works_portals": ScraperSpec(
        scraper_code="district_works_portals",
        display_name="District Public Works (PMGSY / MPLADS / eGramSwaraj)",
        portal_url="https://egramswaraj.gov.in/ongoingActivityReport.do",
        signal_type="DISTRICT_WORK",
        description="Phase 10.3 district-level public works scraper covering PMGSY rural roads (omms.nic.in), MPLADS constituency assets (mplads.gov.in), and eGramSwaraj Panchayat allocations.",
        runner=scrape_district_works_live,
    ),
    "parivesh_clearances": ScraperSpec(
        scraper_code="parivesh_clearances",
        display_name="MoEFCC PARIVESH Clearances (EC / FC / CRZ / Wildlife)",
        portal_url="https://environmentclearance.nic.in/report/transferofecvesting1.aspx",
        signal_type="ENV_CLEARANCE",
        description="Phase 10.3 live scraper for MoEFCC PARIVESH Environmental, Forest, CRZ, and Wildlife clearances with automated stall-day tracking and corridor cross-wiring.",
        runner=scrape_parivesh_clearances_live,
    ),
    "nhai_land_gazettes": ScraperSpec(
        scraper_code="nhai_land_gazettes",
        display_name="NHAI / MoRTH Section 3A & 3D Land Acquisition Gazettes",
        portal_url="https://egazette.gov.in/",
        signal_type="LAND_GAZETTE",
        description="Phase 10.3 live scraper for NH Act Section 3A/3D/3G and RFCTLARR land acquisition gazette notices cross-wired into Clearance -> Land -> Tender -> Capex pipelines.",
        runner=scrape_nhai_land_gazettes_live,
    ),
    "rbi_sdl_gsec_yields": ScraperSpec(
        scraper_code="rbi_sdl_gsec_yields",
        display_name="RBI Weekly SDL & G-Sec Borrowing Yields (rbi.org.in)",
        portal_url="https://www.rbi.org.in/scripts/FS_PressRelease.aspx?fn=2757",
        signal_type="SOVEREIGN_YIELD_AUCTION",
        description="Phase 10.4 live scraper for RBI weekly State Government Securities (SDL/SGS) and Central G-Sec auction cut-off yields, 10Y G-Sec spreads (bps), and bid-cover ratios wired into /money-flow & /states/[state].",
        runner=scrape_rbi_sdl_gsec_yields_live,
    ),
}


def run_live_scraper(
    session: Any,
    scraper_code: str = "all",
    max_items: int = 20,
    *,
    allow_sample: bool | None = None,
    harvest_proofs: bool = False,
    max_proofs_per_signal: int = 3,
) -> list[dict[str, Any]]:
    """Run one or all registered live civic scrapers and persist results + entity_links.

    When a live portal fails, hardcoded ``FALLBACK_CACHE`` sample items are ONLY persisted
    if ``allow_sample_data(allow_sample)`` is True (blocked in production and scheduled runs).
    """
    client = PoliteLiveScraper()
    targets = (
        list(SCRAPER_REGISTRY.values())
        if scraper_code.strip().lower() == "all"
        else [SCRAPER_REGISTRY[scraper_code]]
    )

    results: list[dict[str, Any]] = []
    for spec in targets:
        t0 = time.perf_counter()
        mode, http_status, items, err = spec.runner(client, max_items)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        if mode == "FALLBACK_CACHE" and not allow_sample_data(allow_sample):
            mode = "LIVE_FAILED"
            items = []
            err = err or "Live portal unreachable; sample fallback disabled in this environment."
        res = persist_scraped_batch(
            session,
            scraper_code=spec.scraper_code,
            portal_name=spec.display_name,
            base_url=spec.portal_url,
            mode=mode,
            http_status=http_status,
            items=items,
            duration_ms=elapsed_ms,
            error_message=err,
            harvest_proofs=harvest_proofs,
            max_proofs_per_signal=max_proofs_per_signal,
        )
        results.append(res)
    return results
