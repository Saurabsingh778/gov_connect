"""Layout-aware PDF text & table extractor with automatic scanned-page detection and DPDP PII scrubbing."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from services.doc_intel.pii_scrubber import scrub_text

SCANNED_CHAR_THRESHOLD = 40


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str
    tables: list[list[list[str]]]
    extraction_mode: str  # NATIVE_TEXT | OCR_TESSERACT | SCANNED_NEEDS_OCR
    pii_redactions: int = 0


@dataclass(frozen=True)
class ExtractedPdfDocument:
    sha256_hash: str
    page_count: int
    pages: list[ExtractedPage]
    full_text: str
    is_scanned: bool
    total_pii_redactions: int
    warnings: list[str] = field(default_factory=list)


def _try_ocr_page(pdf_bytes: bytes, page_index: int) -> str | None:
    """Attempt optional local OCR via pdf2image + pytesseract if installed."""
    try:
        from pdf2image import convert_from_bytes
        import pytesseract

        images = convert_from_bytes(pdf_bytes, first_page=page_index + 1, last_page=page_index + 1, dpi=250)
        if not images:
            return None
        return pytesseract.image_to_string(images[0], lang="eng") or ""
    except Exception:
        return None


def _scrub_table(raw_table: list[list[Any]]) -> tuple[list[list[str]], int]:
    cleaned_table: list[list[str]] = []
    redactions = 0
    for row in raw_table:
        cleaned_row: list[str] = []
        for cell in row:
            cell_text = " ".join(str(cell or "").split())
            res = scrub_text(cell_text)
            cleaned_row.append(res.cleaned_text)
            redactions += res.redactions_count
        cleaned_table.append(cleaned_row)
    return cleaned_table, redactions


def extract_pdf_bytes(pdf_bytes: bytes, enable_ocr_fallback: bool = True) -> ExtractedPdfDocument:
    """Extract text and tables page-by-page from a PDF byte payload.

    Uses pdfplumber for layout/table preservation with pypdf fallback.
    Automatically detects scanned pages and invokes optional OCR when available.
    All text and table cells pass through the DPDP PII scrubber.
    """
    sha256_hash = hashlib.sha256(pdf_bytes).hexdigest()
    pages: list[ExtractedPage] = []
    warnings: list[str] = []
    scanned_pages = 0
    total_redactions = 0

    raw_pages_data: list[tuple[str, list[list[list[Any]]]]] = []
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                tables = page.extract_tables() or []
                raw_pages_data.append((text, tables))
    except Exception as plumber_exc:
        warnings.append(f"pdfplumber unavailable or failed ({plumber_exc}); fell back to pypdf")
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
        for page in reader.pages:
            raw_pages_data.append((page.extract_text() or "", []))

    for idx, (raw_text, raw_tables) in enumerate(raw_pages_data):
        page_num = idx + 1
        mode = "NATIVE_TEXT"
        text_to_scrub = raw_text

        if len(raw_text.strip()) < SCANNED_CHAR_THRESHOLD:
            scanned_pages += 1
            ocr_text = _try_ocr_page(pdf_bytes, idx) if enable_ocr_fallback else None
            if ocr_text and len(ocr_text.strip()) >= SCANNED_CHAR_THRESHOLD:
                text_to_scrub = ocr_text
                mode = "OCR_TESSERACT"
            else:
                mode = "SCANNED_NEEDS_OCR"
                warnings.append(f"Page {page_num} appears scanned (<{SCANNED_CHAR_THRESHOLD} native chars); install tesseract/paddleocr for OCR.")

        scrubbed = scrub_text(text_to_scrub)
        page_redactions = scrubbed.redactions_count

        cleaned_tables: list[list[list[str]]] = []
        for tbl in raw_tables:
            cleaned_tbl, tbl_redactions = _scrub_table(tbl)
            cleaned_tables.append(cleaned_tbl)
            page_redactions += tbl_redactions

        total_redactions += page_redactions
        pages.append(
            ExtractedPage(
                page_number=page_num,
                text=scrubbed.cleaned_text.strip(),
                tables=cleaned_tables,
                extraction_mode=mode,
                pii_redactions=page_redactions,
            )
        )

    full_text = "\n\n".join(p.text for p in pages if p.text)
    is_scanned = bool(pages) and (scanned_pages / len(pages)) >= 0.5

    return ExtractedPdfDocument(
        sha256_hash=sha256_hash,
        page_count=len(pages),
        pages=pages,
        full_text=full_text,
        is_scanned=is_scanned,
        total_pii_redactions=total_redactions,
        warnings=warnings,
    )


def extract_pdf_file(pdf_path: Path, enable_ocr_fallback: bool = True) -> ExtractedPdfDocument:
    return extract_pdf_bytes(pdf_path.read_bytes(), enable_ocr_fallback=enable_ocr_fallback)
