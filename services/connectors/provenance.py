"""Centralized Data Provenance Taxonomy & Production Sample-Data Guard.

Every public record in GovConnect is explicitly classified into one of three tiers:
  - ``OFFICIAL``: Live or verified official government portal / OGD / OCDS / RSS / HTML record,
    including Phase 10.1 Parliamentary Q&A PDF disclosures (sansad.in) and Live CGA Monthly
    Accounts actuals (cga.nic.in).
  - ``ESTIMATE``: Curated/modeled fiscal or workforce figures compiled from official Union Budget,
    Finance Commission, or DoE PRU publications (not fetched live from a portal API).
  - ``SAMPLE``: Hand-written bootstrap or offline fallback records used strictly for local
    development/testing and blocked in production environments.
"""

from __future__ import annotations

import os
from typing import Any, Iterable, Literal

PROVENANCE_OFFICIAL = "OFFICIAL"
PROVENANCE_ESTIMATE = "ESTIMATE"
PROVENANCE_SAMPLE = "SAMPLE"

OFFICIAL_CGA_TAG = "[OFFICIAL_CGA_ACTUAL"
OFFICIAL_PARLIAMENT_QA_TAG = "[OFFICIAL_PARLIAMENT_QA"
OFFICIAL_FEED_TAG = "[OFFICIAL_FEED"

DataProvenance = Literal["OFFICIAL", "ESTIMATE", "SAMPLE"]
VALID_PROVENANCES: frozenset[str] = frozenset({PROVENANCE_OFFICIAL, PROVENANCE_ESTIMATE, PROVENANCE_SAMPLE})


def is_production_env() -> bool:
    """Return True when APP_ENV indicates a production deployment."""
    env = (os.getenv("APP_ENV") or "development").strip().lower()
    return env in ("production", "prod")


def allow_sample_data(explicit: bool | None = None) -> bool:
    """Determine whether sample/bootstrap/fallback records may be persisted or served.

    Rules:
      - If ``explicit`` is provided (True/False), honor it unless ``is_production_env()`` is True
        and ``ALLOW_SAMPLE_DATA`` is not explicitly set to ``true``.
      - In production (``APP_ENV=production``), samples are **disabled by default**.
      - In development/test, samples are allowed only when not explicitly disabled via
        ``ALLOW_SAMPLE_DATA=false``.
    """
    env_raw = os.getenv("ALLOW_SAMPLE_DATA")
    env_flag: bool | None = None
    if env_raw is not None and env_raw.strip() != "":
        env_flag = env_raw.strip().lower() in ("1", "true", "yes", "on")

    if is_production_env():
        if env_flag is True and explicit is not False:
            return True
        return False

    if explicit is not None:
        return bool(explicit)
    if env_flag is not None:
        return env_flag
    return True


def normalize_provenance(raw: str | None, *, default: DataProvenance = PROVENANCE_OFFICIAL) -> DataProvenance:
    val = str(raw or "").strip().upper()
    if val in VALID_PROVENANCES:
        return val  # type: ignore[return-value]
    return default


def classify_signal_provenance(
    metadata: dict[str, Any] | None,
    *,
    external_id: str | None = None,
) -> DataProvenance:
    """Classify a `ScrapedSignal` row as OFFICIAL, ESTIMATE, or SAMPLE."""
    meta = metadata or {}
    explicit = str(meta.get("data_provenance") or "").strip().upper()
    if explicit in VALID_PROVENANCES:
        return explicit  # type: ignore[return-value]

    mode = str(meta.get("mode") or "").strip().upper()
    if meta.get("fallback") is True or meta.get("is_sample") is True or mode == "FALLBACK_CACHE":
        return PROVENANCE_SAMPLE

    if external_id and "FALLBACK" in external_id.upper():
        return PROVENANCE_SAMPLE

    return PROVENANCE_OFFICIAL


def classify_tender_provenance(
    *,
    source_code: str | None = None,
    extracted_json: dict[str, Any] | None = None,
) -> DataProvenance:
    """Classify a `Tender` row based on its source or version metadata."""
    meta = extracted_json or {}
    explicit = str(meta.get("data_provenance") or "").strip().upper()
    if explicit in VALID_PROVENANCES:
        return explicit  # type: ignore[return-value]

    sc = (source_code or "").strip().lower()
    if "sample" in sc or "bootstrap" in sc:
        return PROVENANCE_SAMPLE
    if sc == "wave4_multistate_ocds_feed" and meta.get("is_sample") is True:
        return PROVENANCE_SAMPLE
    return PROVENANCE_OFFICIAL


def classify_fiscal_flow_provenance(
    *,
    estimate_type: str | None = None,
    notes: str | None = None,
) -> DataProvenance:
    """Classify a `FiscalFlow` row as OFFICIAL (CGA monthly actuals / official feed) vs ESTIMATE."""
    et = (estimate_type or "").strip().upper()
    if et == "CGA_MONTHLY_ACTUAL":
        return PROVENANCE_OFFICIAL
    note_str = notes or ""
    if OFFICIAL_CGA_TAG in note_str or OFFICIAL_FEED_TAG in note_str:
        return PROVENANCE_OFFICIAL
    return PROVENANCE_ESTIMATE


def classify_fiscal_collection_provenance(
    rows: Iterable[Any],
    *,
    has_cga_actuals: bool = False,
) -> DataProvenance:
    """Return OFFICIAL if any fiscal flow row (or linked CGA actuals) is backed by official live data."""
    if has_cga_actuals:
        return PROVENANCE_OFFICIAL
    for r in rows:
        et = getattr(r, "estimate_type", None) if not isinstance(r, dict) else r.get("estimate_type")
        notes = getattr(r, "notes", None) if not isinstance(r, dict) else r.get("notes")
        if classify_fiscal_flow_provenance(estimate_type=et, notes=notes) == PROVENANCE_OFFICIAL:
            return PROVENANCE_OFFICIAL
    return PROVENANCE_ESTIMATE


def classify_workforce_row_provenance(*, notes: str | None = None) -> DataProvenance:
    """Classify a `WorkforceStrength` row as OFFICIAL when upgraded by Parliamentary Q&A or official feed."""
    note_str = notes or ""
    if OFFICIAL_PARLIAMENT_QA_TAG in note_str or OFFICIAL_FEED_TAG in note_str:
        return PROVENANCE_OFFICIAL
    return PROVENANCE_ESTIMATE


def classify_workforce_collection_provenance(rows: Iterable[Any]) -> DataProvenance:
    """Return OFFICIAL if any workforce row in the collection is backed by Parliamentary Q&A or official feed."""
    for r in rows:
        notes = getattr(r, "notes", None) if not isinstance(r, dict) else r.get("notes")
        if classify_workforce_row_provenance(notes=notes) == PROVENANCE_OFFICIAL:
            return PROVENANCE_OFFICIAL
    return PROVENANCE_ESTIMATE
