"""Universal Live Civic Scraper Engine for GovConnect (Phase 9).

Provides:
  - Polite HTTP/RSS fetching with retry/backoff, timeout, ETag support, and robots.txt check
  - Indian Rupee amount extractor (Crore / Lakh / INR) from unstructured press releases & audit titles
  - Automatic Indian State/UT geo-tagging via `geo_extractor`
  - Strict DPDP Act 2023 PII scrubbing pre-persistence
  - SHA-256 content hashing & deduplicated PostgreSQL persistence (`scraped_signals`, `scraper_runs`)
  - Automatic cross-portal `entity_links` wiring into `departments`, `fiscal_flows`, `geo_regions`, and `public_posting_circulars`
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from typing import Any

from services.connectors.provenance import (
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    classify_signal_provenance,
)
from services.doc_intel.geo_extractor import extract_indian_state
from services.doc_intel.pii_scrubber import scrub_text
from services.scrapers.translator import build_bilingual_metadata

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

# Matches "Rs. 14,500 crore", "₹2,450.50 Cr", "INR 850 lakh", "Rs 1.25 lakh crore"
INR_AMOUNT_RE = re.compile(
    r"(?:₹|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(lakh\s+crore|crore|cr\.?|lakh|lac|billion|million)?",
    re.IGNORECASE,
)


@dataclass
class FetchResponse:
    url: str
    status_code: int
    body: bytes
    content_type: str = "text/html"
    etag: str | None = None
    ok: bool = True
    error: str | None = None


@dataclass
class RawSignalItem:
    external_id: str
    title: str
    summary: str | None
    source_url: str
    signal_type: str
    ministry_or_agency: str | None = None
    state: str | None = None
    amount_inr: Decimal | None = None
    severity_or_tag: str = "ROUTINE"
    published_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def extract_inr_amount(text: str | None) -> Decimal | None:
    """Extract the largest Indian Rupee figure from unstructured title/summary text into INR Decimal."""
    if not text:
        return None
    best: Decimal | None = None
    for match in INR_AMOUNT_RE.finditer(text):
        num_str = match.group(1).replace(",", "")
        unit = (match.group(2) or "").strip().lower().rstrip(".")
        try:
            val = Decimal(num_str)
        except Exception:
            continue

        if "lakh crore" in unit:
            val *= Decimal("1000000000000")
        elif unit in ("crore", "cr"):
            val *= Decimal("10000000")
        elif unit in ("lakh", "lac"):
            val *= Decimal("100000")
        elif unit == "billion":
            val *= Decimal("1000000000")
        elif unit == "million":
            val *= Decimal("1000000")

        val = val.quantize(Decimal("0.01"))
        if best is None or val > best:
            best = val
    return best


def compute_content_hash(title: str, summary: str | None, source_url: str) -> str:
    payload = f"{title.strip()}|{(summary or '').strip()}|{source_url.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_rss_datetime(date_str: str | None) -> datetime | None:
    if not date_str:
        return None
    raw = date_str.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        pass
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(raw[:20], fmt).replace(tzinfo=timezone.utc)
        except Exception:
            continue
    return None


def parse_rss_feed(xml_bytes: bytes) -> list[dict[str, Any]]:
    """Parse standard RSS 2.0 / Atom XML bytes into clean item dicts."""
    items: list[dict[str, Any]] = []
    root = ET.fromstring(xml_bytes)

    # RSS 2.0 <item>
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = (item.findtext("description") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        guid = (item.findtext("guid") or link or title).strip()
        category = (item.findtext("category") or "").strip() or None
        if title:
            items.append(
                {
                    "guid": guid,
                    "title": title,
                    "link": link,
                    "description": re.sub(r"<[^>]+>", " ", desc).strip(),
                    "pub_date": pub_date,
                    "category": category,
                }
            )

    # Atom <entry> fallback
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns):
            title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            link_el = entry.find("atom:link", ns)
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            desc = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
            pub_date = (entry.findtext("atom:updated", default="", namespaces=ns) or "").strip()
            guid = (entry.findtext("atom:id", default="", namespaces=ns) or link or title).strip()
            if title:
                items.append(
                    {
                        "guid": guid,
                        "title": title,
                        "link": link,
                        "description": re.sub(r"<[^>]+>", " ", desc).strip(),
                        "pub_date": pub_date,
                        "category": None,
                    }
                )
    return items


class PoliteLiveScraper:
    """Polite HTTP/RSS client with robots.txt awareness, retries, and clean error reporting."""

    def __init__(self, timeout_seconds: float = 12.0, max_retries: int = 2) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._robots_cache: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _is_allowed_by_robots(self, url: str) -> bool:
        parsed = urllib.parse.urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(f"{origin}/robots.txt")
            try:
                req = urllib.request.Request(f"{origin}/robots.txt", headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    lines = resp.read().decode("utf-8", errors="ignore").splitlines()
                rp.parse(lines)
                self._robots_cache[origin] = rp
            except Exception:
                # Fail open when robots.txt is absent or unreachable on gov portals
                self._robots_cache[origin] = None
        cached = self._robots_cache[origin]
        if cached is None:
            return True
        try:
            return cached.can_fetch(USER_AGENT, url)
        except Exception:
            return True

    def fetch(self, url: str, *, etag: str | None = None, check_robots: bool = True) -> FetchResponse:
        if check_robots and not self._is_allowed_by_robots(url):
            return FetchResponse(url=url, status_code=403, body=b"", ok=False, error="Blocked by robots.txt")

        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.9",
        }
        if etag:
            headers["If-None-Match"] = etag

        last_err: str | None = None
        for attempt in range(self.max_retries + 1):
            try:
                try:
                    import httpx

                    try:
                        with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True, verify=True) as client:
                            resp = client.get(url, headers=headers)
                    except httpx.ConnectError as ssl_exc:
                        if "CERTIFICATE_VERIFY_FAILED" in str(ssl_exc) and (".gov.in" in url or ".nic.in" in url):
                            with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True, verify=False) as client:
                                resp = client.get(url, headers=headers)
                        else:
                            raise

                    return FetchResponse(
                        url=str(resp.url),
                        status_code=resp.status_code,
                        body=resp.content,
                        content_type=resp.headers.get("content-type", "text/html"),
                        etag=resp.headers.get("etag"),
                        ok=200 <= resp.status_code < 400,
                        error=None if 200 <= resp.status_code < 400 else f"HTTP {resp.status_code}",
                    )
                except ImportError:
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                        return FetchResponse(
                            url=resp.geturl(),
                            status_code=resp.status,
                            body=resp.read(),
                            content_type=resp.headers.get("Content-Type", "text/html"),
                            etag=resp.headers.get("ETag"),
                            ok=200 <= resp.status < 400,
                        )
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
        return FetchResponse(url=url, status_code=0, body=b"", ok=False, error=last_err or "Network error")

    def post_form(
        self,
        url: str,
        data: dict[str, str],
        *,
        headers: dict[str, str] | None = None,
        check_robots: bool = False,
    ) -> FetchResponse:
        if check_robots and not self._is_allowed_by_robots(url):
            return FetchResponse(url=url, status_code=403, body=b"", ok=False, error="Blocked by robots.txt")

        req_headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "en-IN,en;q=0.9",
            "X-Requested-With": "XMLHttpRequest",
        }
        if headers:
            req_headers.update(headers)

        last_err: str | None = None
        for attempt in range(self.max_retries + 1):
            try:
                try:
                    import httpx

                    try:
                        with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True, verify=True) as client:
                            resp = client.post(url, data=data, headers=req_headers)
                    except httpx.ConnectError as ssl_exc:
                        if "CERTIFICATE_VERIFY_FAILED" in str(ssl_exc) and (".gov.in" in url or ".nic.in" in url):
                            with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True, verify=False) as client:
                                resp = client.post(url, data=data, headers=req_headers)
                        else:
                            raise

                    return FetchResponse(
                        url=str(resp.url),
                        status_code=resp.status_code,
                        body=resp.content,
                        content_type=resp.headers.get("content-type", "application/json"),
                        etag=resp.headers.get("etag"),
                        ok=200 <= resp.status_code < 400,
                        error=None if 200 <= resp.status_code < 400 else f"HTTP {resp.status_code}",
                    )
                except ImportError:
                    encoded = urllib.parse.urlencode(data).encode("utf-8")
                    req = urllib.request.Request(url, data=encoded, headers=req_headers, method="POST")
                    with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                        return FetchResponse(
                            url=resp.geturl(),
                            status_code=resp.status,
                            body=resp.read(),
                            content_type=resp.headers.get("Content-Type", "application/json"),
                            etag=resp.headers.get("ETag"),
                            ok=200 <= resp.status < 400,
                        )
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
        return FetchResponse(url=url, status_code=0, body=b"", ok=False, error=last_err or "Network error")

def enrich_and_scrub_signal(item: RawSignalItem) -> RawSignalItem:
    """Apply DPDP Act 2023 PII scrubbing, Indian state detection, and INR amount extraction."""
    clean_title = scrub_text(item.title).cleaned_text.strip()
    clean_summary = scrub_text(item.summary).cleaned_text.strip() if item.summary else None
    combined = f"{clean_title} {clean_summary or ''}"

    geo_res = extract_indian_state(combined)
    if isinstance(geo_res, tuple):
        primary_state, matched_states = geo_res
    else:
        primary_state, matched_states = geo_res, ([geo_res] if geo_res else [])

    detected_state = item.state or primary_state or (matched_states[0] if matched_states else None)
    detected_amount = item.amount_inr if item.amount_inr is not None else extract_inr_amount(combined)
    enriched_meta = dict(item.metadata)
    if matched_states:
        enriched_meta["matched_states"] = list(matched_states)
    if "title_en" not in enriched_meta or "title_hi" not in enriched_meta:
        bilingual = build_bilingual_metadata(
            clean_title,
            clean_summary,
            allow_live_hi_to_en=True,
            allow_live_en_to_hi=False,
        )
        enriched_meta.update(bilingual)

    return RawSignalItem(
        external_id=item.external_id[:160],
        title=clean_title,
        summary=clean_summary,
        source_url=item.source_url,
        signal_type=item.signal_type,
        ministry_or_agency=item.ministry_or_agency,
        state=detected_state,
        amount_inr=detected_amount,
        severity_or_tag=item.severity_or_tag,
        published_at=item.published_at,
        metadata=enriched_meta,
    )


def persist_scraped_batch(
    session: Any,
    *,
    scraper_code: str,
    portal_name: str,
    base_url: str,
    mode: str,
    http_status: int | None,
    items: list[RawSignalItem],
    duration_ms: int,
    error_message: str | None = None,
    harvest_proofs: bool = False,
    max_proofs_per_signal: int = 3,
) -> dict[str, Any]:
    """Persist scraped signals, archive raw JSON, record `scraper_runs`, and auto-link into `entity_links`."""
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.db.models import (
        EntityLink,
        FiscalFlow,
        GeoRegion,
        ScrapedSignal,
        ScraperRun,
    )
    from services.connectors.db_utils import (
        get_or_create_department,
        get_or_create_source,
        record_raw_document,
        update_source_health,
    )
    from services.connectors.storage import archive_raw_bytes

    started_at = datetime.now(timezone.utc)
    source = get_or_create_source(
        session,
        source_code=scraper_code,
        portal_name=portal_name,
        base_url=base_url,
        tier="TIER_1_HOURLY",
    )

    scrubbed_items = [enrich_and_scrub_signal(it) for it in items]

    raw_payload = [
        {
            "external_id": it.external_id,
            "title": it.title,
            "summary": it.summary,
            "source_url": it.source_url,
            "ministry_or_agency": it.ministry_or_agency,
            "state": it.state,
            "amount_inr": str(it.amount_inr) if it.amount_inr is not None else None,
            "severity_or_tag": it.severity_or_tag,
            "published_at": it.published_at.isoformat() if it.published_at else None,
        }
        for it in scrubbed_items
    ]
    raw_bytes = json.dumps({"scraper_code": scraper_code, "mode": mode, "items": raw_payload}, indent=2).encode("utf-8")
    archived = archive_raw_bytes(source_code=scraper_code, content=raw_bytes, extension="json")
    raw_doc = record_raw_document(
        session,
        source_id=source.source_id,
        source_url=base_url,
        sha256_hash=archived.sha256_hash,
        s3_key=archived.s3_key,
        mime_type="application/json",
        extractor_version="phase9-scraper-v1.0.0",
    )

    # Pre-load geo & FY2026-27 fiscal flow lookups for fast auto-linking
    geo_lookup: dict[str, uuid.UUID] = {}
    for g in session.execute(select(GeoRegion).where(GeoRegion.level == "STATE")).scalars().all():
        geo_lookup[g.name.strip().lower()] = g.region_id

    flow_by_keyword: list[tuple[str, uuid.UUID]] = []
    for f in session.execute(
        select(FiscalFlow).where(FiscalFlow.fiscal_year == "FY2026-27", FiscalFlow.period == "ANNUAL", FiscalFlow.depth_level == 1)
    ).scalars().all():
        flow_by_keyword.append((f.category.lower(), f.flow_id))

    items_new = 0
    items_updated = 0
    links_created = 0
    persisted_signals: list[ScrapedSignal] = []

    def _add_link(from_id: uuid.UUID, to_type: str, to_id: uuid.UUID, relation: str, conf: float = 0.9) -> None:
        nonlocal links_created
        res = session.execute(
            pg_insert(EntityLink)
            .values(
                link_id=uuid.uuid4(),
                from_type="SCRAPED_SIGNAL",
                from_id=from_id,
                to_type=to_type,
                to_id=to_id,
                relation_type=relation,
                confidence_score=conf,
            )
            .on_conflict_do_nothing(constraint="uq_entity_links_edge")
        )
        if res.rowcount:
            links_created += 1

    for it in scrubbed_items:
        dept_id: uuid.UUID | None = None
        if it.ministry_or_agency:
            dept = get_or_create_department(
                session,
                name=it.ministry_or_agency,
                ministry_or_state=it.ministry_or_agency,
                level="CENTRAL",
            )
            dept_id = dept.department_id

        content_hash = compute_content_hash(it.title, it.summary, it.source_url)
        existing = session.execute(
            select(ScrapedSignal).where(
                ScrapedSignal.scraper_code == scraper_code,
                ScrapedSignal.external_id == it.external_id,
            )
        ).scalar_one_or_none()

        if existing is None:
            sig = ScrapedSignal(
                signal_id=uuid.uuid4(),
                scraper_code=scraper_code,
                signal_type=it.signal_type,
                external_id=it.external_id,
                title=it.title,
                summary=it.summary,
                ministry_or_agency=it.ministry_or_agency,
                state=it.state,
                amount_inr=it.amount_inr,
                severity_or_tag=it.severity_or_tag,
                published_at=it.published_at,
                source_url=it.source_url,
                content_hash=content_hash,
                raw_metadata_json={
                    **it.metadata,
                    "mode": mode,
                    "data_provenance": classify_signal_provenance(
                        {**it.metadata, "mode": mode}, external_id=it.external_id
                    ),
                },
                source_doc_id=raw_doc.doc_id,
                department_id=dept_id,
            )
            session.add(sig)
            session.flush()
            signal_id = sig.signal_id
            persisted_signals.append(sig)
            items_new += 1
        else:
            signal_id = existing.signal_id
            persisted_signals.append(existing)
            existing_meta = dict(existing.raw_metadata_json or {})
            needs_bilingual = "title_en" not in existing_meta or "title_hi" not in existing_meta
            if existing.content_hash != content_hash or needs_bilingual:
                existing.title = it.title
                existing.summary = it.summary
                existing.amount_inr = it.amount_inr
                existing.content_hash = content_hash
                merged_meta = {**existing_meta, **it.metadata, "mode": mode}
                merged_meta["data_provenance"] = classify_signal_provenance(
                    merged_meta, external_id=it.external_id
                )
                existing.raw_metadata_json = merged_meta
                items_updated += 1

        if dept_id:
            _add_link(signal_id, "DEPARTMENT", dept_id, "SIGNALS_DEPARTMENT", 1.0)
        if it.state and it.state.strip().lower() in geo_lookup:
            _add_link(signal_id, "GEO_REGION", geo_lookup[it.state.strip().lower()], "AFFECTS_REGION", 0.95)

        lower_text = f"{it.title} {it.ministry_or_agency or ''}".lower()
        for cat_lower, flow_id in flow_by_keyword:
            if (
                ("defence" in lower_text and "defence" in cat_lower)
                or ("rail" in lower_text and "rail" in cat_lower)
                or (("g-sec" in lower_text or "bond" in lower_text or "treasury" in lower_text or "borrowing" in lower_text) and "borrow" in cat_lower)
                or ("tax" in lower_text and "tax" in cat_lower)
                or ("pension" in lower_text and "pension" in cat_lower)
                or ("highway" in lower_text and "road" in cat_lower)
            ):
                _add_link(signal_id, "FISCAL_FLOW", flow_id, "IMPACTS_FISCAL_FLOW", 0.85)
                break

    # Phase 10.1 Cross-Wiring: strictly upgrade WorkforceStrength / FiscalFlow on OFFICIAL scrapes only
    crosswire_stats: dict[str, int] = {}
    if mode != "FALLBACK_CACHE" and persisted_signals:
        if scraper_code == "sansad_parliament_qa":
            try:
                from services.scrapers.parliament_qa import upgrade_workforce_from_parliament_qa

                crosswire_stats = upgrade_workforce_from_parliament_qa(session, persisted_signals, raw_doc.doc_id)
                links_created += int(crosswire_stats.get("entity_links_created", 0))
            except Exception:
                crosswire_stats = {}
        elif scraper_code == "cga_monthly_accounts":
            try:
                from services.scrapers.cga_accounts import upgrade_fiscal_flows_from_cga

                crosswire_stats = upgrade_fiscal_flows_from_cga(session, persisted_signals, raw_doc.doc_id)
                links_created += int(crosswire_stats.get("entity_links_created", 0))
            except Exception:
                crosswire_stats = {}

    # Phase 10.2 Cross-Wiring: upsert Contractor, ContractAward, DebarmentOrder & entity_links
    if mode != "LIVE_FAILED" and persisted_signals and scraper_code in (
        "cppp_award_of_contract",
        "debarment_watchlists",
        "rbi_sdl_gsec_yields",
    ):
        try:
            from services.scrapers.contractors import crosswire_contractors_from_signals

            crosswire_stats = crosswire_contractors_from_signals(session, persisted_signals, raw_doc.doc_id)
            links_created += int(crosswire_stats.get("entity_links_created", 0))
        except Exception:
            crosswire_stats = {}

    # Phase 10.3 Cross-Wiring: upsert DistrictWork, EnvironmentalClearance, LandGazetteNotice & entity_links
    if mode != "LIVE_FAILED" and scraper_code in (
        "district_works_portals",
        "parivesh_clearances",
        "nhai_land_gazettes",
    ):
        try:
            from services.scrapers.districts_clearances import crosswire_districts_clearances_from_signals

            cw_signals = persisted_signals
            if not cw_signals:
                cw_signals = list(
                    session.execute(
                        select(ScrapedSignal).where(ScrapedSignal.scraper_code == scraper_code).limit(100)
                    ).scalars().all()
                )
            if cw_signals:
                crosswire_stats = crosswire_districts_clearances_from_signals(session, cw_signals, raw_doc.doc_id)
                links_created += int(crosswire_stats.get("entity_links_created", 0))
        except Exception:
            crosswire_stats = {}

    # Phase 10.4 Cross-Wiring: upsert SovereignYieldAuction, PublicDebtInstrument & entity_links
    if mode != "LIVE_FAILED" and scraper_code == "rbi_sdl_gsec_yields":
        try:
            from services.scrapers.rbi_yields import crosswire_rbi_yields_from_signals

            cw_signals = persisted_signals
            if not cw_signals:
                cw_signals = list(
                    session.execute(
                        select(ScrapedSignal).where(ScrapedSignal.scraper_code == scraper_code).limit(100)
                    ).scalars().all()
                )
            if cw_signals:
                crosswire_stats = crosswire_rbi_yields_from_signals(session, cw_signals, raw_doc.doc_id)
                links_created += int(crosswire_stats.get("entity_links_created", 0))
        except Exception:
            crosswire_stats = {}

    # Phase 10.4b Proof & Official Document Harvesting (PDF / CSV / TXT / XLSX / DOCX)
    proof_harvest_stats: dict[str, Any] = {}
    if harvest_proofs and mode not in ("FALLBACK_CACHE", "LIVE_FAILED") and persisted_signals:
        try:
            from services.scrapers.proof_harvester import harvest_proofs_for_signals

            proof_harvest_stats = harvest_proofs_for_signals(
                session,
                persisted_signals,
                max_proofs_per_signal=max_proofs_per_signal,
                fetch_content=True,
            )
            links_created += int(proof_harvest_stats.get("entity_links_created", 0))
        except Exception:
            proof_harvest_stats = {}

    if mode == "LIVE_FAILED":
        status = "FAILED"
    else:
        status = "SUCCESS" if scrubbed_items else "DEGRADED"
    run_row = ScraperRun(
        run_id=uuid.uuid4(),
        scraper_code=scraper_code,
        mode=mode,
        status=status,
        http_status=http_status,
        items_fetched=len(scrubbed_items),
        items_new=items_new,
        items_updated=items_updated,
        entity_links_created=links_created,
        duration_ms=duration_ms,
        error_message=error_message,
        started_at=started_at,
        finished_at=datetime.now(timezone.utc),
    )
    session.add(run_row)
    update_source_health(
        session,
        source.source_id,
        health_status="ACTIVE" if status == "SUCCESS" else "DEGRADED",
    )
    session.commit()

    watchlist_alerts_created = 0
    if persisted_signals:
        try:
            from services.intelligence.watchlist_engine import evaluate_signals_against_watchlists

            wl_stats = evaluate_signals_against_watchlists(session, persisted_signals)
            watchlist_alerts_created = int(wl_stats.get("new_alerts_created", 0))
        except Exception:
            watchlist_alerts_created = 0

    if persisted_signals and scraper_code in (
        "sansad_parliament_qa",
        "cga_monthly_accounts",
        "cppp_award_of_contract",
        "debarment_watchlists",
    ):
        try:
            from services.intelligence.indexer import index_scraped_signals

            index_scraped_signals(session, persisted_signals)
            session.commit()
        except Exception:
            pass

    return {
        "scraper_code": scraper_code,
        "mode": mode,
        "data_provenance": PROVENANCE_SAMPLE if mode == "FALLBACK_CACHE" else PROVENANCE_OFFICIAL,
        "status": status,
        "http_status": http_status,
        "items_fetched": len(scrubbed_items),
        "items_new": items_new,
        "items_updated": items_updated,
        "entity_links_created": links_created,
        "watchlist_alerts_created": watchlist_alerts_created,
        "crosswire_stats": crosswire_stats,
        "proof_harvest_stats": proof_harvest_stats,
        "duration_ms": duration_ms,
        "error_message": error_message,
    }
