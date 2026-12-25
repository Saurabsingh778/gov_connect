"""Phase 5 Hybrid Search Indexer: builds/updates `search_chunks` across tenders, projects & officials."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import (
    ContractAward,
    Contractor,
    DebarmentOrder,
        DistrictWork,
        EnvironmentalClearance,
        LandGazetteNotice,
    ProofDocument,
    SovereignYieldAuction,
    Department,
    FiscalFlow,
    OfficialDirectory,
    PayPensionOutflow,
    Project,
    PublicPostingCircular,
    ScrapedSignal,
    SearchChunk,
    Tender,
    WorkforceStrength,
)
from services.intelligence.embeddings import embed_text


def _upsert_chunk(
    session: Session,
    *,
    entity_type: str,
    entity_id: uuid.UUID,
    title: str,
    content: str,
    metadata: dict[str, Any],
) -> bool:
    content_hash = hashlib.sha256(f"{title}\n{content}".encode("utf-8")).hexdigest()
    embedding = embed_text(f"{title} {content}")
    stmt = (
        pg_insert(SearchChunk)
        .values(
            chunk_id=uuid.uuid4(),
            entity_type=entity_type,
            entity_id=entity_id,
            title=title,
            content=content,
            metadata_json=metadata,
            embedding_json=embedding,
            content_hash=content_hash,
            indexed_at=datetime.now(timezone.utc),
        )
        .on_conflict_do_update(
            constraint="uq_search_chunks_entity",
            set_={
                "title": title,
                "content": content,
                "metadata_json": metadata,
                "embedding_json": embedding,
                "content_hash": content_hash,
                "indexed_at": datetime.now(timezone.utc),
            },
        )
    )
    session.execute(stmt)
    return True



def index_scraped_signals(session: Session, signals: list[ScrapedSignal]) -> int:
    """Idempotently index a batch of ScrapedSignal rows (including Phase 10.1 Parliament Q&A & CGA actuals)."""
    indexed = 0
    for s in signals:
        meta = dict(s.raw_metadata_json or {})
        extra_bits: list[str] = []

        # Enrich with Parliamentary Q&A structured facts (house, Q.no, districts, vacancies, scheme dues)
        if s.signal_type == "PARLIAMENT_QA":
            house = str(meta.get("house") or "").replace("_", " ")
            q_no = meta.get("question_no")
            if house or q_no:
                extra_bits.append(f"{house} Question {q_no or ''}".strip())
            districts = meta.get("districts")
            if isinstance(districts, list) and districts:
                extra_bits.append("Districts: " + ", ".join(str(d) for d in districts[:10]))
            wf = meta.get("workforce_disclosure")
            if isinstance(wf, dict) and wf.get("sanctioned_strength"):
                extra_bits.append(
                    f"Sanctioned {wf['sanctioned_strength']} Filled {wf.get('filled_strength')} "
                    f"Vacant {wf.get('vacant_strength')} ({wf.get('vacancy_rate_pct')}% vacancy)"
                )
            sd = meta.get("scheme_dues")
            if isinstance(sd, dict) and sd.get("scheme_name"):
                extra_bits.append(f"Scheme {sd['scheme_name']} utilization {sd.get('utilization_pct') or ''}%")
            hd = meta.get("highway_delays")
            if isinstance(hd, dict) and hd.get("delayed_projects_count"):
                extra_bits.append(f"{hd['delayed_projects_count']} delayed highway projects")

        # Enrich with CGA Monthly Accounts actuals
        if s.signal_type == "CGA_MONTHLY_ACTUAL":
            cga = meta.get("cga_metrics")
            if isinstance(cga, dict):
                for m_key in ("total_receipts", "total_expenditure", "capital_expenditure", "fiscal_deficit"):
                    m_val = cga.get(m_key)
                    if isinstance(m_val, dict) and m_val.get("actual_cr") is not None:
                        pct = f" ({m_val['pct_of_be']}% of BE)" if m_val.get("pct_of_be") is not None else ""
                        extra_bits.append(f"{m_key.replace('_', ' ')} Rs {m_val['actual_cr']} Cr{pct}")

        # Enrich with Phase 10.2 Contractor Award / Debarment structured facts
        if s.signal_type in ("CONTRACT_AWARD", "DEBARMENT_ORDER"):
            if meta.get("contractor_name"):
                extra_bits.append(f"Contractor {meta['contractor_name']}")
            if meta.get("tender_ref_no"):
                extra_bits.append(f"Tender {meta['tender_ref_no']}")
            if meta.get("bidder_count") is not None:
                extra_bits.append(f"Bidders {meta['bidder_count']}")
            if meta.get("reason_category"):
                extra_bits.append(f"Reason {meta['reason_category']}")

        title = f"[{s.severity_or_tag}] {s.title}"
        content = " ".join(
            part
            for part in (
                s.scraper_code,
                s.signal_type,
                s.ministry_or_agency or "",
                s.state or "",
                f"INR {s.amount_inr}" if s.amount_inr is not None else "",
                s.summary or "",
                *extra_bits,
            )
            if part
        )
        _upsert_chunk(
            session,
            entity_type="SCRAPED_SIGNAL",
            entity_id=s.signal_id,
            title=title,
            content=content,
            metadata={
                "scraper_code": s.scraper_code,
                "signal_type": s.signal_type,
                "severity": s.severity_or_tag,
                "state": s.state,
                "districts": meta.get("districts") if isinstance(meta.get("districts"), list) else None,
                "house": meta.get("house"),
                "question_no": meta.get("question_no"),
                "data_provenance": meta.get("data_provenance") or "OFFICIAL",
                "value_inr": str(s.amount_inr) if s.amount_inr is not None else None,
                "source_url": s.source_url,
            },
        )
        indexed += 1
    return indexed


def index_proof_documents(session: Session, proofs: list[ProofDocument] | None = None) -> int:
    """Index verified official proof documents (PDF/CSV/TXT/XLSX) into `search_chunks` for RAG Q&A citations."""
    rows = (
        proofs
        if proofs is not None
        else list(
            session.execute(
                select(ProofDocument).where(ProofDocument.verification_status == "VERIFIED_ARCHIVED")
            )
            .scalars()
            .all()
        )
    )
    indexed = 0
    for p in rows:
        if p.verification_status != "VERIFIED_ARCHIVED":
            continue
        title = f"[{p.file_type} PROOF] {p.document_title or p.scraper_code}"
        content = " ".join(
            part
            for part in (
                p.scraper_code,
                p.file_type,
                p.document_title or "",
                f"Pages {p.page_count}" if p.page_count else "",
                f"Rows {p.row_count}" if p.row_count else "",
                f"INR {p.extracted_amount_inr}" if p.extracted_amount_inr is not None else "",
                p.extracted_text_preview or "",
            )
            if part
        )
        _upsert_chunk(
            session,
            entity_type="PROOF_DOCUMENT",
            entity_id=p.proof_id,
            title=title[:280],
            content=content[:3000],
            metadata={
                "scraper_code": p.scraper_code,
                "signal_id": str(p.signal_id),
                "raw_doc_id": str(p.raw_doc_id) if p.raw_doc_id else None,
                "file_type": p.file_type,
                "sha256_hash": p.sha256_hash,
                "document_url": p.document_url,
                "value_inr": str(p.extracted_amount_inr) if p.extracted_amount_inr is not None else None,
                "data_provenance": "OFFICIAL",
            },
        )
        indexed += 1
    return indexed


def index_all_search_chunks(session: Session) -> dict[str, int]:
    """Idempotently index all live tenders, projects, and official directory records into `search_chunks`."""
    dept_by_id = {
        d.department_id: d.name for d in session.execute(select(Department)).scalars().all()
    }

    counts = {
        "tenders_indexed": 0,
        "projects_indexed": 0,
        "officials_indexed": 0,
        "fiscal_flows_indexed": 0,
        "workforce_indexed": 0,
        "pay_pension_indexed": 0,
        "circulars_indexed": 0,
        "signals_indexed": 0,
        "contractors_indexed": 0,
        "contract_awards_indexed": 0,
        "debarments_indexed": 0,
        "district_works_indexed": 0,
        "clearances_indexed": 0,
        "land_gazettes_indexed": 0,
        "sovereign_yields_indexed": 0,
        "proof_documents_indexed": 0,
    }

    for t in session.execute(select(Tender)).scalars().all():
        dept = dept_by_id.get(t.department_id, "") if t.department_id else ""
        content = " ".join(
            part
            for part in (
                t.official_ref_no,
                dept,
                t.state or "",
                t.district or "",
                t.status,
                f"INR {t.estimated_value_inr}" if t.estimated_value_inr is not None else "",
            )
            if part
        )
        _upsert_chunk(
            session,
            entity_type="TENDER",
            entity_id=t.tender_id,
            title=t.title,
            content=content,
            metadata={
                "ref_no": t.official_ref_no,
                "department_name": dept or None,
                "state": t.state,
                "district": t.district,
                "status": t.status,
                "value_inr": str(t.estimated_value_inr) if t.estimated_value_inr is not None else None,
            },
        )
        counts["tenders_indexed"] += 1

    for p in session.execute(select(Project)).scalars().all():
        dept = dept_by_id.get(p.department_id, "") if p.department_id else ""
        content = " ".join(
            part
            for part in (
                p.official_project_code or "",
                p.sector,
                dept,
                p.state or "India",
                p.district or "",
                p.status,
                f"INR {p.sanctioned_budget_inr}" if p.sanctioned_budget_inr is not None else "",
            )
            if part
        )
        _upsert_chunk(
            session,
            entity_type="PROJECT",
            entity_id=p.project_id,
            title=p.name,
            content=content,
            metadata={
                "code": p.official_project_code,
                "sector": p.sector,
                "department_name": dept or None,
                "state": p.state or "India",
                "district": p.district,
                "status": p.status,
                "value_inr": str(p.sanctioned_budget_inr) if p.sanctioned_budget_inr is not None else None,
            },
        )
        counts["projects_indexed"] += 1

    for o in session.execute(select(OfficialDirectory)).scalars().all():
        dept = dept_by_id.get(o.department_id, "")
        title = f"{o.officer_name or 'Official'} — {o.designation}"
        content = " ".join(
            part for part in (o.designation, dept, o.jurisdiction or "", o.office_email or "") if part
        )
        _upsert_chunk(
            session,
            entity_type="OFFICIAL",
            entity_id=o.record_id,
            title=title,
            content=content,
            metadata={
                "designation": o.designation,
                "department_name": dept or None,
                "jurisdiction": o.jurisdiction,
                "office_email": o.office_email,
            },
        )
        counts["officials_indexed"] += 1


    for f in session.execute(select(FiscalFlow).where(FiscalFlow.period == "ANNUAL")).scalars().all():
        title = f"{f.fiscal_year} {f.flow_stage.title()}: {f.category}"
        cr_val = f.amount_inr / 10000000
        content = " ".join(
            part
            for part in (
                f.fiscal_year,
                f.estimate_type,
                f.flow_stage,
                f.category,
                f.sub_category or "",
                f.method,
                f"INR {cr_val:,.0f} Crore",
                f"{f.share_pct}% share" if f.share_pct is not None else "",
                f.notes or "",
            )
            if part
        )
        _upsert_chunk(
            session,
            entity_type="FISCAL_FLOW",
            entity_id=f.flow_id,
            title=title,
            content=content,
            metadata={
                "fiscal_year": f.fiscal_year,
                "flow_stage": f.flow_stage,
                "method": f.method,
                "state": f.state or "India",
                "value_inr": str(f.amount_inr),
                "share_pct": f.share_pct,
            },
        )
        counts["fiscal_flows_indexed"] += 1


    for w in session.execute(
        select(WorkforceStrength).where(WorkforceStrength.fiscal_year == "FY2026-27")
    ).scalars().all():
        title = f"{w.fiscal_year} Workforce ({w.service_group}): {w.ministry_or_state} — {w.department_name}"
        content = (
            f"{w.fiscal_year} {w.entity_level} {w.ministry_or_state} {w.department_name} {w.service_group} "
            f"Sanctioned {w.sanctioned_strength:,} Filled {w.filled_strength:,} Vacant {w.vacant_strength:,} "
            f"Vacancy Rate {w.vacancy_rate_pct}% {w.notes or ''}"
        )
        _upsert_chunk(
            session,
            entity_type="WORKFORCE",
            entity_id=w.strength_id,
            title=title,
            content=content,
            metadata={
                "fiscal_year": w.fiscal_year,
                "entity_level": w.entity_level,
                "ministry_or_state": w.ministry_or_state,
                "service_group": w.service_group,
                "vacancy_rate_pct": w.vacancy_rate_pct,
            },
        )
        counts["workforce_indexed"] += 1

    for pp in session.execute(select(PayPensionOutflow)).scalars().all():
        cr_val = pp.amount_inr / 10000000
        title = f"{pp.fiscal_year} {pp.component_type}: {pp.ministry_or_head}"
        content = (
            f"{pp.fiscal_year} {pp.component_type} {pp.ministry_or_head} Major Head {pp.major_head_code or ''} "
            f"INR {cr_val:,.0f} Crore {pp.share_of_rev_exp_pct}% of Union Revenue Expenditure {pp.notes or ''}"
        )
        _upsert_chunk(
            session,
            entity_type="PAY_PENSION",
            entity_id=pp.outflow_id,
            title=title,
            content=content,
            metadata={
                "fiscal_year": pp.fiscal_year,
                "component_type": pp.component_type,
                "linked_flow_code": pp.linked_flow_code,
                "share_of_rev_exp_pct": pp.share_of_rev_exp_pct,
            },
        )
        counts["pay_pension_indexed"] += 1

    for c in session.execute(select(PublicPostingCircular)).scalars().all():
        title = f"{c.order_ref_no} ({c.cadre_service} {c.circular_type}): {c.title}"
        content = (
            f"{c.order_ref_no} {c.cadre_service} {c.officer_name} from {c.from_designation or ''} "
            f"to {c.to_designation} {c.to_department} {c.ministry_or_state} effective {c.effective_date}"
        )
        _upsert_chunk(
            session,
            entity_type="POSTING_CIRCULAR",
            entity_id=c.circular_id,
            title=title,
            content=content,
            metadata={
                "order_ref_no": c.order_ref_no,
                "cadre_service": c.cadre_service,
                "circular_type": c.circular_type,
                "ministry_or_state": c.ministry_or_state,
            },
        )
        counts["circulars_indexed"] += 1

    counts["signals_indexed"] = index_scraped_signals(session, list(session.execute(select(ScrapedSignal)).scalars().all()))

    contractor_names_by_id: dict[uuid.UUID, str] = {}
    for c in session.execute(select(Contractor)).scalars().all():
        contractor_names_by_id[c.contractor_id] = c.canonical_name
        title = f"Contractor: {c.canonical_name} ({c.risk_level} Risk)"
        content = (
            f"{c.canonical_name} {c.entity_type} {c.headquarters_state or ''} {c.primary_sector or ''} "
            f"Awards {c.total_awards_count} Value INR {c.total_award_value_inr} "
            f"Active Debarments {c.active_debarments_count} Risk Score {c.risk_score}"
        )
        _upsert_chunk(
            session,
            entity_type="CONTRACTOR",
            entity_id=c.contractor_id,
            title=title,
            content=content,
            metadata={
                "contractor_name": c.canonical_name,
                "state": c.headquarters_state or "India",
                "sector": c.primary_sector,
                "status": "DEBARRED" if c.is_debarred else c.risk_level,
                "value_inr": str(c.total_award_value_inr),
                "data_provenance": c.data_provenance,
            },
        )
        counts["contractors_indexed"] += 1

    for a in session.execute(select(ContractAward)).scalars().all():
        cname = contractor_names_by_id.get(a.contractor_id, "Contractor")
        title = f"Contract Award ({a.award_ref_no}): {a.title} — {cname}"
        content = (
            f"{a.award_ref_no} {a.tender_ref_no or ''} {cname} {a.ministry_or_agency or ''} "
            f"{a.sector or ''} {a.state or ''} INR {a.award_value_inr or ''} Bidders {a.bidder_count or ''}"
        )
        _upsert_chunk(
            session,
            entity_type="CONTRACT_AWARD",
            entity_id=a.award_id,
            title=title,
            content=content,
            metadata={
                "ref_no": a.award_ref_no,
                "contractor_name": cname,
                "state": a.state or "India",
                "sector": a.sector,
                "status": a.completion_status,
                "value_inr": str(a.award_value_inr) if a.award_value_inr is not None else None,
                "data_provenance": a.data_provenance,
            },
        )
        counts["contract_awards_indexed"] += 1

    for d in session.execute(select(DebarmentOrder)).scalars().all():
        cname = contractor_names_by_id.get(d.contractor_id, "Contractor")
        status_lbl = "ACTIVE_DEBARMENT" if d.is_active else "EXPIRED_DEBARMENT"
        title = f"Debarment Order ({d.order_ref_no}): {cname} — {d.reason_category}"
        content = (
            f"{d.order_ref_no} {cname} {d.issuing_authority} {d.reason_category} {d.severity} "
            f"{status_lbl} {d.state or ''} {d.reason_summary}"
        )
        _upsert_chunk(
            session,
            entity_type="DEBARMENT_ORDER",
            entity_id=d.debarment_id,
            title=title,
            content=content,
            metadata={
                "ref_no": d.order_ref_no,
                "contractor_name": cname,
                "state": d.state or "India",
                "sector": d.reason_category,
                "status": status_lbl,
                "data_provenance": d.data_provenance,
            },
        )
        counts["debarments_indexed"] += 1

    for w in session.execute(select(DistrictWork)).scalars().all():
        title = f"{w.scheme} ({w.district}, {w.state}): {w.title}"
        content = (
            f"{w.work_ref_no} {w.scheme} {w.district} {w.state} {w.block_or_constituency or ''} "
            f"{w.sector} {w.status} {w.implementing_agency or ''} {w.title}"
        )
        _upsert_chunk(
            session,
            entity_type="DISTRICT_WORK",
            entity_id=w.work_id,
            title=title,
            content=content,
            metadata={
                "ref_no": w.work_ref_no,
                "scheme": w.scheme,
                "state": w.state,
                "district": w.district,
                "sector": w.sector,
                "status": w.status,
                "value_inr": str(w.sanctioned_amount_inr) if w.sanctioned_amount_inr is not None else None,
                "data_provenance": w.data_provenance,
            },
        )
        counts["district_works_indexed"] += 1

    for c in session.execute(select(EnvironmentalClearance)).scalars().all():
        title = f"PARIVESH {c.clearance_type} ({c.proposal_no}): {c.project_name}"
        content = (
            f"{c.proposal_no} {c.clearance_type} {c.stage} {c.highway_or_project_code or ''} "
            f"{c.state} {c.district or ''} {c.proponent_name or ''} {c.project_name} "
            f"{'STALLED' if c.is_stalled else ''}"
        )
        _upsert_chunk(
            session,
            entity_type="ENV_CLEARANCE",
            entity_id=c.clearance_id,
            title=title,
            content=content,
            metadata={
                "ref_no": c.proposal_no,
                "state": c.state,
                "district": c.district,
                "sector": c.sector,
                "status": "STALLED" if c.is_stalled else c.stage,
                "value_inr": str(c.project_cost_inr) if c.project_cost_inr is not None else None,
                "data_provenance": c.data_provenance,
            },
        )
        counts["clearances_indexed"] += 1

    for n in session.execute(select(LandGazetteNotice)).scalars().all():
        title = f"Land Gazette {n.section_type} ({n.gazette_ref_no}): {n.title}"
        content = (
            f"{n.gazette_ref_no} {n.section_type} {n.highway_or_project_code or ''} "
            f"{n.state} {n.district or ''} {n.issuing_authority} {n.title}"
        )
        _upsert_chunk(
            session,
            entity_type="LAND_GAZETTE",
            entity_id=n.notice_id,
            title=title,
            content=content,
            metadata={
                "ref_no": n.gazette_ref_no,
                "state": n.state,
                "district": n.district,
                "sector": n.section_type,
                "status": n.section_type,
                "data_provenance": n.data_provenance,
            },
        )
        counts["land_gazettes_indexed"] += 1

    for a in session.execute(select(SovereignYieldAuction)).scalars().all():
        yield_lbl = f"{a.cut_off_yield_pct:.2f}%" if a.cut_off_yield_pct is not None else "N/A"
        spread_lbl = f"+{a.spread_over_gsec_bps:.0f} bps" if a.spread_over_gsec_bps is not None else ""
        title = f"RBI {a.instrument_category} Auction ({a.state or 'Union'}): {a.security_name} @ {yield_lbl}"
        content = (
            f"{a.auction_ref_no} {a.instrument_category} {a.security_name} {a.state or 'India'} "
            f"{a.fiscal_year} {a.auction_date or ''} Tenor {a.tenor_years or ''}Y "
            f"Cut-off Yield {yield_lbl} Spread {spread_lbl} Bid-Cover {a.bid_cover_ratio or ''}x"
        )
        _upsert_chunk(
            session,
            entity_type="SOVEREIGN_YIELD",
            entity_id=a.auction_id,
            title=title,
            content=content,
            metadata={
                "ref_no": a.auction_ref_no,
                "instrument_category": a.instrument_category,
                "state": a.state or "India",
                "fiscal_year": a.fiscal_year,
                "cut_off_yield_pct": a.cut_off_yield_pct,
                "spread_over_gsec_bps": a.spread_over_gsec_bps,
                "value_inr": str(a.accepted_amount_inr) if a.accepted_amount_inr is not None else None,
                "data_provenance": a.data_provenance,
            },
        )
        counts["sovereign_yields_indexed"] += 1

    counts["proof_documents_indexed"] = index_proof_documents(session)

    session.commit()
    return counts
