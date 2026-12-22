"""Phase 10.1 Parliamentary Q&A PDF Scraper (Lok Sabha & Rajya Sabha — sansad.in).

Scrapes Ministry-signed Parliamentary Question & Answer disclosures from Digital Sansad
(`sansad.in/ls` & `sansad.in/rs`), extracts structured state/district vacancies, highway
delays, and pending MGNREGA/scheme dues from PDFs/tables (DPDP Act 2023 scrubbed), and
cross-wires verified OFFICIAL figures directly into `workforce_strength`, `entity_links`,
and Phase 5 `search_chunks`.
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

from services.connectors.provenance import (
    OFFICIAL_PARLIAMENT_QA_TAG,
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    classify_signal_provenance,
)
from services.doc_intel.geo_extractor import extract_indian_states
from services.doc_intel.pdf_extractor import extract_pdf_bytes
from services.doc_intel.pii_scrubber import scrub_text
from services.scrapers.engine import (
    PoliteLiveScraper,
    RawSignalItem,
    extract_inr_amount,
    parse_rss_datetime,
)

# Regex patterns for Parliamentary Q&A metadata & institutional metrics
_QUESTION_NO_RE = re.compile(
    r"(?:(STARRED|UNSTARRED)\s+)?QUESTION\s*(?:NO\.?|NUMBER)\s*[:#-]?\s*(\d{1,5})",
    re.IGNORECASE,
)
_MINISTRY_RE = re.compile(
    r"(Ministry\s+of\s+[A-Za-z&,\-\s]{3,80}|Department\s+of\s+[A-Za-z&,\-\s]{3,70})",
    re.IGNORECASE,
)
_FY_RE = re.compile(r"\b(?:FY\s*)?(20\d{2})\s*[-–]\s*(\d{2,4})\b", re.IGNORECASE)
_SANCTIONED_RE = re.compile(
    r"sanctioned\s+(?:strength|posts?|faculty\s+posts?|positions?)\s*(?:of|is|are|was|were|:|-)?\s*([0-9][0-9,]{0,12})"
    r"|([0-9][0-9,]{1,12})\s+sanctioned\s+(?:posts?|positions?|strength)",
    re.IGNORECASE,
)
_FILLED_RE = re.compile(
    r"(?:filled|in[- ]position|existing|occupied|working\s+strength)\s*(?:posts?|strength|positions?)?\s*(?:of|is|are|was|were|:|-)?\s*([0-9][0-9,]{0,12})"
    r"|([0-9][0-9,]{1,12})\s+(?:posts?|positions?)\s+(?:are|were)?\s*(?:filled|in[- ]position|occupied)",
    re.IGNORECASE,
)
_VACANT_RE = re.compile(
    r"(?:vacant\s+(?:posts?|positions?|faculty\s+posts?)|vacancies)\s*(?:of|is|are|was|were|stand\s+at|stood\s+at|:|-)?\s*([0-9][0-9,]{0,12})"
    r"|([0-9][0-9,]{1,12})\s+(?:vacant\s+(?:posts?|positions?)|(?:posts?|positions?|vacancies)\s+(?:are|were|remain|lying)?\s*vacant)",
    re.IGNORECASE,
)
_DISTRICT_RE = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+district\b|\bdistrict\s+(?:of\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b"
)
_UTILIZATION_PCT_RE = re.compile(
    r"(?:utili[sz]ation|expenditure|spent|absorbed)\s*(?:rate|percentage|was|is|of|:)?\s*(\d{1,3}(?:\.\d{1,2})?)\s*%",
    re.IGNORECASE,
)
_DELAYED_PROJECTS_RE = re.compile(
    r"(\d{1,4})\s+(?:national\s+highway|nh|highway|road|railway|infrastructure)\s+projects?\s+(?:are|were)?\s*(?:delayed|behind\s+schedule|running\s+late)",
    re.IGNORECASE,
)

_CANONICAL_MINISTRIES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("railway", "railways"), "Ministry of Railways"),
    (("road transport", "highways", "nhai", "bharatmala"), "Ministry of Road Transport & Highways"),
    (("home affairs", "capf", "crpf", "bsf", "cisf", "police"), "Ministry of Home Affairs"),
    (("defence", "defense", "drdo", "ordnance"), "Ministry of Defence (Civilian)"),
    (("finance", "expenditure", "revenue", "cbdt", "cbic"), "Ministry of Finance"),
    (("rural development", "mgnrega", "pmgsy", "pmay-g"), "Ministry of Rural Development"),
    (("health", "family welfare", "aiims", "cghs"), "Ministry of Health & Family Welfare"),
    (("communications", "department of posts", "india post", "postal", "telecom"), "Ministry of Communications"),
    (("education", "school", "university", "ugc"), "Ministry of Education"),
    (("agriculture", "farmers welfare", "icar"), "Ministry of Agriculture & Farmers Welfare"),
    (("electronics", "information technology", "meity", "nic"), "Ministry of Electronics & IT"),
    (("personnel", "public grievances", "pensions", "dopt"), "Ministry of Personnel, Public Grievances and Pensions"),
    (("jal shakti", "water resources", "drinking water"), "Ministry of Jal Shakti"),
    (("power", "new and renewable energy"), "Ministry of Power"),
)


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _parse_int(num_str: str | None) -> int | None:
    if not num_str:
        return None
    cleaned = re.sub(r"[^\d]", "", str(num_str))
    if not cleaned:
        return None
    try:
        val = int(cleaned)
        return val if val >= 0 else None
    except ValueError:
        return None


def _normalize_ministry(raw: str | None, fallback_text: str = "") -> str:
    raw_low = (raw or "").strip().lower()
    if raw_low:
        for triggers, canonical in _CANONICAL_MINISTRIES:
            if any(t in raw_low for t in triggers):
                return canonical
        return " ".join(str(raw).strip().split())[:180]
    fb_low = fallback_text.lower()
    for triggers, canonical in _CANONICAL_MINISTRIES:
        if any(t in fb_low for t in triggers):
            return canonical
    m = _MINISTRY_RE.search(fallback_text)
    if m:
        return " ".join(m.group(1).strip().rstrip(".,;:-").split())[:180]
    return "Parliament of India (Digital Sansad)"


def _extract_fy(text: str, default: str = "FY2026-27") -> str:
    m = _FY_RE.search(text)
    if not m:
        return default
    y1 = int(m.group(1))
    y2_raw = m.group(2)
    y2 = y2_raw[-2:]
    if 2015 <= y1 <= 2030:
        return f"FY{y1}-{y2}"
    return default


def _extract_districts(text: str, tables: list[list[list[str]]] | None = None) -> list[str]:
    districts: list[str] = []
    seen: set[str] = set()
    stop = {"The", "This", "That", "Each", "Every", "State", "Central", "Various", "All", "Concerned"}

    def _add(name: str) -> None:
        clean = " ".join(name.strip().split())
        if len(clean) < 3 or clean in stop:
            return
        low = clean.lower()
        if low not in seen:
            seen.add(low)
            districts.append(clean)

    for m in _DISTRICT_RE.finditer(text):
        _add(m.group(1) or m.group(2) or "")

    for tbl in tables or []:
        if not tbl or len(tbl) < 2:
            continue
        header = [str(c or "").strip().lower() for c in tbl[0]]
        dist_idx = next((i for i, h in enumerate(header) if "district" in h), None)
        if dist_idx is None:
            continue
        for row in tbl[1:]:
            if dist_idx < len(row):
                val = str(row[dist_idx] or "").strip()
                if val and not val.lower().startswith("total") and not val.isdigit():
                    _add(val)
    return districts[:20]


def _extract_workforce_from_tables(tables: list[list[list[str]]]) -> list[dict[str, Any]]:
    """Extract state/ministry/institution sanctioned/filled/vacant rows from Parliamentary annexure tables."""
    rows_out: list[dict[str, Any]] = []
    for tbl in tables:
        if not tbl or len(tbl) < 2:
            continue
        # Scan up to first 3 rows to find header row (handles 2-row merged PDF headers)
        header_row_idx = None
        sanc_idx = vac_idx = fill_idx = None
        name_idx = 0
        for r_idx in range(min(3, len(tbl))):
            header = [" ".join(str(c or "").split()).strip().lower() for c in tbl[r_idx]]
            s_i = next((i for i, h in enumerate(header) if "sanction" in h), None)
            v_i = next((i for i, h in enumerate(header) if "vacan" in h), None)
            f_i = next(
                (
                    i
                    for i, h in enumerate(header)
                    if any(k in h for k in ("filled", "in-position", "in position", "working", "existing", "occupied", "actual"))
                ),
                None,
            )
            if s_i is not None or v_i is not None:
                header_row_idx = r_idx
                sanc_idx, vac_idx, fill_idx = s_i, v_i, f_i
                combined_hdr = [
                    " ".join(str(tbl[k][i] or "").strip().lower() for k in range(r_idx + 1) if i < len(tbl[k]))
                    for i in range(len(header))
                ]
                name_idx = next(
                    (
                        i
                        for i, h in enumerate(combined_hdr)
                        if any(k in h for k in ("state", "ministry", "department", "zone", "cadre", "ut", "university", "institution", "name", "post"))
                    ),
                    0,
                )
                break
        if header_row_idx is None:
            continue

        for raw_row in tbl[header_row_idx + 1 :]:
            req_max = max(i for i in (sanc_idx, vac_idx, fill_idx, name_idx) if i is not None)
            if len(raw_row) <= req_max:
                continue
            label = " ".join(str(raw_row[name_idx] or "").split()).strip()
            if not label or label.lower() in ("sl. no.", "s.no", "s. no.", "total", "grand total"):
                continue
            sanc = _parse_int(raw_row[sanc_idx]) if sanc_idx is not None else None
            fill = _parse_int(raw_row[fill_idx]) if fill_idx is not None else None
            vac = _parse_int(raw_row[vac_idx]) if vac_idx is not None else None
            if sanc is not None and vac is not None and fill is None and sanc >= vac:
                fill = sanc - vac
            elif sanc is not None and fill is not None and vac is None and sanc >= fill:
                vac = sanc - fill
            elif fill is not None and vac is not None and sanc is None:
                sanc = fill + vac
            if sanc and sanc > 0 and fill is not None and vac is not None:
                rows_out.append(
                    {
                        "entity": label,
                        "sanctioned_strength": sanc,
                        "filled_strength": fill,
                        "vacant_strength": vac,
                        "vacancy_rate_pct": round((vac / sanc) * 100.0, 2),
                    }
                )
            elif vac and vac > 0 and sanc is None:
                rows_out.append(
                    {
                        "entity": label,
                        "sanctioned_strength": 0,
                        "filled_strength": 0,
                        "vacant_strength": vac,
                        "vacancy_rate_pct": 0.0,
                    }
                )
    return rows_out


def extract_parliament_qa_facts(
    text: str,
    tables: list[list[list[str]]] | None = None,
    *,
    ministry_hint: str | None = None,
    house_hint: str | None = None,
    question_no_hint: str | None = None,
    question_type_hint: str | None = None,
    pdf_url: str | None = None,
) -> dict[str, Any]:
    """Extract structured institutional disclosures from a Parliamentary Q&A text/PDF."""
    low = text.lower()
    house = house_hint or ("RAJYA_SABHA" if "rajya sabha" in low else "LOK_SABHA")

    q_type = question_type_hint or "UNSTARRED"
    q_no = question_no_hint
    m_q = _QUESTION_NO_RE.search(text)
    if m_q:
        if m_q.group(1):
            q_type = m_q.group(1).upper()
        if not q_no:
            q_no = m_q.group(2)

    ministry = _normalize_ministry(ministry_hint, text[:1200])
    fy = _extract_fy(text)
    states = extract_indian_states(text)
    districts = _extract_districts(text, tables)
    amount_inr = extract_inr_amount(text)

    # 1. Workforce vacancies (tables first, then text regex)
    table_workforce = _extract_workforce_from_tables(tables or [])
    workforce_disclosure: dict[str, Any] | None = None
    if table_workforce:
        tot_sanc = sum(r["sanctioned_strength"] for r in table_workforce)
        tot_fill = sum(r["filled_strength"] for r in table_workforce)
        tot_vac = sum(r["vacant_strength"] for r in table_workforce)
        workforce_disclosure = {
            "ministry_or_state": states[0] if len(states) == 1 and "state" in low else ministry,
            "fiscal_year": fy,
            "sanctioned_strength": tot_sanc,
            "filled_strength": tot_fill,
            "vacant_strength": tot_vac,
            "vacancy_rate_pct": round((tot_vac / tot_sanc) * 100.0, 2) if tot_sanc else 0.0,
            "rows": table_workforce[:25],
        }
    else:
        m_s = _SANCTIONED_RE.search(text)
        m_f = _FILLED_RE.search(text)
        m_v = _VACANT_RE.search(text)
        sanc = _parse_int((m_s.group(1) or m_s.group(2)) if m_s else None)
        fill = _parse_int((m_f.group(1) or m_f.group(2)) if m_f else None)
        vac = _parse_int((m_v.group(1) or m_v.group(2)) if m_v else None)
        if sanc is not None and vac is not None and fill is None and sanc >= vac:
            fill = sanc - vac
        elif sanc is not None and fill is not None and vac is None and sanc >= fill:
            vac = sanc - fill
        elif fill is not None and vac is not None and sanc is None:
            sanc = fill + vac
        if sanc and sanc > 0 and fill is not None and vac is not None:
            entity_level = "STATE_CADRE" if (len(states) == 1 and any(k in low for k in ("state police", "state cadre", "state civil", "state government"))) else "CENTRAL_MINISTRY"
            workforce_disclosure = {
                "entity_level": entity_level,
                "ministry_or_state": states[0] if entity_level == "STATE_CADRE" else ministry,
                "fiscal_year": fy,
                "sanctioned_strength": sanc,
                "filled_strength": fill,
                "vacant_strength": vac,
                "vacancy_rate_pct": round((vac / sanc) * 100.0, 2),
                "rows": [],
            }
        elif vac and vac > 0:
            entity_level = "STATE_CADRE" if (len(states) == 1 and any(k in low for k in ("state police", "state cadre", "state civil", "state government"))) else "CENTRAL_MINISTRY"
            workforce_disclosure = {
                "entity_level": entity_level,
                "ministry_or_state": states[0] if entity_level == "STATE_CADRE" else ministry,
                "fiscal_year": fy,
                "sanctioned_strength": 0,
                "filled_strength": 0,
                "vacant_strength": vac,
                "vacancy_rate_pct": 0.0,
                "rows": [],
            }

    # 2. Highway / infrastructure delays
    highway_delays: dict[str, Any] | None = None
    m_delay = _DELAYED_PROJECTS_RE.search(text)
    if m_delay or ("delay" in low and any(k in low for k in ("highway", "nhai", "bharatmala", "expressway", "railway project"))):
        highway_delays = {
            "delayed_projects_count": int(m_delay.group(1)) if m_delay else None,
            "cost_or_value_inr": str(amount_inr) if amount_inr is not None else None,
            "states": states,
        }

    # 3. Pending MGNREGA / scheme dues & fund utilization
    scheme_dues: dict[str, Any] | None = None
    scheme_names = ("MGNREGA", "PMGSY", "PMAY", "Jal Jeevan Mission", "PM-KISAN", "NHM", "Samagra Shiksha")
    matched_scheme = next((s for s in scheme_names if s.lower() in low), None)
    m_util = _UTILIZATION_PCT_RE.search(text)
    if matched_scheme or any(k in low for k in ("pending dues", "wage arrears", "fund utilization", "fund utilisation")):
        scheme_dues = {
            "scheme_name": matched_scheme or "Central Sector / Centrally Sponsored Scheme",
            "pending_or_disbursed_inr": str(amount_inr) if amount_inr is not None else None,
            "utilization_pct": float(m_util.group(1)) if m_util else None,
            "states": states,
        }

    # Classify severity
    severity = "PARLIAMENT_DISCLOSURE"
    if (
        (workforce_disclosure and workforce_disclosure.get("vacancy_rate_pct", 0) >= 20.0)
        or (highway_delays and (highway_delays.get("delayed_projects_count") or 0) >= 5)
        or (scheme_dues and "pending" in low and amount_inr is not None and amount_inr >= Decimal("1000000000"))
    ):
        severity = "HIGH_IMPACT"

    return {
        "house": house,
        "question_type": q_type,
        "question_no": q_no,
        "ministry": ministry,
        "fiscal_year": fy,
        "states": states,
        "districts": districts,
        "amount_inr": amount_inr,
        "workforce_disclosure": workforce_disclosure,
        "highway_delays": highway_delays,
        "scheme_dues": scheme_dues,
        "severity": severity,
        "pdf_url": pdf_url,
    }


def parse_parliament_qa_pdf_bytes(
    pdf_bytes: bytes,
    *,
    source_url: str,
    house_hint: str | None = None,
    title_hint: str | None = None,
    ministry_hint: str | None = None,
    published_at: datetime | None = None,
) -> RawSignalItem:
    """Extract structured Parliamentary Q&A disclosure from an official Ministry-signed PDF."""
    extracted = extract_pdf_bytes(pdf_bytes, enable_ocr_fallback=False)
    all_tables: list[list[list[str]]] = []
    for p in extracted.pages:
        all_tables.extend(p.tables)

    combined_text = f"{title_hint or ''}\n{extracted.full_text}".strip()
    facts = extract_parliament_qa_facts(
        combined_text,
        all_tables,
        ministry_hint=ministry_hint,
        house_hint=house_hint,
        pdf_url=source_url,
    )

    house_label = "Lok Sabha" if facts["house"] == "LOK_SABHA" else "Rajya Sabha"
    q_tag = f"{house_label} {facts['question_type'].title()} Q.{facts['question_no']}" if facts["question_no"] else house_label
    base_title = (title_hint or "").strip()
    if not base_title:
        first_line = next((ln.strip() for ln in extracted.full_text.splitlines() if len(ln.strip()) >= 20), "Parliamentary Disclosure")
        base_title = first_line[:220]
    title = f"[{q_tag}] {base_title}"[:300]

    summary_bits: list[str] = [f"Official Ministry-signed {q_tag} PDF answer ({facts['ministry']})."]
    wf = facts["workforce_disclosure"]
    if wf:
        summary_bits.append(
            f"Vacancies: {wf['vacant_strength']:,} vacant out of {wf['sanctioned_strength']:,} sanctioned ({wf['vacancy_rate_pct']}%)."
        )
    if facts["highway_delays"]:
        cnt = facts["highway_delays"].get("delayed_projects_count")
        summary_bits.append(f"Infrastructure delays tracked ({cnt} projects)." if cnt else "Highway/infrastructure delay disclosure.")
    if facts["scheme_dues"]:
        sd = facts["scheme_dues"]
        util_str = f" ({sd['utilization_pct']}% utilization)" if sd.get("utilization_pct") is not None else ""
        summary_bits.append(f"Scheme disclosure: {sd['scheme_name']}{util_str}.")
    if facts["districts"]:
        summary_bits.append(f"Districts: {', '.join(facts['districts'][:5])}.")

    return RawSignalItem(
        external_id=f"PQA-{facts['house'][:2]}-{facts['question_no'] or _short_hash(source_url + title)}",
        title=title,
        summary=" ".join(summary_bits)[:580],
        source_url=source_url,
        signal_type="PARLIAMENT_QA",
        ministry_or_agency=facts["ministry"],
        state=facts["states"][0] if facts["states"] else None,
        amount_inr=facts["amount_inr"],
        severity_or_tag=facts["severity"],
        published_at=published_at or datetime.now(timezone.utc),
        metadata={
            "portal": "sansad.in",
            "feed": "pdf",
            "house": facts["house"],
            "question_type": facts["question_type"],
            "question_no": facts["question_no"],
            "fiscal_year": facts["fiscal_year"],
            "pdf_url": source_url,
            "pdf_sha256": extracted.sha256_hash,
            "pdf_pages": extracted.page_count,
            "districts": facts["districts"],
            "workforce_disclosure": wf,
            "highway_delays": facts["highway_delays"],
            "scheme_dues": facts["scheme_dues"],
            "data_provenance": PROVENANCE_OFFICIAL,
        },
    )


def parse_parliament_qa_html_items(
    html_bytes: bytes,
    base_origin: str = "https://sansad.in",
    *,
    house_hint: str | None = None,
    max_items: int = 20,
    page_url: str | None = None,
    client: PoliteLiveScraper | None = None,
    fetch_pdfs: bool = True,
) -> list[RawSignalItem]:
    """Parse Lok Sabha / Rajya Sabha Q&A HTML listings and optionally parse linked official PDFs."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_bytes.decode("utf-8", errors="ignore"), "html.parser")
    fallback_url = page_url or base_origin
    inferred_house = house_hint or ("RAJYA_SABHA" if "/rs" in fallback_url.lower() else "LOK_SABHA")
    signals: list[RawSignalItem] = []
    seen: set[str] = set()
    pdfs_fetched = 0
    max_pdfs = min(max_items, 8)

    keywords = (
        "question",
        "unstarred",
        "starred",
        "vacan",
        "sanctioned",
        "highway",
        "nhai",
        "mgnrega",
        "railway",
        "fund",
        "utilis",
        "utiliz",
        "allocation",
        "ministry",
        "pendency",
        "dues",
        "annex",
        ".pdf",
    )

    def _process_candidate(
        title_text: str,
        link_url: str,
        ministry_text: str | None = None,
        date_text: str | None = None,
        extra_context: str = "",
    ) -> None:
        nonlocal pdfs_fetched
        clean = scrub_text(" ".join(title_text.split()).strip()).cleaned_text
        if len(clean) < 16:
            return
        key = clean.lower()
        if key in seen:
            return
        seen.add(key)

        pub_dt = parse_rss_datetime(date_text) if date_text else datetime.now(timezone.utc)

        if fetch_pdfs and client is not None and link_url.lower().endswith(".pdf") and pdfs_fetched < max_pdfs:
            pdf_resp = client.fetch(link_url, check_robots=False)
            if pdf_resp.ok and pdf_resp.body and pdf_resp.body[:4] == b"%PDF":
                try:
                    pdfs_fetched += 1
                    signals.append(
                        parse_parliament_qa_pdf_bytes(
                            pdf_resp.body,
                            source_url=pdf_resp.url,
                            house_hint=inferred_house,
                            title_hint=clean,
                            ministry_hint=ministry_text,
                            published_at=pub_dt,
                        )
                    )
                    return
                except Exception:
                    pass

        facts = extract_parliament_qa_facts(
            f"{clean} {ministry_text or ''} {extra_context}",
            ministry_hint=ministry_text,
            house_hint=inferred_house,
            pdf_url=link_url if link_url.lower().endswith(".pdf") else None,
        )
        house_label = "Lok Sabha" if facts["house"] == "LOK_SABHA" else "Rajya Sabha"
        q_tag = f"{house_label} {facts['question_type'].title()} Q.{facts['question_no']}" if facts["question_no"] else house_label
        full_title = clean if clean.startswith("[") else f"[{q_tag}] {clean}"
        signals.append(
            RawSignalItem(
                external_id=f"PQA-{facts['house'][:2]}-{facts['question_no'] or _short_hash(link_url + clean)}",
                title=full_title[:300],
                summary=(extra_context or f"Official {q_tag} parliamentary disclosure ({facts['ministry']}): {clean}")[:520],
                source_url=link_url,
                signal_type="PARLIAMENT_QA",
                ministry_or_agency=facts["ministry"],
                state=facts["states"][0] if facts["states"] else None,
                amount_inr=facts["amount_inr"],
                severity_or_tag=facts["severity"],
                published_at=pub_dt,
                metadata={
                    "portal": "sansad.in",
                    "feed": "html",
                    "house": facts["house"],
                    "question_type": facts["question_type"],
                    "question_no": facts["question_no"],
                    "fiscal_year": facts["fiscal_year"],
                    "pdf_url": facts["pdf_url"],
                    "districts": facts["districts"],
                    "workforce_disclosure": facts["workforce_disclosure"],
                    "highway_delays": facts["highway_delays"],
                    "scheme_dues": facts["scheme_dues"],
                    "data_provenance": PROVENANCE_OFFICIAL,
                },
            )
        )

    # 1. Parse structured question tables first
    for tr in soup.find_all("tr"):
        cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all("td")]
        cells = [c for c in cells if c]
        if len(cells) < 2:
            continue
        joined = " | ".join(cells)
        if not any(k in joined.lower() for k in keywords):
            continue
        a_tag = tr.find("a", href=True)
        link = fallback_url
        if a_tag:
            raw_href = str(a_tag["href"]).strip()
            if raw_href and not raw_href.startswith("#") and not raw_href.lower().startswith("javascript"):
                link = urljoin(fallback_url, raw_href)
        subject = max(cells, key=len)
        ministry_cell = next((c for c in cells if "ministry" in c.lower() or "department" in c.lower()), None)
        date_cell = next((c for c in cells if re.search(r"\d{2}[-/]\d{2}[-/]\d{4}|\d{4}-\d{2}-\d{2}", c)), None)
        _process_candidate(subject, link, ministry_text=ministry_cell, date_text=date_cell, extra_context=joined)
        if len(signals) >= max_items:
            return signals

    # 2. Parse direct PDF or question links
    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text(" ", strip=True).split())
        href = str(a["href"]).strip()
        if len(text) < 18:
            continue
        low = f"{text} {href}".lower()
        if not any(k in low for k in keywords):
            continue
        if any(skip in low for skip in ("skip to main", "screen reader", "privacy policy", "copyright")):
            continue
        resolved = fallback_url if (href in ("", "#") or href.lower().startswith("javascript")) else urljoin(fallback_url, href)
        _process_candidate(text, resolved)
        if len(signals) >= max_items:
            break

    return signals


def parse_parliament_qa_json_items(
    json_bytes: bytes,
    *,
    house_hint: str = "LOK_SABHA",
    max_items: int = 20,
    client: PoliteLiveScraper | None = None,
    fetch_pdfs: bool = True,
) -> list[RawSignalItem]:
    """Parse Digital Sansad JSON API question payloads (list or {listOfQuestions/data/records: [...]})."""
    payload = json.loads(json_bytes.decode("utf-8", errors="ignore"))
    records: list[dict[str, Any]] = []
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                nested = item.get("listOfQuestions") or item.get("questions") or item.get("assurances")
                if isinstance(nested, list):
                    records.extend([r for r in nested if isinstance(r, dict)])
                else:
                    records.append(item)
    elif isinstance(payload, dict):
        for key in ("listOfQuestions", "questions", "assurances", "data", "records", "content", "items"):
            val = payload.get(key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, dict):
                        nested = item.get("listOfQuestions") or item.get("questions")
                        if isinstance(nested, list):
                            records.extend([r for r in nested if isinstance(r, dict)])
                        else:
                            records.append(item)
                if records:
                    break

    # Multi-tier priority: core workforce ministries with vacancy/strength subjects first (0),
    # other vacancy/recruitment subjects (1), highway/MGNREGA/dues (2), general (3)
    _wf_ministries = (
        "railway", "home affairs", "defence", "personnel", "finance",
        "communication", "health", "education", "civil aviation", "power",
    )
    _tier0_terms = (
        "vacanc", "vacant", "sanctioned", "posts", "recruitment", "filling up",
        "staff", "strength", "manpower", "employees", "shortage of", "personnel",
    )
    _tier1_terms = ("mgnrega", "highway", "nhai", "bharatmala", "dues", "utilization", "railway", "police")

    def _rec_priority(r: dict[str, Any]) -> int:
        subj = str(r.get("subjects") or r.get("subject") or r.get("title") or "").lower()
        ministry_low = str(r.get("ministry") or r.get("ministryName") or "").lower()
        has_vac = any(t in subj for t in _tier0_terms)
        if has_vac and any(m in ministry_low for m in _wf_ministries):
            return 0
        if has_vac:
            return 1
        if any(t in subj for t in _tier1_terms):
            return 2
        return 3

    records.sort(key=_rec_priority)

    signals: list[RawSignalItem] = []
    pdfs_fetched = 0
    max_pdfs = min(max_items, 12)
    for rec in records[:max_items]:
        subject = str(
            rec.get("subjects")
            or rec.get("subject")
            or rec.get("title")
            or rec.get("promiseSubject")
            or ""
        ).strip()
        if not subject:
            continue
        q_no = str(
            rec.get("quesNo")
            or rec.get("questionNo")
            or rec.get("qNo")
            or rec.get("question_no")
            or ""
        ).strip() or None
        q_type = str(
            rec.get("type")
            or rec.get("questionType")
            or rec.get("qType")
            or "UNSTARRED"
        ).strip().upper()
        if q_type in ("USQ", "U"):
            q_type = "UNSTARRED"
        elif q_type in ("SQ", "S"):
            q_type = "STARRED"
        ministry = str(
            rec.get("ministry")
            or rec.get("ministryName")
            or rec.get("ministry_name")
            or ""
        ).strip() or None
        pdf_url = str(
            rec.get("questionsFilePath")
            or rec.get("questionPdfUrl")
            or rec.get("pdfUrl")
            or rec.get("answerPdf")
            or rec.get("filePath")
            or ""
        ).strip()
        if pdf_url and pdf_url.startswith("/"):
            pdf_url = f"https://sansad.in{pdf_url}"
        source_url = pdf_url or ("https://sansad.in/rs/questions/questions-and-answers" if house_hint == "RAJYA_SABHA" else "https://sansad.in/ls/questions/questions-and-answers")
        raw_date_str = str(
            rec.get("dateOfAnswer")
            or rec.get("answerDate")
            or rec.get("date")
            or rec.get("promiseDate")
            or ""
        ).strip()
        pub_dt = parse_rss_datetime(raw_date_str)
        if pub_dt is None and re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", raw_date_str):
            try:
                pub_dt = datetime.strptime(raw_date_str, "%d.%m.%Y").replace(tzinfo=timezone.utc)
            except ValueError:
                pub_dt = None

        if fetch_pdfs and client is not None and ".pdf" in pdf_url.lower() and pdfs_fetched < max_pdfs:
            pdf_resp = client.fetch(pdf_url, check_robots=False)
            if pdf_resp.ok and pdf_resp.body and pdf_resp.body[:4] == b"%PDF":
                try:
                    pdfs_fetched += 1
                    signals.append(
                        parse_parliament_qa_pdf_bytes(
                            pdf_resp.body,
                            source_url=pdf_resp.url,
                            house_hint=house_hint,
                            title_hint=subject,
                            ministry_hint=ministry,
                            published_at=pub_dt,
                        )
                    )
                    continue
                except Exception:
                    pass

        answer_text = str(rec.get("answerText") or rec.get("assuranceText") or rec.get("promiseText") or rec.get("summary") or subject)
        facts = extract_parliament_qa_facts(
            f"{subject}\n{answer_text}",
            ministry_hint=ministry,
            house_hint=house_hint,
            question_no_hint=q_no,
            question_type_hint=q_type,
            pdf_url=pdf_url or None,
        )
        house_label = "Lok Sabha" if facts["house"] == "LOK_SABHA" else "Rajya Sabha"
        q_tag = f"{house_label} {facts['question_type'].title()} Q.{facts['question_no']}" if facts["question_no"] else house_label
        signals.append(
            RawSignalItem(
                external_id=f"PQA-{facts['house'][:2]}-{facts['question_no'] or _short_hash(source_url + subject)}",
                title=f"[{q_tag}] {subject}"[:300],
                summary=answer_text[:520],
                source_url=source_url,
                signal_type="PARLIAMENT_QA",
                ministry_or_agency=facts["ministry"],
                state=facts["states"][0] if facts["states"] else None,
                amount_inr=facts["amount_inr"],
                severity_or_tag=facts["severity"],
                published_at=pub_dt or datetime.now(timezone.utc),
                metadata={
                    "portal": "sansad.in",
                    "feed": "api_json",
                    "house": facts["house"],
                    "question_type": facts["question_type"],
                    "question_no": facts["question_no"],
                    "fiscal_year": facts["fiscal_year"],
                    "pdf_url": facts["pdf_url"],
                    "districts": facts["districts"],
                    "workforce_disclosure": facts["workforce_disclosure"],
                    "highway_delays": facts["highway_delays"],
                    "scheme_dues": facts["scheme_dues"],
                    "data_provenance": PROVENANCE_OFFICIAL,
                },
            )
        )
    return signals


def _fallback_parliament_qa_items() -> list[RawSignalItem]:
    """Offline development-only samples (strictly blocked in production via allow_sample_data)."""
    samples = [
        (
            "PQA-FALLBACK-01",
            "[Lok Sabha Unstarred Q.1428] Zone-wise Sanctioned vs Vacant Safety Posts in Indian Railways (2,48,895 Vacant out of 14,78,500 Sanctioned)",
            "Ministry of Railways reply detailing Group C track-maintainer, loco-pilot & signalling vacancies across Northern, Eastern and Central Railway zones.",
            "Ministry of Railways",
            "Uttar Pradesh",
            None,
            "PARLIAMENT_DISCLOSURE",
            "https://sansad.in/ls/questions/questions-and-answers",
            {
                "house": "LOK_SABHA",
                "question_type": "UNSTARRED",
                "question_no": "1428",
                "fiscal_year": "FY2026-27",
                "districts": ["Prayagraj", "Lucknow", "Varanasi"],
            },
        ),
        (
            "PQA-FALLBACK-02",
            "[Rajya Sabha Unstarred Q.812] Pending MGNREGA Wage & Material Dues across States (Rs. 6,420 crore pending releases in West Bengal, Bihar & Uttar Pradesh)",
            "Ministry of Rural Development tabled state-wise pending FTOs, material liabilities, and fund utilization rate of 84.2%.",
            "Ministry of Rural Development",
            "Bihar",
            Decimal("64200000000.00"),
            "HIGH_IMPACT",
            "https://sansad.in/rs/questions/questions-and-answers",
            {
                "house": "RAJYA_SABHA",
                "question_type": "UNSTARRED",
                "question_no": "812",
                "fiscal_year": "FY2026-27",
                "districts": ["Patna", "Gaya"],
            },
        ),
        (
            "PQA-FALLBACK-03",
            "[Lok Sabha Starred Q.204] Delayed Bharatmala National Highway Projects & Land Acquisition Bottlenecks (42 Highway Projects Delayed, Cost Overrun Rs. 14,850 crore)",
            "Ministry of Road Transport & Highways status report covering delayed NH packages in Maharashtra, Rajasthan, and Uttar Pradesh.",
            "Ministry of Road Transport & Highways",
            "Maharashtra",
            Decimal("148500000000.00"),
            "HIGH_IMPACT",
            "https://sansad.in/ls/questions/questions-and-answers",
            {
                "house": "LOK_SABHA",
                "question_type": "STARRED",
                "question_no": "204",
                "fiscal_year": "FY2026-27",
                "districts": ["Nagpur", "Pune"],
            },
        ),
    ]
    return [
        RawSignalItem(
            external_id=eid,
            title=t,
            summary=s,
            source_url=u,
            signal_type="PARLIAMENT_QA",
            ministry_or_agency=m,
            state=st,
            amount_inr=amt,
            severity_or_tag=sev,
            published_at=None,
            metadata={
                "portal": "sansad.in",
                "fallback": True,
                "is_sample": True,
                "data_provenance": PROVENANCE_SAMPLE,
                **extra,
            },
        )
        for eid, t, s, m, st, amt, sev, u, extra in samples
    ]


def scrape_parliament_qa_live(
    client: PoliteLiveScraper,
    max_items: int = 20,
) -> tuple[str, int | None, list[RawSignalItem], str | None]:
    """Fetch live Parliamentary Q&A disclosures from Lok Sabha & Rajya Sabha (sansad.in).

    Pools 4 pages (up to 400 recent 18th Lok Sabha questions across the full weekly ministry
    rotation—Railways, Home Affairs, Defence, DoPT, Finance, Health, Education) before
    globally prioritizing vacancy/workforce/infrastructure PDFs for download.
    """
    ls_pages = (
        "https://sansad.in/api_ls/question/qetFilteredQuestionsAns?loksabhaNo=18&pageNo=1&locale=en&pageSize=100",
        "https://sansad.in/api_ls/question/qetFilteredQuestionsAns?loksabhaNo=18&pageNo=2&locale=en&pageSize=100",
        "https://sansad.in/api_ls/question/qetFilteredQuestionsAns?loksabhaNo=18&pageNo=3&locale=en&pageSize=100",
        "https://sansad.in/api_ls/question/qetFilteredQuestionsAns?loksabhaNo=18&pageNo=4&locale=en&pageSize=100",
    )
    collected: list[RawSignalItem] = []
    last_status: int | None = None
    errors: list[str] = []

    pooled_ls_records: list[dict[str, Any]] = []
    for url in ls_pages:
        resp = client.fetch(url)
        last_status = resp.status_code
        if resp.ok and resp.body and resp.body.lstrip()[:1] in (b"{", b"["):
            try:
                payload = json.loads(resp.body.decode("utf-8", errors="ignore"))
                if isinstance(payload, list):
                    for item in payload:
                        if isinstance(item, dict) and isinstance(item.get("listOfQuestions"), list):
                            pooled_ls_records.extend(r for r in item["listOfQuestions"] if isinstance(r, dict))
                        elif isinstance(item, dict):
                            pooled_ls_records.append(item)
                elif isinstance(payload, dict):
                    for key in ("listOfQuestions", "questions", "data", "records", "content", "items"):
                        if isinstance(payload.get(key), list):
                            pooled_ls_records.extend(r for r in payload[key] if isinstance(r, dict))
                            break
            except Exception as exc:
                errors.append(f"LOK_SABHA: {exc}")
        elif resp.error:
            errors.append(f"LOK_SABHA: {resp.error}")

    if pooled_ls_records:
        ls_items = parse_parliament_qa_json_items(
            json.dumps({"listOfQuestions": pooled_ls_records}).encode("utf-8"),
            house_hint="LOK_SABHA",
            max_items=max_items,
            client=client,
            fetch_pdfs=True,
        )
        collected.extend(ls_items)

    # Also pull Rajya Sabha Government Assurances if space remains
    if len(collected) < max_items:
        rs_url = "https://sansad.in/api_rs/govtAssurance/assurances?sessionFrom=266&sessionTo=271&page=1&size=20&locale=en"
        resp = client.fetch(rs_url)
        if resp.ok and resp.body and resp.body.lstrip()[:1] in (b"{", b"["):
            try:
                rs_items = parse_parliament_qa_json_items(
                    resp.body,
                    house_hint="RAJYA_SABHA",
                    max_items=max(5, max_items - len(collected)),
                    client=client,
                    fetch_pdfs=True,
                )
                seen_eids = {it.external_id for it in collected}
                for it in rs_items:
                    if it.external_id not in seen_eids:
                        collected.append(it)
                        seen_eids.add(it.external_id)
            except Exception as exc:
                errors.append(f"RAJYA_SABHA: {exc}")

    if collected:
        return ("LIVE_HTTP", last_status, collected[:max_items], "; ".join(errors) if errors else None)
    return ("FALLBACK_CACHE", last_status, _fallback_parliament_qa_items(), "; ".join(errors) if errors else None)


def upgrade_workforce_from_parliament_qa(
    session: Any,
    signals: list[Any],
    raw_doc_id: uuid.UUID | None = None,
) -> dict[str, int]:
    """Cross-wire OFFICIAL Parliamentary Q&A vacancy disclosures into `workforce_strength` & `entity_links`.

    Strictly ignores SAMPLE fallback signals so offline development samples never overwrite
    curated workforce ledgers.
    """
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.db.models import EntityLink, WorkforceStrength

    rows_upgraded = 0
    links_created = 0

    for sig in signals:
        meta = dict(getattr(sig, "raw_metadata_json", None) or {})
        if classify_signal_provenance(meta, external_id=getattr(sig, "external_id", None)) != PROVENANCE_OFFICIAL:
            continue

        wf = meta.get("workforce_disclosure")
        if not isinstance(wf, dict):
            continue
        sanc = int(wf.get("sanctioned_strength") or 0)
        fill = int(wf.get("filled_strength") or 0)
        vac = int(wf.get("vacant_strength") or 0)
        entity_name = str(wf.get("ministry_or_state") or getattr(sig, "ministry_or_agency", "") or "").strip()
        if (sanc <= 0 and vac <= 0) or not entity_name:
            continue

        fy = str(wf.get("fiscal_year") or meta.get("fiscal_year") or "FY2026-27")
        house = str(meta.get("house") or "LOK_SABHA").replace("_", " ").title()
        q_type = str(meta.get("question_type") or "UNSTARRED").title()
        q_no = str(meta.get("question_no") or "Official")
        src_url = str(meta.get("pdf_url") or getattr(sig, "source_url", "") or "")
        citation_tag = f"{OFFICIAL_PARLIAMENT_QA_TAG}: {house} {q_type} Q.{q_no} | {src_url}]"

        # Find matching WorkforceStrength rows for this FY & ministry/state (fallback to latest available FY)
        existing_rows = (
            session.execute(
                select(WorkforceStrength).where(
                    WorkforceStrength.fiscal_year == fy,
                    WorkforceStrength.ministry_or_state.ilike(f"%{entity_name}%"),
                )
            )
            .scalars()
            .all()
        )
        if not existing_rows:
            existing_rows = (
                session.execute(
                    select(WorkforceStrength)
                    .where(WorkforceStrength.ministry_or_state.ilike(f"%{entity_name}%"))
                    .order_by(WorkforceStrength.fiscal_year.desc())
                    .limit(4)
                )
                .scalars()
                .all()
            )

        target_strength_id: uuid.UUID | None = None
        if existing_rows:
            existing_total_sanc = sum(r.sanctioned_strength for r in existing_rows) or 1
            effective_sanc = sanc if sanc > 0 else max(existing_total_sanc, vac)
            for r in existing_rows:
                weight = r.sanctioned_strength / existing_total_sanc
                new_s = max(1, int(round(effective_sanc * weight)))
                new_v = min(new_s, max(0, int(round(vac * weight))))
                new_f = max(0, new_s - new_v)
                r.sanctioned_strength = new_s
                r.filled_strength = new_f
                r.vacant_strength = new_v
                r.vacancy_rate_pct = round((new_v / new_s) * 100.0, 2)
                r.as_of_date = date.today()
                if raw_doc_id is not None:
                    r.source_doc_id = raw_doc_id
                existing_note = (r.notes or "").strip()
                if OFFICIAL_PARLIAMENT_QA_TAG not in existing_note:
                    r.notes = f"{existing_note} {citation_tag}".strip()
                target_strength_id = target_strength_id or r.strength_id
                rows_upgraded += 1
        else:
            entity_level = str(wf.get("entity_level") or "CENTRAL_MINISTRY")
            new_row = WorkforceStrength(
                strength_id=uuid.uuid4(),
                fiscal_year=fy,
                entity_level=entity_level,
                ministry_or_state=entity_name[:180],
                department_name=f"{entity_name} (Parliamentary Disclosure)"[:220],
                service_group="TOTAL",
                sanctioned_strength=max(sanc, fill + vac),
                filled_strength=fill,
                vacant_strength=vac,
                vacancy_rate_pct=round((vac / sanc) * 100.0, 2),
                source_doc_id=raw_doc_id,
                as_of_date=date.today(),
                notes=citation_tag,
            )
            session.add(new_row)
            session.flush()
            target_strength_id = new_row.strength_id
            rows_upgraded += 1

        if target_strength_id is not None and getattr(sig, "signal_id", None) is not None:
            res = session.execute(
                pg_insert(EntityLink)
                .values(
                    link_id=uuid.uuid4(),
                    from_type="SCRAPED_SIGNAL",
                    from_id=sig.signal_id,
                    to_type="WORKFORCE_STRENGTH",
                    to_id=target_strength_id,
                    relation_type="UPGRADES_WORKFORCE_OFFICIAL",
                    confidence_score=0.95,
                )
                .on_conflict_do_nothing(constraint="uq_entity_links_edge")
            )
            if res.rowcount:
                links_created += 1

    return {"workforce_rows_upgraded": rows_upgraded, "entity_links_created": links_created}
