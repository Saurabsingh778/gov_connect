"""Entity Resolution & Cross-Linking Graph Builder (`entity_links`).

Normalizes state/district references against the canonical `geo_regions` (LGD) spine,
links tenders, projects, official directory records, departments, and corrigendums,
and persists deduplicated edges into `entity_links`.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models import (
    DocumentVersion,
    EntityLink,
    GeoRegion,
    OfficialDirectory,
    Project,
    Tender,
)
from services.diff_engine.corrigendum_matcher import match_corrigendum_to_parent
from services.diff_engine.diff_calculator import compute_version_diff

STOPWORDS = {
    "of", "for", "and", "the", "in", "to", "at", "by", "on", "with", "under",
    "work", "works", "project", "tender", "scheme", "india", "government", "state",
}


def build_geo_lookup(regions: list[dict[str, Any]]) -> dict[str, uuid.UUID]:
    """Build a case-insensitive name + alias -> region_id lookup from `geo_regions`."""
    lookup: dict[str, uuid.UUID] = {}
    for r in regions:
        rid = r["region_id"]
        name = str(r.get("name") or "").strip().lower()
        if name:
            lookup[name] = rid
        for alias in r.get("aliases_json") or []:
            key = str(alias).strip().lower()
            if key:
                lookup[key] = rid
    return lookup


def resolve_geo_region_id(location_name: str | None, geo_lookup: dict[str, uuid.UUID]) -> uuid.UUID | None:
    if not location_name:
        return None
    key = " ".join(location_name.strip().lower().split())
    return geo_lookup.get(key)


def _extract_keywords(text: str) -> set[str]:
    tokens = re.findall(r"[a-z]{4,}", text.lower())
    return {t for t in tokens if t not in STOPWORDS}


def compute_tender_project_relevance(tender_title: str, project_name: str, same_state: bool = False) -> float:
    t_kw = _extract_keywords(tender_title)
    p_kw = _extract_keywords(project_name)
    if not t_kw or not p_kw:
        return 0.0
    overlap = len(t_kw & p_kw)
    if overlap < 2:
        return 0.0
    jaccard = overlap / max(1, len(t_kw | p_kw))
    boost = 0.25 if same_state else 0.0
    return round(min(0.95, jaccard + boost + 0.15 * min(overlap, 3)), 4)


def _insert_edge(
    session: Session,
    from_type: str,
    from_id: uuid.UUID,
    to_type: str,
    to_id: uuid.UUID,
    relation_type: str,
    confidence_score: float = 1.0,
) -> bool:
    stmt = (
        pg_insert(EntityLink)
        .values(
            link_id=uuid.uuid4(),
            from_type=from_type,
            from_id=from_id,
            to_type=to_type,
            to_id=to_id,
            relation_type=relation_type,
            confidence_score=confidence_score,
        )
        .on_conflict_do_nothing(constraint="uq_entity_links_edge")
    )
    res = session.execute(stmt)
    return bool(res.rowcount)


def build_entity_graph_and_diffs(session: Session) -> dict[str, int]:
    """Populate `entity_links` across all live tables and compute `diff_summary_json` on multi-version entities."""
    regions = [
        {"region_id": r.region_id, "name": r.name, "aliases_json": r.aliases_json}
        for r in session.execute(select(GeoRegion)).scalars().all()
    ]
    geo_lookup = build_geo_lookup(regions)

    tenders = session.execute(select(Tender)).scalars().all()
    projects = session.execute(select(Project)).scalars().all()
    officials = session.execute(select(OfficialDirectory)).scalars().all()

    counts = {
        "tender_dept_links": 0,
        "tender_geo_links": 0,
        "project_dept_links": 0,
        "project_geo_links": 0,
        "official_dept_links": 0,
        "corrigendum_links": 0,
        "tender_project_links": 0,
        "version_diffs_computed": 0,
    }

    # 1. Tender -> Department & GeoRegion edges
    tender_dicts: list[dict[str, Any]] = []
    for t in tenders:
        if t.department_id:
            counts["tender_dept_links"] += int(
                _insert_edge(session, "TENDER", t.tender_id, "DEPARTMENT", t.department_id, "ISSUED_BY", 1.0)
            )
        geo_id = resolve_geo_region_id(t.district, geo_lookup) or resolve_geo_region_id(t.state, geo_lookup)
        if geo_id:
            counts["tender_geo_links"] += int(
                _insert_edge(session, "TENDER", t.tender_id, "GEO_REGION", geo_id, "LOCATED_IN", 0.95)
            )
        tender_dicts.append(
            {
                "tender_id": t.tender_id,
                "official_ref_no": t.official_ref_no,
                "title": t.title,
                "department_id": t.department_id,
                "is_corrigendum": t.status == "EXTENDED" or "corrigendum" in t.title.lower(),
            }
        )

    # 2. Project -> Department & GeoRegion edges
    for p in projects:
        if p.department_id:
            counts["project_dept_links"] += int(
                _insert_edge(session, "PROJECT", p.project_id, "DEPARTMENT", p.department_id, "IMPLEMENTED_BY", 1.0)
            )
        geo_id = resolve_geo_region_id(p.district, geo_lookup) or resolve_geo_region_id(p.state, geo_lookup)
        if geo_id:
            counts["project_geo_links"] += int(
                _insert_edge(session, "PROJECT", p.project_id, "GEO_REGION", geo_id, "LOCATED_IN", 0.95)
            )

    # 3. OfficialDirectory -> Department edges
    for o in officials:
        counts["official_dept_links"] += int(
            _insert_edge(session, "OFFICIAL", o.record_id, "DEPARTMENT", o.department_id, "OVERSEES", 1.0)
        )

    # 4. Corrigendum -> Parent Tender (`AMENDS`) edges
    for td in tender_dicts:
        if not td["is_corrigendum"]:
            continue
        match = match_corrigendum_to_parent(td, tender_dicts)
        if match:
            counts["corrigendum_links"] += int(
                _insert_edge(
                    session,
                    "TENDER",
                    match.corrigendum_tender_id,
                    "TENDER",
                    match.parent_tender_id,
                    "AMENDS",
                    match.confidence_score,
                )
            )

    # 5. Tender -> Project cross-links (keyword + state relevance >= 0.72)
    for t in tenders:
        for p in projects:
            same_state = bool(t.state and p.state and t.state.strip().lower() == p.state.strip().lower())
            score = compute_tender_project_relevance(t.title, p.name, same_state=same_state)
            if score >= 0.72:
                counts["tender_project_links"] += int(
                    _insert_edge(session, "TENDER", t.tender_id, "PROJECT", p.project_id, "RELATES_TO_PROJECT", score)
                )

    # 6. Compute structured + clause-level diffs for consecutive DocumentVersions
    versions = session.execute(
        select(DocumentVersion).order_by(DocumentVersion.parent_entity_id, DocumentVersion.version_num)
    ).scalars().all()
    prev_by_entity: dict[uuid.UUID, DocumentVersion] = {}
    for ver in versions:
        prev = prev_by_entity.get(ver.parent_entity_id)
        if prev is not None and ver.diff_summary_json is None:
            ver.diff_summary_json = compute_version_diff(prev.extracted_json or {}, ver.extracted_json or {})
            counts["version_diffs_computed"] += 1
        prev_by_entity[ver.parent_entity_id] = ver

    session.commit()
    return counts
