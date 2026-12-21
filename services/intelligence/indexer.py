"""Phase 5 Hybrid Search Indexer: builds/updates `search_chunks` across tenders, projects & officials."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import Department, FiscalFlow, OfficialDirectory, Project, SearchChunk, Tender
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


def index_all_search_chunks(session: Session) -> dict[str, int]:
    """Idempotently index all live tenders, projects, and official directory records into `search_chunks`."""
    dept_by_id = {
        d.department_id: d.name for d in session.execute(select(Department)).scalars().all()
    }

    counts = {"tenders_indexed": 0, "projects_indexed": 0, "officials_indexed": 0, "fiscal_flows_indexed": 0}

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

    session.commit()
    return counts
