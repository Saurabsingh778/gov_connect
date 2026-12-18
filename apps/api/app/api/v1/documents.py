"""GovConnect Document Viewer Routes: Structured CSV/PDF/JSON Previews & Inline Raw Streaming."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RawDocument
from app.db.session import get_db
from app.schemas.documents import CsvRowOut, DocumentPreviewResponse, PdfPageTextOut
from services.intelligence.document_viewer import (
    detect_document_kind,
    infer_filename,
    infer_mime_type,
    load_raw_document_bytes,
    parse_csv_preview,
    parse_json_preview,
    parse_pdf_preview,
    parse_text_preview,
)

documents_router = APIRouter()


async def _get_raw_doc_or_404(db: AsyncSession, doc_id: uuid.UUID) -> RawDocument:
    doc = (await db.execute(select(RawDocument).where(RawDocument.doc_id == doc_id))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@documents_router.get(
    "/documents/{doc_id}/preview",
    response_model=DocumentPreviewResponse,
    tags=["documents"],
)
async def preview_document(
    doc_id: uuid.UUID,
    q: str | None = Query(default=None, description="Optional search term inside CSV"),
    highlight: str | None = Query(default=None, description="Optional reference token to highlight matching CSV rows"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> DocumentPreviewResponse:
    doc = await _get_raw_doc_or_404(db, doc_id)
    try:
        raw_bytes = load_raw_document_bytes(s3_key=doc.s3_key, source_url=doc.source_url)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Unable to load document bytes: {exc}") from exc

    kind = detect_document_kind(
        content_type=doc.mime_type,
        s3_key=doc.s3_key,
        source_url=doc.source_url,
        raw_bytes=raw_bytes,
    )
    filename = infer_filename(doc.s3_key, doc.source_url, kind)
    mime = infer_mime_type(kind, doc.mime_type)

    base = DocumentPreviewResponse(
        doc_id=doc.doc_id,
        kind=kind,  # type: ignore[arg-type]
        filename=filename,
        content_type=mime,
        byte_size=len(raw_bytes),
        source_url=doc.source_url,
        s3_key=doc.s3_key,
        raw_url=f"/api/v1/documents/{doc.doc_id}/raw",
        download_url=f"/api/v1/documents/{doc.doc_id}/raw?download=true",
        page=page,
        page_size=page_size,
    )

    if kind == "csv":
        parsed = parse_csv_preview(raw_bytes, q=q, highlight=highlight, page=page, page_size=page_size)
        base.columns = parsed["columns"]
        base.rows = [CsvRowOut(**r) for r in parsed["rows"]]
        base.total_rows = parsed["total_rows"]
        base.filtered_rows = parsed["filtered_rows"]
        base.highlighted_count = parsed["highlighted_count"]
    elif kind == "pdf":
        parsed = parse_pdf_preview(raw_bytes)
        base.page_count = parsed["page_count"]
        base.pdf_pages = [PdfPageTextOut(**p) for p in parsed["pdf_pages"]]
    elif kind == "json":
        parsed = parse_json_preview(raw_bytes)
        base.text_preview = parsed["text_preview"]
        base.truncated = parsed["truncated"]
    else:
        parsed = parse_text_preview(raw_bytes)
        base.text_preview = parsed["text_preview"]
        base.truncated = parsed["truncated"]

    return base


@documents_router.get("/documents/{doc_id}/raw", tags=["documents"])
async def stream_raw_document(
    doc_id: uuid.UUID,
    download: bool = Query(default=False, description="Force attachment download instead of inline preview"),
    db: AsyncSession = Depends(get_db),
) -> Response:
    doc = await _get_raw_doc_or_404(db, doc_id)
    try:
        raw_bytes = load_raw_document_bytes(s3_key=doc.s3_key, source_url=doc.source_url)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Unable to stream document bytes: {exc}") from exc

    kind = detect_document_kind(
        content_type=doc.mime_type,
        s3_key=doc.s3_key,
        source_url=doc.source_url,
        raw_bytes=raw_bytes,
    )
    filename = infer_filename(doc.s3_key, doc.source_url, kind)
    mime = infer_mime_type(kind, doc.mime_type)
    disposition = "attachment" if download else "inline"

    return Response(
        content=raw_bytes,
        media_type=mime,
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
