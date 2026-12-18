"""Corrigendum-to-Parent Tender Matcher.

Pairs corrigendum/amendment notices with their parent tender records using a
3-tier cascade:
  1. Explicit `parent_ref_no` match (confidence 1.00)
  2. Normalized reference-stem match (e.g., UPPWD/2026/NH-91/CORR-01 -> .../NIT-01, confidence 0.92)
  3. Same-department + fuzzy title similarity (confidence >= 0.78)
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

CORR_SUFFIX_RE = re.compile(
    r"[/\-_ ]*(?:corr(?:igendum)?|amend(?:ment)?|addend(?:um)?|nit|rfp|eoi)[/\-_ ]*\d*[a-z]?$",
    re.IGNORECASE,
)
TITLE_PREFIX_RE = re.compile(
    r"^(?:corrigendum|amendment|addendum)\s*(?:no\.?\s*)?[-#:]?\s*(?:\d+|[IVX]{1,4})?\s*[:\-]?\s*",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CorrigendumMatch:
    corrigendum_tender_id: uuid.UUID
    parent_tender_id: uuid.UUID
    strategy: str  # EXACT_PARENT_REF | REF_STEM_MATCH | FUZZY_DEPT_TITLE
    confidence_score: float


def normalize_ref_stem(ref_no: str) -> str:
    """Strip trailing corrigendum/NIT counters so sibling notices share a common stem."""
    cleaned = " ".join(ref_no.strip().upper().split())
    stem = CORR_SUFFIX_RE.sub("", cleaned)
    return stem.strip("/-_ ")


def normalize_title_for_matching(title: str) -> str:
    stripped = TITLE_PREFIX_RE.sub("", title.strip())
    return re.sub(r"[^a-z0-9\s]+", " ", stripped.lower()).strip()


def title_similarity(title_a: str, title_b: str) -> float:
    a = normalize_title_for_matching(title_a)
    b = normalize_title_for_matching(title_b)
    if not a or not b:
        return 0.0
    try:
        from rapidfuzz import fuzz

        return round(fuzz.token_set_ratio(a, b) / 100.0, 4)
    except ImportError:
        return round(SequenceMatcher(None, a, b).ratio(), 4)


def match_corrigendum_to_parent(
    corrigendum: dict[str, Any],
    candidates: list[dict[str, Any]],
    min_fuzzy_score: float = 0.78,
) -> CorrigendumMatch | None:
    """Find the highest-confidence parent tender for a corrigendum dictionary.

    Each tender dict expects keys:
      `tender_id` (UUID), `official_ref_no` (str), `title` (str),
      `department_id` (UUID | None), optional `parent_ref_no` (str | None),
      optional `is_corrigendum` (bool).
    """
    corr_id = corrigendum["tender_id"]
    corr_ref = str(corrigendum.get("official_ref_no") or "").strip()
    parent_ref_hint = str(corrigendum.get("parent_ref_no") or "").strip()
    corr_stem = normalize_ref_stem(corr_ref)
    corr_dept = corrigendum.get("department_id")
    corr_title = str(corrigendum.get("title") or "")

    # Tier 1: Explicit parent_ref_no match
    if parent_ref_hint:
        for cand in candidates:
            if cand["tender_id"] == corr_id:
                continue
            if str(cand.get("official_ref_no") or "").strip().lower() == parent_ref_hint.lower():
                return CorrigendumMatch(
                    corrigendum_tender_id=corr_id,
                    parent_tender_id=cand["tender_id"],
                    strategy="EXACT_PARENT_REF",
                    confidence_score=1.0,
                )

    # Tier 2: Normalized reference-stem match (only when stem is sufficiently specific)
    if len(corr_stem) >= 6:
        for cand in candidates:
            if cand["tender_id"] == corr_id or cand.get("is_corrigendum"):
                continue
            cand_stem = normalize_ref_stem(str(cand.get("official_ref_no") or ""))
            if cand_stem and cand_stem == corr_stem:
                return CorrigendumMatch(
                    corrigendum_tender_id=corr_id,
                    parent_tender_id=cand["tender_id"],
                    strategy="REF_STEM_MATCH",
                    confidence_score=0.92,
                )

    # Tier 3: Same-department + fuzzy title similarity
    best_match: CorrigendumMatch | None = None
    best_score = 0.0
    for cand in candidates:
        if cand["tender_id"] == corr_id or cand.get("is_corrigendum"):
            continue
        if corr_dept is not None and cand.get("department_id") is not None and corr_dept != cand.get("department_id"):
            continue
        score = title_similarity(corr_title, str(cand.get("title") or ""))
        if score >= min_fuzzy_score and score > best_score:
            best_score = score
            best_match = CorrigendumMatch(
                corrigendum_tender_id=corr_id,
                parent_tender_id=cand["tender_id"],
                strategy="FUZZY_DEPT_TITLE",
                confidence_score=round(min(0.95, score), 4),
            )
    return best_match
