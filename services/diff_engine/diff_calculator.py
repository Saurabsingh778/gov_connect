"""Structured Field-Level & Clause-Level Diff Engine for GovConnect.

Compares consecutive `DocumentVersion` extracted JSON snapshots and generates
UI-ready red/green diffs for dates, budgets, statuses, and eligibility/technical clauses.
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Any

TRACKED_FIELDS: tuple[tuple[str, str], ...] = (
    ("bid_close_date", "date"),
    ("bid_open_date", "date"),
    ("estimated_value_inr", "currency"),
    ("emd_amount_inr", "currency"),
    ("status", "string"),
    ("title", "string"),
    ("department_name", "string"),
)

CLAUSE_SPLIT_RE = re.compile(r"(?:\n+|(?<=[.;])\s+(?=(?:\d+\.|Clause\s+\d+|[A-Z])))")


def _to_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val).replace(",", "").strip())
    except InvalidOperation:
        return None


def _to_datetime(val: Any) -> datetime | None:
    if not val:
        return None
    if isinstance(val, datetime):
        return val
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    except ValueError:
        return None


def compute_field_diffs(old_json: dict[str, Any], new_json: dict[str, Any]) -> list[dict[str, Any]]:
    """Compute structured field-level changes between two extracted document versions."""
    changes: list[dict[str, Any]] = []

    for field_name, field_kind in TRACKED_FIELDS:
        old_val = old_json.get(field_name)
        new_val = new_json.get(field_name)

        if old_val == new_val:
            continue
        if old_val in (None, "") and new_val in (None, ""):
            continue

        change: dict[str, Any] = {
            "field": field_name,
            "kind": field_kind,
            "old_value": old_val,
            "new_value": new_val,
            "change_type": "ADDED" if old_val in (None, "") else ("REMOVED" if new_val in (None, "") else "MODIFIED"),
        }

        if field_kind == "currency":
            d_old = _to_decimal(old_val)
            d_new = _to_decimal(new_val)
            if d_old is not None and d_new is not None:
                if d_old == d_new:
                    continue
                delta = (d_new - d_old).quantize(Decimal("0.01"))
                pct = float(((delta / d_old) * Decimal("100")).quantize(Decimal("0.01"))) if d_old != 0 else None
                change["delta_inr"] = str(delta)
                change["delta_percent"] = pct
        elif field_kind == "date":
            dt_old = _to_datetime(old_val)
            dt_new = _to_datetime(new_val)
            if dt_old is not None and dt_new is not None:
                if dt_old == dt_new:
                    continue
                delta_days = round((dt_new - dt_old).total_seconds() / 86400.0, 2)
                change["delta_days"] = delta_days

        changes.append(change)
    return changes


def segment_clauses(text: str | None) -> list[str]:
    """Split extracted tender/circular text into clean, comparable clauses."""
    if not text:
        return []
    raw_parts = CLAUSE_SPLIT_RE.split(text.strip())
    clauses = [" ".join(p.split()) for p in raw_parts if len(p.strip()) >= 12]
    return clauses


def compute_clause_diffs(old_clauses: list[str], new_clauses: list[str]) -> list[dict[str, Any]]:
    """Compute side-by-side ADDED / REMOVED / MODIFIED clause diffs."""
    matcher = SequenceMatcher(None, old_clauses, new_clauses)
    diffs: list[dict[str, Any]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            for idx in range(i1, i2):
                diffs.append(
                    {
                        "change_type": "REMOVED",
                        "old_index": idx,
                        "new_index": None,
                        "old_text": old_clauses[idx],
                        "new_text": None,
                        "similarity": 0.0,
                    }
                )
        elif tag == "insert":
            for idx in range(j1, j2):
                diffs.append(
                    {
                        "change_type": "ADDED",
                        "old_index": None,
                        "new_index": idx,
                        "old_text": None,
                        "new_text": new_clauses[idx],
                        "similarity": 0.0,
                    }
                )
        elif tag == "replace":
            old_slice = old_clauses[i1:i2]
            new_slice = new_clauses[j1:j2]
            paired = min(len(old_slice), len(new_slice))
            for k in range(paired):
                sim = round(SequenceMatcher(None, old_slice[k], new_slice[k]).ratio(), 4)
                diffs.append(
                    {
                        "change_type": "MODIFIED",
                        "old_index": i1 + k,
                        "new_index": j1 + k,
                        "old_text": old_slice[k],
                        "new_text": new_slice[k],
                        "similarity": sim,
                    }
                )
            for k in range(paired, len(old_slice)):
                diffs.append(
                    {
                        "change_type": "REMOVED",
                        "old_index": i1 + k,
                        "new_index": None,
                        "old_text": old_slice[k],
                        "new_text": None,
                        "similarity": 0.0,
                    }
                )
            for k in range(paired, len(new_slice)):
                diffs.append(
                    {
                        "change_type": "ADDED",
                        "old_index": None,
                        "new_index": j1 + k,
                        "old_text": None,
                        "new_text": new_slice[k],
                        "similarity": 0.0,
                    }
                )
    return diffs


def compute_version_diff(old_json: dict[str, Any], new_json: dict[str, Any]) -> dict[str, Any]:
    """Compute complete structured + clause-level diff summary between two document versions."""
    field_diffs = compute_field_diffs(old_json, new_json)

    old_clauses = old_json.get("clauses")
    if not isinstance(old_clauses, list):
        old_clauses = segment_clauses(str(old_json.get("raw_text") or old_json.get("description") or ""))

    new_clauses = new_json.get("clauses")
    if not isinstance(new_clauses, list):
        new_clauses = segment_clauses(str(new_json.get("raw_text") or new_json.get("description") or ""))

    clause_diffs = compute_clause_diffs([str(c) for c in old_clauses], [str(c) for c in new_clauses])

    highlights: list[str] = []
    for fd in field_diffs:
        if fd["field"] == "bid_close_date" and fd.get("delta_days") is not None:
            direction = "extended" if fd["delta_days"] > 0 else "shortened"
            highlights.append(f"Bid deadline {direction} by {abs(fd['delta_days']):g} days")
        elif fd["field"] == "estimated_value_inr" and fd.get("delta_percent") is not None:
            sign = "+" if fd["delta_percent"] > 0 else ""
            highlights.append(f"Estimated value changed by {sign}{fd['delta_percent']}% (₹{fd['delta_inr']})")
        elif fd["field"] == "status":
            highlights.append(f"Status changed: {fd['old_value']} -> {fd['new_value']}")

    return {
        "has_changes": bool(field_diffs or clause_diffs),
        "field_change_count": len(field_diffs),
        "clause_change_count": len(clause_diffs),
        "highlights": highlights,
        "field_diffs": field_diffs,
        "clause_diffs": clause_diffs,
    }
