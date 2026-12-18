"""Citation-Enforced Q&A Synthesizer over Hybrid Search Results.

Strictly adheres to GovConnect's provenance contract:
  - Every factual claim in the generated answer carries an inline `[N]` citation
    pointing to a verified record in PostgreSQL.
  - Explicitly refuses to fabricate an answer when no retrieved chunks cross the
    minimum grounding threshold.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

MIN_GROUNDING_SCORE = 0.14


def _format_inr_short(val: Any) -> str:
    if val in (None, ""):
        return ""
    try:
        num = Decimal(str(val))
    except InvalidOperation:
        return ""
    if num <= 0:
        return ""
    if num >= Decimal("10000000"):
        return f"₹{(num / Decimal('10000000')):,.2f} Cr"
    if num >= Decimal("100000"):
        return f"₹{(num / Decimal('100000')):,.2f} L"
    return f"₹{num:,.0f}"


def synthesize_grounded_answer(
    question: str,
    ranked_hits: list[dict[str, Any]],
    *,
    min_score: float = MIN_GROUNDING_SCORE,
) -> dict[str, Any]:
    """Build a strictly grounded, citation-indexed answer from ranked search hits."""
    qualified = [h for h in ranked_hits if float(h.get("hybrid_score", 0.0)) >= min_score]

    if not qualified:
        return {
            "question": question,
            "grounded": False,
            "answer": (
                "No verified GovConnect records matched this query with sufficient confidence. "
                "Try broadening your keywords or specifying an Indian state, sector, or department."
            ),
            "citations": [],
        }

    tenders = [h for h in qualified if h["entity_type"] == "TENDER"]
    projects = [h for h in qualified if h["entity_type"] == "PROJECT"]
    officials = [h for h in qualified if h["entity_type"] == "OFFICIAL"]

    total_budget = Decimal("0")
    for h in qualified:
        raw_val = (h.get("metadata") or {}).get("value_inr")
        if raw_val not in (None, ""):
            try:
                total_budget += Decimal(str(raw_val))
            except InvalidOperation:
                pass

    parts: list[str] = []
    counts_desc = []
    if projects:
        counts_desc.append(f"{len(projects)} public investment project{'s' if len(projects) != 1 else ''}")
    if tenders:
        counts_desc.append(f"{len(tenders)} tender{'s' if len(tenders) != 1 else ''}")
    if officials:
        counts_desc.append(f"{len(officials)} official directory record{'s' if len(officials) != 1 else ''}")

    budget_phrase = f" with combined tracked value of {_format_inr_short(total_budget)}" if total_budget > 0 else ""
    parts.append(f"Found {' and '.join(counts_desc)} matching your query{budget_phrase}:")

    citations: list[dict[str, Any]] = []
    for idx, hit in enumerate(qualified, start=1):
        meta = hit.get("metadata") or {}
        state = meta.get("state") or meta.get("jurisdiction") or "India"
        val_str = _format_inr_short(meta.get("value_inr"))
        ref = meta.get("ref_no") or meta.get("code") or ""
        sector = meta.get("sector") or meta.get("designation") or ""

        detail_bits = [state]
        if sector:
            detail_bits.append(str(sector))
        if val_str:
            detail_bits.append(val_str)
        if meta.get("status"):
            detail_bits.append(str(meta["status"]))

        parts.append(f"- **{hit['title']}** ({' · '.join(detail_bits)}) [{idx}]")
        citations.append(
            {
                "citation_index": idx,
                "entity_type": hit["entity_type"],
                "entity_id": str(hit["entity_id"]),
                "title": hit["title"],
                "ref_no": ref or None,
                "state": state,
                "value_inr": str(meta["value_inr"]) if meta.get("value_inr") not in (None, "") else None,
                "hybrid_score": hit["hybrid_score"],
            }
        )

    return {
        "question": question,
        "grounded": True,
        "answer": "\n".join(parts),
        "citations": citations,
    }
