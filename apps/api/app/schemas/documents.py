"""Pydantic v2 schemas for GovConnect In-App Document Viewer (CSV, PDF, JSON, Text)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class CsvRowOut(BaseModel):
    row_number: int
    cells: list[str]
    highlighted: bool = False


class PdfPageTextOut(BaseModel):
    page_num: int
    text: str


class DocumentPreviewResponse(BaseModel):
    doc_id: uuid.UUID
    kind: Literal["csv", "pdf", "json", "text"]
    filename: str
    content_type: str
    byte_size: int
    source_url: str | None = None
    s3_key: str | None = None
    raw_url: str
    download_url: str

    # CSV fields
    columns: list[str] = Field(default_factory=list)
    rows: list[CsvRowOut] = Field(default_factory=list)
    total_rows: int = 0
    filtered_rows: int = 0
    highlighted_count: int = 0
    page: int = 1
    page_size: int = 50

    # PDF fields
    page_count: int = 0
    pdf_pages: list[PdfPageTextOut] = Field(default_factory=list)

    # JSON / Text fields
    text_preview: str | None = None
    truncated: bool = False
