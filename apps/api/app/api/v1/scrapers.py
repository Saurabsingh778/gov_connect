"""GovConnect Phase 9 & 9.2 API Routes: Live Autonomous Civic Scrapers + Bidirectional HI<->EN Translation."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.developer import serialize_records_to_csv
from app.db.models import (
    Department,
    EntityLink,
    FiscalFlow,
    GeoRegion,
    ProofDocument,
    ScrapedSignal,
    ScraperRun,
    Tender,
    WorkforceStrength,
)
from app.core.auth import AuthPrincipal, enforce_optional_key_scope, require_scope
from app.core.config import settings
from app.db.session import get_db
from services.connectors.provenance import PROVENANCE_SAMPLE, classify_signal_provenance
from app.schemas.api import PaginatedResponse
from app.schemas.scrapers import (
    BatchTranslateResponse,
    LinkedFiscalFlowOut,
    LinkedTenderOut,
    LinkedWorkforceGroupOut,
    LinkedWorkforceSummaryOut,
    ProofDocumentOut,
    ProofHarvestResponse,
    ProofVaultSummaryResponse,
    ResolvedEntityLinkOut,
    ScraperProofCoverageOut,
    ScrapedSignalDetailOut,
    ScrapedSignalOut,
    ScraperCardStatus,
    ScraperRunOut,
    ScrapersStatusResponse,
    TranslateSignalRequest,
    TranslateSignalResponse,
    TriggerScrapeResponse,
)
from services.connectors.db_utils import SessionLocal
from services.scrapers.portals import SCRAPER_REGISTRY, run_live_scraper
from services.scrapers.proof_harvester import harvest_proofs_from_db
from services.scrapers.translator import (
    build_bilingual_metadata,
    detect_script_language,
    translate_text,
)


def _serialize_proof(p: ProofDocument, *, signal_title: str | None = None) -> ProofDocumentOut:
    return ProofDocumentOut(
        proof_id=p.proof_id,
        signal_id=p.signal_id,
        raw_doc_id=p.raw_doc_id,
        scraper_code=p.scraper_code,
        document_url=p.document_url,
        document_title=p.document_title,
        file_type=p.file_type,
        mime_type=p.mime_type,
        discovery_method=p.discovery_method,
        verification_status=p.verification_status,
        sha256_hash=p.sha256_hash,
        byte_size=p.byte_size,
        page_count=p.page_count,
        row_count=p.row_count,
        extracted_text_preview=p.extracted_text_preview,
        extracted_amount_inr=p.extracted_amount_inr,
        pii_redactions=p.pii_redactions,
        http_status=p.http_status,
        s3_key=p.s3_key,
        error_message=p.error_message,
        metadata_json=dict(p.metadata_json or {}),
        discovered_at=p.discovered_at,
        fetched_at=p.fetched_at,
        preview_url=f"/api/v1/documents/{p.raw_doc_id}/preview" if p.raw_doc_id else None,
        download_url=f"/api/v1/documents/{p.raw_doc_id}/raw?download=true" if p.raw_doc_id else None,
        signal_title=signal_title,
    )


scrapers_router = APIRouter()


@scrapers_router.get("/scrapers/status", response_model=ScrapersStatusResponse, tags=["scrapers"])
async def get_scrapers_status(db: AsyncSession = Depends(get_db)) -> ScrapersStatusResponse:
    """Mission Control summary across all registered live civic scrapers."""
    sig_counts_rows = (
        await db.execute(
            select(ScrapedSignal.scraper_code, func.count(ScrapedSignal.signal_id)).group_by(ScrapedSignal.scraper_code)
        )
    ).all()
    sig_counts = {code: int(cnt) for code, cnt in sig_counts_rows}

    total_signals = sum(sig_counts.values())
    audit_red_flags = int(
        (
            await db.execute(
                select(func.count(ScrapedSignal.signal_id)).where(ScrapedSignal.severity_or_tag == "AUDIT_RED_FLAG")
            )
        ).scalar_one()
        or 0
    )
    sovereign_debt_signals = int(
        (
            await db.execute(
                select(func.count(ScrapedSignal.signal_id)).where(ScrapedSignal.severity_or_tag == "SOVEREIGN_DEBT")
            )
        ).scalar_one()
        or 0
    )
    total_runs = int((await db.execute(select(func.count(ScraperRun.run_id)))).scalar_one() or 0)

    proof_stats_rows = (
        await db.execute(
            select(
                ProofDocument.scraper_code,
                func.count(ProofDocument.proof_id),
                func.count(func.distinct(ProofDocument.signal_id)),
            )
            .where(ProofDocument.verification_status == "VERIFIED_ARCHIVED")
            .group_by(ProofDocument.scraper_code)
        )
    ).all()
    proofs_by_scraper = {code: (int(pcnt), int(scnt)) for code, pcnt, scnt in proof_stats_rows}
    verified_proofs_total = sum(pcnt for pcnt, _ in proofs_by_scraper.values())

    cards: list[ScraperCardStatus] = []
    for code, spec in SCRAPER_REGISTRY.items():
        latest_run = (
            await db.execute(
                select(ScraperRun)
                .where(ScraperRun.scraper_code == code)
                .order_by(desc(ScraperRun.started_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        cards.append(
            ScraperCardStatus(
                scraper_code=code,
                display_name=spec.display_name,
                portal_url=spec.portal_url,
                signal_type=spec.signal_type,
                description=spec.description,
                total_signals=sig_counts.get(code, 0),
                last_run_status=latest_run.status if latest_run else None,
                last_run_mode=latest_run.mode if latest_run else None,
                last_run_at=latest_run.started_at if latest_run else None,
                last_items_fetched=latest_run.items_fetched if latest_run else 0,
                last_items_new=latest_run.items_new if latest_run else 0,
                last_duration_ms=latest_run.duration_ms if latest_run else 0,
                proofs_verified_count=proofs_by_scraper.get(code, (0, 0))[0],
                proof_coverage_pct=(
                    round((proofs_by_scraper.get(code, (0, 0))[1] / sig_counts.get(code, 0)) * 100.0, 1)
                    if sig_counts.get(code, 0) > 0
                    else 0.0
                ),
            )
        )

    return ScrapersStatusResponse(
        total_scrapers=len(SCRAPER_REGISTRY),
        total_signals=total_signals,
        audit_red_flags_count=audit_red_flags,
        sovereign_debt_signals_count=sovereign_debt_signals,
        total_runs=total_runs,
        verified_proofs_count=verified_proofs_total,
        scrapers=cards,
    )


@scrapers_router.post("/scrapers/run", response_model=TriggerScrapeResponse, tags=["scrapers"])
async def trigger_live_scrape(
    scraper_code: str = Query(
        default="all",
        description="Scraper code (pib_press_releases, rbi_press_releases, cag_audit_reports, dopt_pesb_postings, cppp_gem_tenders, prs_parliament_bills, gazette_sc_notices, sansad_parliament_qa, cga_monthly_accounts, or 'all')",
    ),
    max_items: int = Query(default=20, ge=1, le=50),
    allow_sample: bool | None = Query(default=None, description="Allow offline sample fallback (always blocked in production)"),
    harvest_proofs: bool = Query(default=False, description="Also discover, download & archive official PDF/CSV/TXT proof attachments"),
    _principal: AuthPrincipal = Depends(require_scope("write:scrapers")),
) -> TriggerScrapeResponse:
    """Trigger a live scrape right now from Mission Control and persist new signals + entity_links."""
    normalized = scraper_code.strip().lower()
    if normalized != "all" and normalized not in SCRAPER_REGISTRY:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown scraper_code '{scraper_code}'. Allowed: all, {', '.join(SCRAPER_REGISTRY.keys())}",
        )

    def _run_sync() -> list[dict]:
        with SessionLocal() as sync_session:
            return run_live_scraper(
                sync_session,
                scraper_code=normalized,
                max_items=max_items,
                allow_sample=allow_sample,
                harvest_proofs=harvest_proofs,
            )

    results = await run_in_threadpool(_run_sync)
    return TriggerScrapeResponse(
        requested_scraper=normalized,
        runs_executed=len(results),
        total_items_fetched=sum(int(r.get("items_fetched", 0)) for r in results),
        total_items_new=sum(int(r.get("items_new", 0)) for r in results),
        total_entity_links_created=sum(int(r.get("entity_links_created", 0)) for r in results),
        total_watchlist_alerts_created=sum(int(r.get("watchlist_alerts_created", 0)) for r in results),
        results=results,
    )


@scrapers_router.post("/scrapers/translate", response_model=TranslateSignalResponse, tags=["scrapers"])
async def translate_scraped_signal(
    payload: TranslateSignalRequest,
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_scope("write:scrapers")),
) -> TranslateSignalResponse:
    """Translate a scraped signal (or arbitrary civic text) between Hindi and English and cache it on the signal."""
    if payload.signal_id is not None:
        row = await db.get(ScrapedSignal, payload.signal_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Scraped signal not found")

        meta = dict(row.raw_metadata_json or {})
        src_lang = detect_script_language(f"{row.title} {row.summary or ''}")

        # Return cached live translation if already stored for target_lang
        cached_title_key = f"title_{payload.target_lang}"
        cached_summary_key = f"summary_{payload.target_lang}"
        if (
            meta.get(cached_title_key)
            and meta.get("translation_mode") in ("LIVE_TRANSLATE", "NATIVE")
            and src_lang != payload.target_lang
        ):
            return TranslateSignalResponse(
                signal_id=row.signal_id,
                source_lang=src_lang,
                target_lang=payload.target_lang,
                translated_title=str(meta[cached_title_key]),
                translated_summary=str(meta[cached_summary_key]) if meta.get(cached_summary_key) else row.summary,
                translation_mode=str(meta.get("translation_mode", "LIVE_TRANSLATE")),
            )

        def _translate_pair() -> tuple[dict, dict | None]:
            t_res = translate_text(row.title, payload.target_lang, source_lang=src_lang, allow_live=True)
            s_res = (
                translate_text(row.summary, payload.target_lang, source_lang=src_lang, allow_live=True)
                if row.summary
                else None
            )
            return t_res, s_res

        t_res, s_res = await run_in_threadpool(_translate_pair)
        meta["source_lang"] = src_lang
        meta[f"title_{src_lang}"] = row.title
        meta[f"summary_{src_lang}"] = row.summary
        meta[cached_title_key] = t_res["translated_text"]
        if s_res is not None:
            meta[cached_summary_key] = s_res["translated_text"]
        meta["translation_mode"] = t_res["mode"]
        row.raw_metadata_json = meta
        await db.commit()

        return TranslateSignalResponse(
            signal_id=row.signal_id,
            source_lang=src_lang,
            target_lang=payload.target_lang,
            translated_title=t_res["translated_text"],
            translated_summary=s_res["translated_text"] if s_res else None,
            translation_mode=t_res["mode"],
        )

    if not payload.text or not payload.text.strip():
        raise HTTPException(status_code=400, detail="Either signal_id or text must be provided.")

    res = await run_in_threadpool(translate_text, payload.text, payload.target_lang, allow_live=True)
    return TranslateSignalResponse(
        signal_id=None,
        source_lang=res["source_lang"],
        target_lang=payload.target_lang,
        translated_title=res["translated_text"],
        translated_summary=None,
        translation_mode=res["mode"],
    )


@scrapers_router.post("/scrapers/translate-batch", response_model=BatchTranslateResponse, tags=["scrapers"])
async def translate_signals_batch(
    target_lang: Literal["en", "hi"] = Query(default="en"),
    limit: int = Query(default=40, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _principal: AuthPrincipal = Depends(require_scope("write:scrapers")),
) -> BatchTranslateResponse:
    """Batch-translate stored scraped signals into English or Hindi (persisting cached translations)."""
    rows = (
        await db.execute(
            select(ScrapedSignal)
            .order_by(desc(ScrapedSignal.published_at).nullslast(), desc(ScrapedSignal.scraped_at))
            .limit(limit)
        )
    ).scalars().all()

    processed = 0
    live_count = 0
    fallback_count = 0

    for row in rows:
        meta = dict(row.raw_metadata_json or {})
        src_lang = detect_script_language(f"{row.title} {row.summary or ''}")
        if src_lang == target_lang:
            if f"title_{target_lang}" not in meta:
                meta["source_lang"] = src_lang
                meta[f"title_{target_lang}"] = row.title
                meta[f"summary_{target_lang}"] = row.summary
                row.raw_metadata_json = meta
            continue

        if meta.get(f"title_{target_lang}") and meta.get("translation_mode") == "LIVE_TRANSLATE":
            continue

        t_res = await run_in_threadpool(translate_text, row.title, target_lang, source_lang=src_lang, allow_live=True)
        s_res = (
            await run_in_threadpool(translate_text, row.summary, target_lang, source_lang=src_lang, allow_live=True)
            if row.summary
            else None
        )
        meta["source_lang"] = src_lang
        meta[f"title_{src_lang}"] = row.title
        meta[f"summary_{src_lang}"] = row.summary
        meta[f"title_{target_lang}"] = t_res["translated_text"]
        if s_res is not None:
            meta[f"summary_{target_lang}"] = s_res["translated_text"]
        meta["translation_mode"] = t_res["mode"]
        row.raw_metadata_json = meta

        processed += 1
        if t_res["mode"] == "LIVE_TRANSLATE":
            live_count += 1
        else:
            fallback_count += 1

    await db.commit()
    return BatchTranslateResponse(
        target_lang=target_lang,
        signals_processed=processed,
        signals_translated_live=live_count,
        signals_glossary_fallback=fallback_count,
    )


@scrapers_router.get("/scrapers/signals", response_model=PaginatedResponse[ScrapedSignalOut], tags=["scrapers"])
async def list_scraped_signals(
    scraper_code: str | None = Query(default=None),
    signal_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    state: str | None = Query(default=None),
    q: str | None = Query(default=None),
    only_with_proof: bool = Query(default=False, description="Only return signals that have at least one verified archived proof document"),
    include_samples: bool | None = Query(default=None, description="Include SAMPLE fallback rows (ignored in production)"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ScrapedSignalOut]:
    """Filterable, searchable live civic intelligence feed across all 7 live portals with HI<->EN translations."""
    stmt = select(ScrapedSignal)
    count_stmt = select(func.count(ScrapedSignal.signal_id))

    filters = []
    if scraper_code and scraper_code.upper() != "ALL":
        filters.append(ScrapedSignal.scraper_code == scraper_code.strip().lower())
    if signal_type and signal_type.upper() != "ALL":
        filters.append(ScrapedSignal.signal_type == signal_type.strip().upper())
    if severity and severity.upper() != "ALL":
        filters.append(ScrapedSignal.severity_or_tag == severity.strip().upper())
    if state:
        filters.append(ScrapedSignal.state.ilike(f"%{state.strip()}%"))
    if q:
        pat = f"%{q.strip()}%"
        filters.append(
            or_(
                ScrapedSignal.title.ilike(pat),
                ScrapedSignal.summary.ilike(pat),
                ScrapedSignal.ministry_or_agency.ilike(pat),
            )
        )

    if only_with_proof:
        proof_subq = select(ProofDocument.signal_id).where(
            ProofDocument.verification_status == "VERIFIED_ARCHIVED"
        )
        filters.append(ScrapedSignal.signal_id.in_(proof_subq))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (
        await db.execute(
            stmt.order_by(desc(ScrapedSignal.published_at).nullslast(), desc(ScrapedSignal.scraped_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    sig_ids = [r.signal_id for r in rows]
    link_counts: dict = {}
    if sig_ids:
        link_rows = (
            await db.execute(
                select(EntityLink.from_id, func.count(EntityLink.link_id))
                .where(EntityLink.from_type == "SCRAPED_SIGNAL", EntityLink.from_id.in_(sig_ids))
                .group_by(EntityLink.from_id)
            )
        ).all()
        link_counts = {fid: int(cnt) for fid, cnt in link_rows}

    proof_meta_by_sig: dict[uuid.UUID, tuple[int, bool, uuid.UUID | None]] = {}
    if sig_ids:
        p_rows = (
            await db.execute(
                select(ProofDocument).where(ProofDocument.signal_id.in_(sig_ids))
            )
        ).scalars().all()
        for pr in p_rows:
            cnt, has_v, primary_doc = proof_meta_by_sig.get(pr.signal_id, (0, False, None))
            is_v = pr.verification_status == "VERIFIED_ARCHIVED"
            proof_meta_by_sig[pr.signal_id] = (
                cnt + 1,
                has_v or is_v,
                primary_doc or (pr.raw_doc_id if is_v else None),
            )

    items: list[ScrapedSignalOut] = []
    for r in rows:
        meta = dict(r.raw_metadata_json or {})
        if "title_en" not in meta or "title_hi" not in meta:
            bilingual = build_bilingual_metadata(
                r.title,
                r.summary,
                allow_live_hi_to_en=False,
                allow_live_en_to_hi=False,
            )
            meta = {**bilingual, **meta}
        src_lang: Literal["en", "hi"] = "hi" if meta.get("source_lang") == "hi" else detect_script_language(r.title)
        items.append(
            ScrapedSignalOut(
                signal_id=r.signal_id,
                scraper_code=r.scraper_code,
                signal_type=r.signal_type,
                external_id=r.external_id,
                title=r.title,
                summary=r.summary,
                source_lang=src_lang,
                title_en=meta.get("title_en"),
                title_hi=meta.get("title_hi"),
                summary_en=meta.get("summary_en"),
                summary_hi=meta.get("summary_hi"),
                translation_mode=meta.get("translation_mode"),
                ministry_or_agency=r.ministry_or_agency,
                state=r.state,
                amount_inr=r.amount_inr,
                severity_or_tag=r.severity_or_tag,
                published_at=r.published_at,
                source_url=r.source_url,
                content_hash=r.content_hash,
                raw_metadata_json=meta,
                scraped_at=r.scraped_at,
                data_provenance=classify_signal_provenance(meta, external_id=r.external_id),
                entity_links_count=link_counts.get(r.signal_id, 0),
                proof_documents_count=proof_meta_by_sig.get(r.signal_id, (0, False, None))[0],
                has_verified_proof=proof_meta_by_sig.get(r.signal_id, (0, False, None))[1],
                primary_proof_raw_doc_id=proof_meta_by_sig.get(r.signal_id, (0, False, None))[2],
            )
        )
    effective_include_samples = False if settings.is_production else (settings.samples_allowed if include_samples is None else include_samples)
    if not effective_include_samples:
        items = [it for it in items if it.data_provenance != PROVENANCE_SAMPLE]
        total = len(items)
    return PaginatedResponse[ScrapedSignalOut](total=total, page=page, page_size=page_size, items=items)




def _ministry_search_tokens(ministry: str | None, title: str | None) -> list[str]:
    """Extract normalized ministry/domain tokens for cross-wiring signals to fiscal_flows & workforce."""
    raw = f"{ministry or ''} {title or ''}".lower()
    domain_map: list[tuple[tuple[str, ...], str]] = [
        (("railway", "railways", "kavach", "train"), "railway"),
        (("defence", "defense", "army", "navy", "air force", "drdo", "bel"), "defence"),
        (("road transport", "highway", "nhai", "bharatmala", "morth", "expressway"), "road"),
        (("finance", "tax", "gst", "cbdt", "cbic", "rbi", "g-sec", "treasury", "borrowing", "devolution", "budget"), "finance"),
        (("home affairs", "police", "bsf", "crpf", "cisf", "internal security"), "home"),
        (("health", "aiims", "hospital", "medical", "icmr", "ventilator"), "health"),
        (("education", "university", "iit", "ugc", "school"), "education"),
        (("agriculture", "farmer", "kisan", "fertiliser", "fertilizer", "crop"), "agriculture"),
        (("power", "energy", "solar", "renewable", "ntpc", "grid", "mnre"), "power"),
        (("electronics", "it", "digital", "dpdp", "semiconductor", "meity", "telecom"), "electronics"),
        (("rural", "panchayat", "mgnrega", "gram"), "rural"),
        (("housing", "urban", "metro", "smart city"), "urban"),
        (("water", "jal", "river", "sanitation", "irrigation"), "jal"),
        (("shipping", "maritime", "port", "coastal"), "port"),
        (("personnel", "dopt", "pesb", "upsc", "civil service", "ias", "ips"), "personnel"),
    ]
    tokens: list[str] = []
    for triggers, canonical in domain_map:
        if any(t in raw for t in triggers):
            tokens.append(canonical)
    if ministry:
        cleaned = (
            ministry.lower()
            .replace("ministry of ", "")
            .replace("department of ", "")
            .replace("government of india", "")
            .strip()
        )
        for word in cleaned.split():
            w = word.strip("(),.-")
            if len(w) >= 4 and w not in ("india", "board", "press", "bureau", "central", "public", "portal", "official"):
                if w not in tokens:
                    tokens.append(w)
    return tokens[:5]


@scrapers_router.get(
    "/scrapers/signals/{signal_id}/detail",
    response_model=ScrapedSignalDetailOut,
    tags=["scrapers"],
)
async def get_scraped_signal_detail(
    signal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ScrapedSignalDetailOut:
    """Return full cross-wired intelligence for a live signal: Ministry budget, workforce strength, tenders & bilingual text."""
    row = await db.get(ScrapedSignal, signal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Scraped signal not found")

    meta = dict(row.raw_metadata_json or {})
    if "title_en" not in meta or "title_hi" not in meta:
        bilingual = build_bilingual_metadata(
            row.title,
            row.summary,
            allow_live_hi_to_en=False,
            allow_live_en_to_hi=False,
        )
        meta = {**bilingual, **meta}
    src_lang: Literal["en", "hi"] = "hi" if meta.get("source_lang") == "hi" else detect_script_language(row.title)

    # 1. Entity Graph Links + Human-readable target labels
    link_rows = (
        await db.execute(
            select(EntityLink).where(or_(EntityLink.from_id == signal_id, EntityLink.to_id == signal_id))
        )
    ).scalars().all()

    dept_ids = {lk.to_id for lk in link_rows if lk.to_type == "DEPARTMENT"}
    geo_ids = {lk.to_id for lk in link_rows if lk.to_type == "GEO_REGION"}
    linked_flow_ids = {lk.to_id for lk in link_rows if lk.to_type == "FISCAL_FLOW"}

    proof_rows = (
        await db.execute(
            select(ProofDocument)
            .where(ProofDocument.signal_id == signal_id)
            .order_by(desc(ProofDocument.verification_status == "VERIFIED_ARCHIVED"), desc(ProofDocument.discovered_at))
        )
    ).scalars().all()
    proofs_out = [_serialize_proof(pr, signal_title=row.title) for pr in proof_rows]

    label_map: dict[uuid.UUID, str] = {
        pr.proof_id: f"[{pr.file_type}] {pr.document_title or pr.document_url}"
        for pr in proof_rows
    }
    if dept_ids:
        for d in (await db.execute(select(Department).where(Department.department_id.in_(dept_ids)))).scalars().all():
            label_map[d.department_id] = d.name
    if geo_ids:
        for g in (await db.execute(select(GeoRegion).where(GeoRegion.region_id.in_(geo_ids)))).scalars().all():
            label_map[g.region_id] = g.name

    explicit_flows: list[FiscalFlow] = []
    if linked_flow_ids:
        explicit_flows = list(
            (await db.execute(select(FiscalFlow).where(FiscalFlow.flow_id.in_(linked_flow_ids)))).scalars().all()
        )
        for fl in explicit_flows:
            label_map[fl.flow_id] = f"{fl.category} ({fl.fiscal_year})"

    resolved_links = [
        ResolvedEntityLinkOut(
            link_id=lk.link_id,
            from_type=lk.from_type,
            from_id=lk.from_id,
            to_type=lk.to_type,
            to_id=lk.to_id,
            relation_type=lk.relation_type,
            confidence_score=lk.confidence_score,
            target_label=label_map.get(lk.to_id if lk.from_id == signal_id else lk.from_id),
        )
        for lk in link_rows
    ]

    # 2. Linked Ministry Budget (fiscal_flows)
    tokens = _ministry_search_tokens(row.ministry_or_agency, meta.get("title_en") or row.title)
    flows_out: list[LinkedFiscalFlowOut] = []
    seen_flow_ids: set[uuid.UUID] = set()

    for fl in explicit_flows:
        seen_flow_ids.add(fl.flow_id)
        flows_out.append(
            LinkedFiscalFlowOut(
                flow_id=fl.flow_id,
                fiscal_year=fl.fiscal_year,
                flow_stage=fl.flow_stage,
                category=fl.category,
                sub_category=fl.sub_category,
                ministry_name=fl.ministry_name,
                demand_no=fl.demand_no,
                major_head_code=fl.major_head_code,
                account_type=fl.account_type,
                amount_inr=fl.amount_inr,
                budget_estimate_inr=fl.budget_estimate_inr,
                revised_estimate_inr=fl.revised_estimate_inr,
                share_pct=fl.share_pct,
                link_source="ENTITY_GRAPH",
            )
        )

    if tokens:
        token_clauses = [
            or_(
                FiscalFlow.ministry_name.ilike(f"%{tok}%"),
                FiscalFlow.category.ilike(f"%{tok}%"),
                FiscalFlow.sub_category.ilike(f"%{tok}%"),
            )
            for tok in tokens
        ]
        matched_flows = (
            await db.execute(
                select(FiscalFlow)
                .where(
                    FiscalFlow.fiscal_year == "FY2026-27",
                    FiscalFlow.period == "ANNUAL",
                    or_(*token_clauses),
                )
                .order_by(FiscalFlow.depth_level.asc(), FiscalFlow.amount_inr.desc())
                .limit(10)
            )
        ).scalars().all()
        for fl in matched_flows:
            if fl.flow_id in seen_flow_ids:
                continue
            seen_flow_ids.add(fl.flow_id)
            flows_out.append(
                LinkedFiscalFlowOut(
                    flow_id=fl.flow_id,
                    fiscal_year=fl.fiscal_year,
                    flow_stage=fl.flow_stage,
                    category=fl.category,
                    sub_category=fl.sub_category,
                    ministry_name=fl.ministry_name,
                    demand_no=fl.demand_no,
                    major_head_code=fl.major_head_code,
                    account_type=fl.account_type,
                    amount_inr=fl.amount_inr,
                    budget_estimate_inr=fl.budget_estimate_inr,
                    revised_estimate_inr=fl.revised_estimate_inr,
                    share_pct=fl.share_pct,
                    link_source="MINISTRY_MATCH",
                )
            )
            if len(flows_out) >= 6:
                break

    # 3. Linked Workforce Strength (Phase 8)
    workforce_out: LinkedWorkforceSummaryOut | None = None
    wf_rows: list[WorkforceStrength] = []
    if tokens:
        wf_clauses = [
            or_(
                WorkforceStrength.ministry_or_state.ilike(f"%{tok}%"),
                WorkforceStrength.department_name.ilike(f"%{tok}%"),
            )
            for tok in tokens
        ]
        wf_rows = list(
            (
                await db.execute(
                    select(WorkforceStrength)
                    .where(WorkforceStrength.fiscal_year == "FY2026-27", or_(*wf_clauses))
                    .order_by(WorkforceStrength.sanctioned_strength.desc())
                    .limit(12)
                )
            ).scalars().all()
        )
    if not wf_rows and row.state:
        wf_rows = list(
            (
                await db.execute(
                    select(WorkforceStrength)
                    .where(
                        WorkforceStrength.fiscal_year == "FY2026-27",
                        WorkforceStrength.ministry_or_state.ilike(f"%{row.state.strip()}%"),
                    )
                    .order_by(WorkforceStrength.sanctioned_strength.desc())
                    .limit(12)
                )
            ).scalars().all()
        )

    if wf_rows:
        primary_entity = wf_rows[0].ministry_or_state
        entity_rows = [w for w in wf_rows if w.ministry_or_state == primary_entity]
        tot_sanc = sum(w.sanctioned_strength for w in entity_rows)
        tot_fill = sum(w.filled_strength for w in entity_rows)
        tot_vac = sum(w.vacant_strength for w in entity_rows)
        tot_pay = sum((w.pay_and_allowances_inr or Decimal("0") for w in entity_rows), Decimal("0"))
        grp_map: dict[str, dict[str, int]] = {}
        for w in entity_rows:
            g = grp_map.setdefault(w.service_group, {"s": 0, "f": 0, "v": 0})
            g["s"] += w.sanctioned_strength
            g["f"] += w.filled_strength
            g["v"] += w.vacant_strength
        groups_out = [
            LinkedWorkforceGroupOut(
                service_group=grp,
                sanctioned_strength=vals["s"],
                filled_strength=vals["f"],
                vacant_strength=vals["v"],
                vacancy_rate_pct=round((vals["v"] / vals["s"]) * 100.0, 2) if vals["s"] else 0.0,
            )
            for grp, vals in sorted(grp_map.items())
        ]
        workforce_out = LinkedWorkforceSummaryOut(
            fiscal_year=entity_rows[0].fiscal_year,
            entity_level=entity_rows[0].entity_level,
            ministry_or_state=primary_entity,
            total_sanctioned=tot_sanc,
            total_filled=tot_fill,
            total_vacant=tot_vac,
            vacancy_rate_pct=round((tot_vac / tot_sanc) * 100.0, 2) if tot_sanc else 0.0,
            pay_and_allowances_inr=tot_pay if tot_pay > 0 else None,
            groups=groups_out,
        )

    # 4. Related Public Tenders
    tender_clauses = []
    if row.department_id:
        tender_clauses.append(Tender.department_id == row.department_id)
    if row.state:
        tender_clauses.append(Tender.state.ilike(row.state.strip()))
    for tok in tokens[:3]:
        tender_clauses.append(Tender.title.ilike(f"%{tok}%"))

    related_tenders: list[LinkedTenderOut] = []
    if tender_clauses:
        t_rows = (
            await db.execute(
                select(Tender, Department.name.label("dept_name"))
                .outerjoin(Department, Tender.department_id == Department.department_id)
                .where(or_(*tender_clauses))
                .order_by(Tender.estimated_value_inr.desc().nullslast(), Tender.created_at.desc())
                .limit(6)
            )
        ).all()
        related_tenders = [
            LinkedTenderOut(
                tender_id=t.tender_id,
                official_ref_no=t.official_ref_no,
                title=t.title,
                department_name=dept_name,
                estimated_value_inr=t.estimated_value_inr,
                status=t.status,
                state=t.state,
                district=t.district,
                bid_close_date=t.bid_close_date,
            )
            for t, dept_name in t_rows
        ]

    return ScrapedSignalDetailOut(
        signal_id=row.signal_id,
        scraper_code=row.scraper_code,
        signal_type=row.signal_type,
        external_id=row.external_id,
        title=row.title,
        summary=row.summary,
        source_lang=src_lang,
        title_en=meta.get("title_en"),
        title_hi=meta.get("title_hi"),
        summary_en=meta.get("summary_en"),
        summary_hi=meta.get("summary_hi"),
        translation_mode=meta.get("translation_mode"),
        ministry_or_agency=row.ministry_or_agency,
        state=row.state,
        amount_inr=row.amount_inr,
        severity_or_tag=row.severity_or_tag,
        published_at=row.published_at,
        source_url=row.source_url,
        content_hash=row.content_hash,
        raw_metadata_json=meta,
        scraped_at=row.scraped_at,
        data_provenance=classify_signal_provenance(meta, external_id=row.external_id),
        entity_links_count=len(resolved_links),
        entity_links=resolved_links,
        fiscal_flows=flows_out,
        workforce=workforce_out,
        related_tenders=related_tenders,
        proof_documents_count=len(proofs_out),
        has_verified_proof=any(pr.verification_status == "VERIFIED_ARCHIVED" for pr in proof_rows),
        primary_proof_raw_doc_id=next(
            (pr.raw_doc_id for pr in proof_rows if pr.verification_status == "VERIFIED_ARCHIVED" and pr.raw_doc_id),
            None,
        ),
        proof_documents=proofs_out,
    )


@scrapers_router.get("/scrapers/runs", response_model=list[ScraperRunOut], tags=["scrapers"])
async def list_scraper_runs(
    scraper_code: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[ScraperRunOut]:
    """Return recent live & scheduled scraper execution telemetry."""
    stmt = select(ScraperRun)
    if scraper_code and scraper_code.upper() != "ALL":
        stmt = stmt.where(ScraperRun.scraper_code == scraper_code.strip().lower())
    rows = (await db.execute(stmt.order_by(desc(ScraperRun.started_at)).limit(limit))).scalars().all()
    return [ScraperRunOut.model_validate(r) for r in rows]


@scrapers_router.get("/exports/signals", tags=["exports"])
async def export_scraped_signals(
    format: Literal["json", "csv"] = Query(default="csv"),
    scraper_code: str | None = Query(default=None),
    _auth: AuthPrincipal | None = Depends(enforce_optional_key_scope("read:exports")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Open Data bulk export for Phase 9 live scraped civic signals (including HI/EN translations)."""
    stmt = select(ScrapedSignal).order_by(desc(ScrapedSignal.scraped_at))
    if scraper_code and scraper_code.upper() != "ALL":
        stmt = stmt.where(ScrapedSignal.scraper_code == scraper_code.strip().lower())
    rows = (await db.execute(stmt)).scalars().all()
    records = [
        {
            "scraper_code": r.scraper_code,
            "signal_type": r.signal_type,
            "external_id": r.external_id,
            "severity_or_tag": r.severity_or_tag,
            "source_lang": (r.raw_metadata_json or {}).get("source_lang", "en"),
            "title": r.title,
            "title_en": (r.raw_metadata_json or {}).get("title_en", r.title),
            "title_hi": (r.raw_metadata_json or {}).get("title_hi", ""),
            "ministry_or_agency": r.ministry_or_agency or "",
            "state": r.state or "",
            "amount_inr": str(r.amount_inr) if r.amount_inr is not None else "",
            "published_at": r.published_at.isoformat() if r.published_at else "",
            "source_url": r.source_url,
        }
        for r in rows
    ]
    if format == "json":
        return JSONResponse(content={"count": len(records), "records": records})
    return Response(
        content=serialize_records_to_csv(records),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="govconnect_live_signals.csv"'},
    )


@scrapers_router.get(
    "/scrapers/proofs/summary",
    response_model=ProofVaultSummaryResponse,
    tags=["scrapers"],
)
async def get_proof_vault_summary(db: AsyncSession = Depends(get_db)) -> ProofVaultSummaryResponse:
    """Phase 10.4b Proof Vault coverage telemetry across all 15 live civic scrapers."""
    sig_counts = {
        code: int(cnt)
        for code, cnt in (
            await db.execute(
                select(ScrapedSignal.scraper_code, func.count(ScrapedSignal.signal_id)).group_by(
                    ScrapedSignal.scraper_code
                )
            )
        ).all()
    }
    total_signals = sum(sig_counts.values())

    proofs = (await db.execute(select(ProofDocument))).scalars().all()
    verified_signals_global: set[uuid.UUID] = set()
    by_file_type_global: dict[str, int] = {}
    verified_count = 0
    discovered_count = 0
    failed_count = 0
    total_bytes = 0
    total_pii = 0

    per_scraper: dict[str, dict] = {}
    for p in proofs:
        bucket = per_scraper.setdefault(
            p.scraper_code, {"signals": set(), "verified": 0, "file_types": {}}
        )
        if p.verification_status == "VERIFIED_ARCHIVED":
            verified_count += 1
            verified_signals_global.add(p.signal_id)
            bucket["signals"].add(p.signal_id)
            bucket["verified"] += 1
            by_file_type_global[p.file_type] = by_file_type_global.get(p.file_type, 0) + 1
            bucket["file_types"][p.file_type] = bucket["file_types"].get(p.file_type, 0) + 1
            total_bytes += int(p.byte_size or 0)
            total_pii += int(p.pii_redactions or 0)
        elif p.verification_status == "DISCOVERED_ONLY":
            discovered_count += 1
        else:
            failed_count += 1

    scraper_rows: list[ScraperProofCoverageOut] = []
    for code, spec in SCRAPER_REGISTRY.items():
        s_total = sig_counts.get(code, 0)
        b = per_scraper.get(code, {"signals": set(), "verified": 0, "file_types": {}})
        s_with_proof = len(b["signals"])
        scraper_rows.append(
            ScraperProofCoverageOut(
                scraper_code=code,
                display_name=spec.display_name,
                total_signals=s_total,
                signals_with_proof=s_with_proof,
                verified_proofs=b["verified"],
                proof_coverage_pct=round((s_with_proof / s_total) * 100.0, 1) if s_total > 0 else 0.0,
                file_types=b["file_types"],
            )
        )

    return ProofVaultSummaryResponse(
        total_signals=total_signals,
        signals_with_verified_proof=len(verified_signals_global),
        overall_coverage_pct=(
            round((len(verified_signals_global) / total_signals) * 100.0, 1) if total_signals > 0 else 0.0
        ),
        total_proofs=len(proofs),
        verified_proofs=verified_count,
        discovered_only_proofs=discovered_count,
        failed_proofs=failed_count,
        total_bytes_archived=total_bytes,
        total_pii_redactions=total_pii,
        by_file_type=by_file_type_global,
        scrapers=scraper_rows,
    )


@scrapers_router.get(
    "/scrapers/proofs",
    response_model=PaginatedResponse[ProofDocumentOut],
    tags=["scrapers"],
)
async def list_proof_documents(
    scraper_code: str | None = Query(default=None),
    file_type: str | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    signal_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ProofDocumentOut]:
    """Browse verified official PDF, CSV, TXT, XLSX, and DOCX proof documents harvested from government portals."""
    stmt = select(ProofDocument, ScrapedSignal.title.label("sig_title")).outerjoin(
        ScrapedSignal, ProofDocument.signal_id == ScrapedSignal.signal_id
    )
    count_stmt = select(func.count(ProofDocument.proof_id))

    filters = []
    if scraper_code and scraper_code.upper() != "ALL":
        filters.append(ProofDocument.scraper_code == scraper_code.strip().lower())
    if file_type and file_type.upper() != "ALL":
        filters.append(ProofDocument.file_type == file_type.strip().upper())
    if verification_status and verification_status.upper() != "ALL":
        filters.append(ProofDocument.verification_status == verification_status.strip().upper())
    if signal_id is not None:
        filters.append(ProofDocument.signal_id == signal_id)
    if q:
        pat = f"%{q.strip()}%"
        filters.append(
            or_(
                ProofDocument.document_title.ilike(pat),
                ProofDocument.document_url.ilike(pat),
                ProofDocument.extracted_text_preview.ilike(pat),
            )
        )

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (
        await db.execute(
            stmt.order_by(desc(ProofDocument.fetched_at).nullslast(), desc(ProofDocument.discovered_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    items = [_serialize_proof(p, signal_title=sig_title) for p, sig_title in rows]
    return PaginatedResponse[ProofDocumentOut](total=total, page=page, page_size=page_size, items=items)


@scrapers_router.post(
    "/scrapers/proofs/harvest",
    response_model=ProofHarvestResponse,
    tags=["scrapers"],
)
async def trigger_proof_harvest(
    scraper_code: str = Query(default="all", description="Scraper code or 'all'"),
    signal_id: uuid.UUID | None = Query(default=None, description="Optional single signal_id to harvest proofs for"),
    max_signals: int = Query(default=25, ge=1, le=100),
    max_proofs_per_signal: int = Query(default=3, ge=1, le=8),
    only_missing: bool = Query(default=True, description="Skip signals that already have verified proofs"),
    _principal: AuthPrincipal = Depends(require_scope("write:scrapers")),
) -> ProofHarvestResponse:
    """Trigger Phase 10.4b official document proof harvesting (PDF/CSV/TXT/XLSX) on demand."""
    normalized = scraper_code.strip().lower()
    if signal_id is None and normalized != "all" and normalized not in SCRAPER_REGISTRY:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown scraper_code '{scraper_code}'. Allowed: all, {', '.join(SCRAPER_REGISTRY.keys())}",
        )

    def _run_harvest() -> dict:
        with SessionLocal() as sync_session:
            return harvest_proofs_from_db(
                sync_session,
                scraper_code=normalized,
                signal_id=signal_id,
                max_signals=max_signals,
                max_proofs_per_signal=max_proofs_per_signal,
                only_missing=only_missing,
            )

    res = await run_in_threadpool(_run_harvest)
    return ProofHarvestResponse(**res)
