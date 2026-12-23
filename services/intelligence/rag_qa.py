"""Citation-Enforced Q&A Synthesizer over Hybrid Search Results.

Strictly adheres to GovConnect's provenance contract:
  - Every factual claim in the generated answer carries an inline `[N]` citation
    pointing to a verified record in PostgreSQL.
  - Highlights Phase 10.1 Official Parliamentary Q&A disclosures (sansad.in) and
    Live CGA Monthly Accounts actuals (cga.nic.in) alongside projects, tenders,
    fiscal flows, and workforce records.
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
    fiscal_flows = [h for h in qualified if h["entity_type"] in ("FISCAL_FLOW", "PAY_PENSION")]
    workforce = [h for h in qualified if h["entity_type"] in ("WORKFORCE", "POSTING_CIRCULAR")]
    signals = [h for h in qualified if h["entity_type"] == "SCRAPED_SIGNAL"]
    parliament_qa = [
        h for h in signals if (h.get("metadata") or {}).get("signal_type") == "PARLIAMENT_QA"
    ]
    cga_actuals = [
        h for h in signals if (h.get("metadata") or {}).get("signal_type") == "CGA_MONTHLY_ACTUAL"
    ]
    contractors = [h for h in qualified if h["entity_type"] == "CONTRACTOR"]
    contract_awards = [
        h for h in qualified
        if h["entity_type"] == "CONTRACT_AWARD"
        or (h["entity_type"] == "SCRAPED_SIGNAL" and (h.get("metadata") or {}).get("signal_type") == "CONTRACT_AWARD")
    ]
    debarments = [
        h for h in qualified
        if h["entity_type"] == "DEBARMENT_ORDER"
        or (h["entity_type"] == "SCRAPED_SIGNAL" and (h.get("metadata") or {}).get("signal_type") == "DEBARMENT_ORDER")
    ]
    district_works = [
        h for h in qualified
        if h["entity_type"] == "DISTRICT_WORK"
        or (h["entity_type"] == "SCRAPED_SIGNAL" and (h.get("metadata") or {}).get("signal_type") == "DISTRICT_WORK")
    ]
    clearances = [
        h for h in qualified
        if h["entity_type"] == "ENV_CLEARANCE"
        or (h["entity_type"] == "SCRAPED_SIGNAL" and (h.get("metadata") or {}).get("signal_type") == "ENV_CLEARANCE")
    ]
    land_gazettes = [
        h for h in qualified
        if h["entity_type"] == "LAND_GAZETTE"
        or (h["entity_type"] == "SCRAPED_SIGNAL" and (h.get("metadata") or {}).get("signal_type") == "LAND_GAZETTE")
    ]
    other_signals = [
        h
        for h in signals
        if (h.get("metadata") or {}).get("signal_type")
        not in ("PARLIAMENT_QA", "CGA_MONTHLY_ACTUAL", "CONTRACT_AWARD", "DEBARMENT_ORDER", "DISTRICT_WORK", "ENV_CLEARANCE", "LAND_GAZETTE")
    ]

    total_budget = Decimal("0")
    for h in qualified:
        raw_val = (h.get("metadata") or {}).get("value_inr")
        if raw_val not in (None, ""):
            try:
                total_budget += Decimal(str(raw_val))
            except InvalidOperation:
                pass

    parts: list[str] = []
    counts_desc: list[str] = []
    if parliament_qa:
        counts_desc.append(f"{len(parliament_qa)} Parliamentary Q&A disclosure{'s' if len(parliament_qa) != 1 else ''}")
    if cga_actuals:
        counts_desc.append(f"{len(cga_actuals)} CGA monthly actual{'s' if len(cga_actuals) != 1 else ''}")
    if projects:
        counts_desc.append(f"{len(projects)} public investment project{'s' if len(projects) != 1 else ''}")
    if debarments:
        counts_desc.append(f"{len(debarments)} contractor debarment order{'s' if len(debarments) != 1 else ''}")
    if contract_awards:
        counts_desc.append(f"{len(contract_awards)} contract award{'s' if len(contract_awards) != 1 else ''}")
    if contractors:
        counts_desc.append(f"{len(contractors)} contractor profile{'s' if len(contractors) != 1 else ''}")
    if clearances:
        counts_desc.append(f"{len(clearances)} PARIVESH clearance{'s' if len(clearances) != 1 else ''}")
    if land_gazettes:
        counts_desc.append(f"{len(land_gazettes)} land acquisition gazette{'s' if len(land_gazettes) != 1 else ''}")
    if district_works:
        counts_desc.append(f"{len(district_works)} district work{'s' if len(district_works) != 1 else ''}")
    if tenders:
        counts_desc.append(f"{len(tenders)} tender{'s' if len(tenders) != 1 else ''}")
    if fiscal_flows:
        counts_desc.append(f"{len(fiscal_flows)} fiscal flow record{'s' if len(fiscal_flows) != 1 else ''}")
    if workforce:
        counts_desc.append(f"{len(workforce)} workforce record{'s' if len(workforce) != 1 else ''}")
    if officials:
        counts_desc.append(f"{len(officials)} official directory record{'s' if len(officials) != 1 else ''}")
    if other_signals:
        counts_desc.append(f"{len(other_signals)} live civic signal{'s' if len(other_signals) != 1 else ''}")

    if not counts_desc:
        counts_desc.append(f"{len(qualified)} verified record{'s' if len(qualified) != 1 else ''}")

    budget_phrase = f" with combined tracked value of {_format_inr_short(total_budget)}" if total_budget > 0 else ""
    parts.append(f"Found {', '.join(counts_desc)} matching your query{budget_phrase}:")

    citations: list[dict[str, Any]] = []
    for idx, hit in enumerate(qualified, start=1):
        meta = hit.get("metadata") or {}
        state = meta.get("state") or meta.get("jurisdiction") or "India"
        val_str = _format_inr_short(meta.get("value_inr"))
        ref = meta.get("ref_no") or meta.get("code") or meta.get("question_no") or ""
        sector = meta.get("sector") or meta.get("designation") or meta.get("signal_type") or ""

        detail_bits = [state]
        if sector:
            detail_bits.append(str(sector))
        if val_str:
            detail_bits.append(val_str)
        if meta.get("status"):
            detail_bits.append(str(meta["status"]))
        elif meta.get("data_provenance"):
            detail_bits.append(str(meta["data_provenance"]))

        parts.append(f"- **{hit['title']}** ({' · '.join(detail_bits)}) [{idx}]")
        citations.append(
            {
                "citation_index": idx,
                "entity_type": hit["entity_type"],
                "entity_id": str(hit["entity_id"]),
                "title": hit["title"],
                "ref_no": str(ref) if ref else None,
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
