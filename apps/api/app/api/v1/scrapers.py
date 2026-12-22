"""GovConnect Phase 9 & 9.2 API Routes: Live Autonomous Civic Scrapers + Bidirectional HI<->EN Translation."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.developer import serialize_records_to_csv
from app.db.models import EntityLink, ScrapedSignal, ScraperRun
from app.db.session import get_db
from app.schemas.api import PaginatedResponse
from app.schemas.scrapers import (
    BatchTranslateResponse,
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
from services.scrapers.translator import (
    build_bilingual_metadata,
    detect_script_language,
    translate_text,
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
            )
        )

    return ScrapersStatusResponse(
        total_scrapers=len(SCRAPER_REGISTRY),
        total_signals=total_signals,
        audit_red_flags_count=audit_red_flags,
        sovereign_debt_signals_count=sovereign_debt_signals,
        total_runs=total_runs,
        scrapers=cards,
    )


@scrapers_router.post("/scrapers/run", response_model=TriggerScrapeResponse, tags=["scrapers"])
async def trigger_live_scrape(
    scraper_code: str = Query(
        default="all",
        description="Scraper code (pib_press_releases, rbi_press_releases, cag_audit_reports, dopt_pesb_postings, cppp_gem_tenders, prs_parliament_bills, gazette_sc_notices, or 'all')",
    ),
    max_items: int = Query(default=20, ge=1, le=50),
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
            return run_live_scraper(sync_session, scraper_code=normalized, max_items=max_items)

    results = await run_in_threadpool(_run_sync)
    return TriggerScrapeResponse(
        requested_scraper=normalized,
        runs_executed=len(results),
        total_items_fetched=sum(int(r.get("items_fetched", 0)) for r in results),
        total_items_new=sum(int(r.get("items_new", 0)) for r in results),
        total_entity_links_created=sum(int(r.get("entity_links_created", 0)) for r in results),
        results=results,
    )


@scrapers_router.post("/scrapers/translate", response_model=TranslateSignalResponse, tags=["scrapers"])
async def translate_scraped_signal(
    payload: TranslateSignalRequest,
    db: AsyncSession = Depends(get_db),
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
                entity_links_count=link_counts.get(r.signal_id, 0),
            )
        )
    return PaginatedResponse[ScrapedSignalOut](total=total, page=page, page_size=page_size, items=items)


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
