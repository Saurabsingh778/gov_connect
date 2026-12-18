"""Document Loader & Structured Preview Parsers for GovConnect (CSV, PDF, JSON, Text)."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


MAX_REMOTE_BYTES = 15 * 1024 * 1024  # 15 MB safety limit for remote preview fetch


def detect_document_kind(
    *,
    content_type: str | None = None,
    s3_key: str | None = None,
    source_url: str | None = None,
    raw_bytes: bytes = b"",
) -> str:
    """Classify a raw document into `'pdf'`, `'csv'`, `'json'`, or `'text'`."""
    if raw_bytes[:5] == b"%PDF-":
        return "pdf"

    ct = (content_type or "").lower()
    if "pdf" in ct:
        return "pdf"
    if "csv" in ct:
        return "csv"
    if "json" in ct:
        return "json"

    for hint in (s3_key or "", source_url or ""):
        path_lower = urlparse(hint).path.lower()
        if path_lower.endswith(".pdf"):
            return "pdf"
        if path_lower.endswith(".csv"):
            return "csv"
        if path_lower.endswith(".json"):
            return "json"

    # Sniff JSON object/array prefix
    stripped = raw_bytes.lstrip()[:1]
    if stripped in (b"{", b"["):
        try:
            json.loads(raw_bytes.decode("utf-8", errors="strict"))
            return "json"
        except Exception:
            pass

    return "text"


def infer_filename(s3_key: str | None, source_url: str | None, kind: str) -> str:
    for hint in (source_url or "", s3_key or ""):
        name = Path(urlparse(hint).path).name
        if name and "." in name:
            return name
    ext_map = {"pdf": "pdf", "csv": "csv", "json": "json", "text": "txt"}
    return f"document.{ext_map.get(kind, 'txt')}"


def infer_mime_type(kind: str, fallback: str | None = None) -> str:
    if kind == "pdf":
        return "application/pdf"
    if kind == "csv":
        return "text/csv; charset=utf-8"
    if kind == "json":
        return "application/json; charset=utf-8"
    if fallback and "/" in fallback:
        return fallback
    return "text/plain; charset=utf-8"


def load_raw_document_bytes(
    *,
    s3_key: str | None = None,
    source_url: str | None = None,
    base_local_dir: Path | None = None,
) -> bytes:
    """Load archived document bytes from local disk cache -> MinIO/S3 -> remote source_url."""
    local_root = base_local_dir or Path("data")

    # 1. Local disk cache (written by services/connectors/storage.py)
    if s3_key:
        for candidate in (local_root / s3_key, Path(s3_key)):
            if candidate.is_file():
                return candidate.read_bytes()

    # 2. Optional MinIO / S3 bucket
    if s3_key:
        try:
            import boto3
            from botocore.client import Config
            from app.core.config import settings

            s3 = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                config=Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 1}),
            )
            obj = s3.get_object(Bucket=settings.s3_bucket_raw_docs, Key=s3_key)
            return obj["Body"].read()
        except Exception:
            pass

    # 3. Remote HTTP(S) fallback
    if source_url and source_url.startswith(("http://", "https://")):
        import httpx

        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            resp = client.get(source_url)
            resp.raise_for_status()
            data = resp.content
            if len(data) > MAX_REMOTE_BYTES:
                data = data[:MAX_REMOTE_BYTES]
            return data

    raise FileNotFoundError("Document content is unavailable in local archive, S3, or source URL.")


def parse_csv_preview(
    raw_bytes: bytes,
    *,
    q: str | None = None,
    highlight: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """Parse CSV bytes into paginated, searchable, row-highlighted structured table data."""
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    all_rows = [row for row in reader if any(cell.strip() for cell in row)]

    if not all_rows:
        return {
            "columns": [],
            "rows": [],
            "total_rows": 0,
            "filtered_rows": 0,
            "highlighted_count": 0,
            "page": page,
            "page_size": page_size,
        }

    columns = [c.strip() or f"Column {i + 1}" for i, c in enumerate(all_rows[0])]
    data_rows = all_rows[1:]
    total_rows = len(data_rows)

    q_lower = (q or "").strip().lower()
    hl_lower = (highlight or "").strip().lower()

    matched_rows: list[dict[str, Any]] = []
    highlighted_count = 0

    for idx, row in enumerate(data_rows, start=1):
        # Pad or trim cells to match header width
        normalized = list(row[: len(columns)])
        if len(normalized) < len(columns):
            normalized.extend([""] * (len(columns) - len(normalized)))

        row_joined = " ".join(normalized).lower()
        if q_lower and q_lower not in row_joined:
            continue

        is_hl = bool(hl_lower and hl_lower in row_joined)
        if is_hl:
            highlighted_count += 1

        matched_rows.append(
            {
                "row_number": idx,
                "cells": normalized,
                "highlighted": is_hl,
            }
        )

    # Surface highlighted rows first on page 1 when not explicitly searching
    if hl_lower and not q_lower and highlighted_count > 0:
        matched_rows.sort(key=lambda r: (not r["highlighted"], r["row_number"]))

    filtered_rows = len(matched_rows)
    start = max(0, (page - 1) * page_size)
    page_rows = matched_rows[start : start + page_size]

    return {
        "columns": columns,
        "rows": page_rows,
        "total_rows": total_rows,
        "filtered_rows": filtered_rows,
        "highlighted_count": highlighted_count,
        "page": page,
        "page_size": page_size,
    }


def parse_pdf_preview(raw_bytes: bytes, *, max_pages: int = 25) -> dict[str, Any]:
    """Extract page count and searchable text per page from PDF bytes using `pypdf`."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw_bytes))
        total_pages = len(reader.pages)
        pages: list[dict[str, Any]] = []
        for idx, page in enumerate(reader.pages[:max_pages], start=1):
            try:
                txt = (page.extract_text() or "").strip()
            except Exception:
                txt = ""
            pages.append({"page_num": idx, "text": txt})
        return {"page_count": total_pages, "pdf_pages": pages}
    except Exception as exc:
        return {
            "page_count": 0,
            "pdf_pages": [{"page_num": 1, "text": f"Inline PDF viewer available; text extraction skipped ({exc})."}],
        }


def parse_json_preview(raw_bytes: bytes, *, max_chars: int = 30000) -> dict[str, Any]:
    text = raw_bytes.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text)
        pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
    except Exception:
        pretty = text
    truncated = len(pretty) > max_chars
    return {
        "text_preview": pretty[:max_chars],
        "truncated": truncated,
    }


def parse_text_preview(raw_bytes: bytes, *, max_chars: int = 30000) -> dict[str, Any]:
    text = raw_bytes.decode("utf-8", errors="replace")
    truncated = len(text) > max_chars
    return {
        "text_preview": text[:max_chars],
        "truncated": truncated,
    }
