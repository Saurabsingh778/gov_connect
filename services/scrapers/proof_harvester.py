"""Phase 10.4b Official Proof & Document Evidence Harvester for GovConnect.

Solves the core evidence gap across all 15 implemented live civic scrapers:
instead of stopping at HTML headlines/snippets, this module inspects every
scraped signal's official source page & metadata, discovers embedded or linked
official proof files (PDF, CSV, TXT, XLSX, DOCX, XML, JSON), downloads and
validates their real magic bytes (rejecting fake HTML 404/login pages),
extracts & DPDP-scrubs their text/tables/INR figures, archives them immutably
into `raw_documents` + `data/raw/...` (and MinIO/S3 if configured), records
`proof_documents`, wires `HAS_OFFICIAL_PROOF` edges in `entity_links`, and
upgrades `scraped_signals.source_doc_id` so the inline `DocumentViewerModal`
renders the actual official PDF/CSV/TXT proof.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from services.doc_intel.pdf_extractor import extract_pdf_bytes
from services.doc_intel.pii_scrubber import scrub_text
from services.scrapers.engine import PoliteLiveScraper, extract_inr_amount

MAX_PROOF_BYTES = 15 * 1024 * 1024  # 15 MB hard ceiling per official proof file
PREVIEW_CHAR_LIMIT = 2400

# Supported proof file extensions -> canonical file_type & default MIME type
EXTENSION_MAP: dict[str, tuple[str, str]] = {
    ".pdf": ("PDF", "application/pdf"),
    ".csv": ("CSV", "text/csv"),
    ".txt": ("TXT", "text/plain"),
    ".tsv": ("CSV", "text/tab-separated-values"),
    ".xlsx": ("XLSX", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ".xls": ("XLSX", "application/vnd.ms-excel"),
    ".docx": ("DOCX", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ".xml": ("XML", "application/xml"),
    ".json": ("JSON", "application/json"),
}

# Metadata keys where scrapers may already carry direct document URLs
METADATA_PROOF_URL_KEYS: tuple[str, ...] = (
    "pdf_url",
    "document_url",
    "attachment_url",
    "download_url",
    "csv_url",
    "txt_url",
    "xlsx_url",
    "annexure_url",
    "gazette_pdf_url",
    "report_pdf_url",
    "nit_pdf_url",
    "proof_url",
)

# Indian .gov.in / .nic.in servlet & download path patterns that serve PDFs/CSVs without an extension
OFFICIAL_DOC_URL_HINTS: tuple[str, ...] = (
    "writereaddata",
    "showpdf",
    "viewpdf",
    "getpdf",
    "downloadpdf",
    "downloadfile",
    "getdocument",
    "downloaddoc",
    "openpdf",
    "pdfdownload",
    "exportcsv",
    "downloadcsv",
    "upload/pdf",
    "uploads/pdf",
    "sites/default/files",
    "prdocs/pdf",
    "commonman/upload",
    "pdf_files",
    "annexure",
)

# High-value anchor text keywords indicating an actual report/proof attachment
PROOF_ANCHOR_KEYWORDS: tuple[str, ...] = (
    "pdf",
    "csv",
    "download",
    "report",
    "full report",
    "audit report",
    "gazette",
    "notification",
    "circular",
    "order",
    "annexure",
    "attachment",
    "press release",
    "bill text",
    "summary",
    "tender document",
    "nit",
    "boq",
    "award",
    "clearance",
    "ec letter",
    "debarment",
    "auction result",
    "monthly accounts",
    "data",
    "spreadsheet",
    "excel",
    "official copy",
    "view document",
    "डाउनलोड",
    "रिपोर्ट",
    "अधिसूचना",
    "राजपत्र",
)

# Junk / boilerplate links to ignore even if they point to PDFs/TXTs
JUNK_URL_OR_TEXT_TOKENS: tuple[str, ...] = (
    "accessibility",
    "privacy-policy",
    "privacy policy",
    "terms-of-use",
    "terms of use",
    "sitemap",
    "user-manual",
    "user manual",
    "help-guide",
    "help guide",
    "website-policy",
    "website policy",
    "screen-reader",
    "screen reader",
    "copyright",
    "disclaimer",
    "contact-us",
    "feedback",
    "facebook.com",
    "twitter.com",
    "x.com/",
    "youtube.com",
    "instagram.com",
    "linkedin.com",
    "whatsapp.com",
    "mailto:",
    "tel:",
)

# Regex for extracting document URLs hidden inside JS onclick / window.open / data attributes
JS_DOC_URL_RE = re.compile(
    r"""['"]([^'"\s<>]+?\.(?:pdf|csv|txt|tsv|xlsx|xls|docx|xml|json)(?:\?[^'"\s<>]*)?)['"]""",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProofCandidate:
    document_url: str
    document_title: str
    expected_file_type: str
    discovery_method: str  # DIRECT_URL | METADATA_HINT | HTML_ANCHOR | IFRAME_EMBED | ONCLICK_HANDLER
    relevance_score: float = 1.0


@dataclass
class ProofExtractionResult:
    file_type: str
    mime_type: str
    sha256_hash: str
    byte_size: int
    page_count: int | None = None
    row_count: int | None = None
    extracted_text_preview: str | None = None
    extracted_amount_inr: Decimal | None = None
    pii_redactions: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


def compute_url_hash(url: str) -> str:
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()


def infer_file_type_from_url(url: str) -> tuple[str | None, str | None]:
    """Return `(file_type, mime_type)` if URL path clearly ends with a supported document extension."""
    parsed = urlparse(url)
    path_lower = parsed.path.lower()
    for ext, pair in EXTENSION_MAP.items():
        if path_lower.endswith(ext):
            return pair
    # Check query params for embedded filenames like `?file=report.pdf`
    query_lower = parsed.query.lower()
    for ext, pair in EXTENSION_MAP.items():
        if ext in query_lower:
            return pair
    return (None, None)


def _is_junk_candidate(url: str, title: str) -> bool:
    low_url = url.lower().strip()
    low_title = title.lower().strip()
    if not low_url or low_url.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
        return True
    if not low_url.startswith(("http://", "https://")):
        return True
    for tok in JUNK_URL_OR_TEXT_TOKENS:
        if tok in low_url or tok in low_title:
            return True
    # Ignore static web assets
    path_low = urlparse(low_url).path
    if path_low.endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".css", ".js", ".woff", ".woff2", ".mp4", ".mp3")):
        return True
    return False


def _score_candidate(
    url: str,
    anchor_text: str,
    file_type: str | None,
    signal_title: str | None,
    discovery_method: str,
) -> float:
    """Rank discovered proof candidates so the actual report/gazette/CSV rises to the top."""
    score = 0.0
    if discovery_method == "DIRECT_URL":
        score += 10.0
    elif discovery_method == "METADATA_HINT":
        score += 9.0
    elif discovery_method == "IFRAME_EMBED":
        score += 6.5
    elif discovery_method == "HTML_ANCHOR":
        score += 5.0
    elif discovery_method == "ONCLICK_HANDLER":
        score += 4.5

    if file_type == "PDF":
        score += 4.0
    elif file_type in ("CSV", "XLSX"):
        score += 3.5
    elif file_type in ("TXT", "DOCX", "XML", "JSON"):
        score += 2.5

    combined = f"{url} {anchor_text}".lower()
    for kw in PROOF_ANCHOR_KEYWORDS:
        if kw in combined:
            score += 0.6

    if signal_title:
        sig_tokens = {
            w.strip(".,()[]:;-")
            for w in signal_title.lower().split()
            if len(w.strip(".,()[]:;-")) >= 4
        }
        overlap = sum(1 for tok in sig_tokens if tok in combined)
        score += min(4.0, overlap * 0.8)

    return round(score, 2)


def discover_proof_links_from_html(
    html_bytes: bytes,
    page_url: str,
    *,
    signal_title: str | None = None,
    max_candidates: int = 8,
) -> list[ProofCandidate]:
    """Scan an official HTML page for PDF, CSV, TXT, XLSX, DOCX, XML, or JSON proof attachments."""
    from bs4 import BeautifulSoup

    html_text = html_bytes.decode("utf-8", errors="ignore")
    soup = BeautifulSoup(html_text, "html.parser")
    seen_urls: set[str] = set()
    candidates: list[ProofCandidate] = []

    def _register(raw_href: str, title: str, method: str) -> None:
        resolved = urljoin(page_url, raw_href.strip())
        if _is_junk_candidate(resolved, title):
            return
        norm_url = resolved.split("#", 1)[0].strip()
        if norm_url in seen_urls:
            return

        ftype, _ = infer_file_type_from_url(norm_url)
        low_url = norm_url.lower()
        low_title = title.lower()

        is_official_servlet = any(h in low_url for h in OFFICIAL_DOC_URL_HINTS)
        has_doc_anchor = any(k in low_title for k in ("pdf", "csv", "excel", "download", "annexure", "gazette", "full report"))

        if ftype is None:
            if is_official_servlet or (has_doc_anchor and ("download" in low_url or "file" in low_url or "doc" in low_url)):
                ftype = "PDF"
            else:
                return

        seen_urls.add(norm_url)
        clean_title = " ".join(title.split()).strip()
        if not clean_title or len(clean_title) < 3:
            clean_title = Path(urlparse(norm_url).path).name or f"Official {ftype} Document"

        candidates.append(
            ProofCandidate(
                document_url=norm_url,
                document_title=clean_title[:300],
                expected_file_type=ftype,
                discovery_method=method,
                relevance_score=_score_candidate(norm_url, clean_title, ftype, signal_title, method),
            )
        )

    # 1. Standard <a href="..."> links
    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        text = " ".join(a.get_text(" ", strip=True).split())
        title_attr = str(a.get("title") or a.get("aria-label") or "").strip()
        label = text or title_attr
        if href and not href.lower().startswith("javascript"):
            _register(href, label, "HTML_ANCHOR")

        # Also inspect onclick / data-href / data-url attributes on anchors
        for attr in ("onclick", "data-href", "data-url", "data-pdf"):
            attr_val = str(a.get(attr) or "").strip()
            if not attr_val:
                continue
            if attr != "onclick":
                _register(attr_val, label or "Official Document", "ONCLICK_HANDLER")
            else:
                for match in JS_DOC_URL_RE.finditer(attr_val):
                    _register(match.group(1), label or "Official Document", "ONCLICK_HANDLER")

    # 2. Embedded <iframe>, <embed>, <object> tags (common on CGA, eGazette, PARIVESH, Sansad)
    for tag in soup.find_all(["iframe", "embed", "object"]):
        src = str(tag.get("src") or tag.get("data") or "").strip()
        if not src:
            continue
        title = str(tag.get("title") or tag.get("name") or "").strip() or "Embedded Official Document"
        _register(src, title, "IFRAME_EMBED")

    # 3. <button> / <span> / <td> onclick handlers referencing PDFs/CSVs
    for tag in soup.find_all(attrs={"onclick": True}):
        if tag.name == "a":
            continue
        onclick_val = str(tag.get("onclick") or "")
        label = " ".join(tag.get_text(" ", strip=True).split()) or str(tag.get("title") or "")
        for match in JS_DOC_URL_RE.finditer(onclick_val):
            _register(match.group(1), label or "Official Attachment", "ONCLICK_HANDLER")

    candidates.sort(key=lambda c: (-c.relevance_score, c.document_url))
    return candidates[:max_candidates]


def discover_proof_candidates_for_signal(
    *,
    source_url: str,
    title: str | None = None,
    metadata: dict[str, Any] | None = None,
    client: PoliteLiveScraper | None = None,
    max_candidates: int = 5,
    fetch_html_page: bool = True,
) -> list[ProofCandidate]:
    """Discover official proof document URLs for a scraped signal via metadata, direct URL, or HTML inspection."""
    meta = metadata or {}
    seen: set[str] = set()
    candidates: list[ProofCandidate] = []

    def _add(url: str, doc_title: str, method: str) -> None:
        clean_url = url.strip().split("#", 1)[0]
        if _is_junk_candidate(clean_url, doc_title) or clean_url in seen:
            return
        ftype, _ = infer_file_type_from_url(clean_url)
        if ftype is None:
            if any(h in clean_url.lower() for h in OFFICIAL_DOC_URL_HINTS):
                ftype = "PDF"
            else:
                return
        seen.add(clean_url)
        candidates.append(
            ProofCandidate(
                document_url=clean_url,
                document_title=doc_title[:300],
                expected_file_type=ftype,
                discovery_method=method,
                relevance_score=_score_candidate(clean_url, doc_title, ftype, title, method),
            )
        )

    # 1. Explicit proof URLs stored in signal metadata
    for key in METADATA_PROOF_URL_KEYS:
        val = meta.get(key)
        if isinstance(val, str) and val.strip():
            _add(val, title or f"Official {key.replace('_', ' ')}", "METADATA_HINT")

    extra_urls = meta.get("proof_urls")
    if isinstance(extra_urls, list):
        for entry in extra_urls:
            if isinstance(entry, str) and entry.strip():
                _add(entry, title or "Official Proof Attachment", "METADATA_HINT")
            elif isinstance(entry, dict) and isinstance(entry.get("url"), str):
                _add(entry["url"], str(entry.get("title") or title or "Official Proof Attachment"), "METADATA_HINT")

    # 2. Direct document URL on signal.source_url
    direct_type, _ = infer_file_type_from_url(source_url)
    if direct_type is not None:
        _add(source_url, title or Path(urlparse(source_url).path).name or f"Official {direct_type}", "DIRECT_URL")

    # 3. Fetch HTML detail page if source_url is an HTML page and we need embedded proofs
    if fetch_html_page and direct_type is None and client is not None and source_url.startswith(("http://", "https://")):
        resp = client.fetch(source_url, check_robots=False)
        if resp.ok and resp.body:
            ct = (resp.content_type or "").lower()
            # Sometimes a servlet URL without .pdf extension actually returns raw PDF/CSV directly!
            if resp.body[:5] == b"%PDF-" or "application/pdf" in ct:
                _add(resp.url, title or "Official PDF Document", "DIRECT_URL")
            elif "text/csv" in ct:
                _add(resp.url, title or "Official CSV Dataset", "DIRECT_URL")
            elif "html" in ct or b"<html" in resp.body[:2048].lower() or b"<a " in resp.body[:8192].lower():
                html_candidates = discover_proof_links_from_html(
                    resp.body,
                    resp.url,
                    signal_title=title,
                    max_candidates=max_candidates,
                )
                for hc in html_candidates:
                    if hc.document_url not in seen:
                        seen.add(hc.document_url)
                        candidates.append(hc)

    candidates.sort(key=lambda c: (-c.relevance_score, c.document_url))
    return candidates[:max_candidates]


def classify_downloaded_proof(
    raw_bytes: bytes,
    *,
    content_type: str | None = None,
    document_url: str = "",
    expected_file_type: str = "PDF",
) -> tuple[str | None, str | None, str | None]:
    """Validate downloaded bytes via magic headers and reject fake HTML error/login pages.

    Returns `(file_type, mime_type, rejection_reason)`.
    """
    if not raw_bytes:
        return (None, None, "Empty response body")

    head = raw_bytes[:1024].lstrip()
    head_low = head.lower()
    ct = (content_type or "").lower()

    # 1. PDF magic bytes
    if raw_bytes[:5] == b"%PDF-" or b"%PDF-" in raw_bytes[:64]:
        return ("PDF", "application/pdf", None)

    # 2. Reject HTML pages disguised as PDF/CSV/XLSX/TXT
    looks_like_html = (
        head_low.startswith((b"<!doctype html", b"<html", b"<head", b"<body", b"<script"))
        or ("text/html" in ct and b"<html" in raw_bytes[:4096].lower())
    )
    if looks_like_html:
        return (None, None, "Server returned HTML page instead of a proof document (login wall or 404 page)")

    # 3. Office Open XML (ZIP container: XLSX / DOCX)
    if raw_bytes[:4] == b"PK\x03\x04":
        url_type, url_mime = infer_file_type_from_url(document_url)
        if url_type == "DOCX" or "wordprocessingml" in ct or b"word/document.xml" in raw_bytes[:8192]:
            return ("DOCX", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", None)
        return ("XLSX", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", None)

    # 4. JSON
    if "json" in ct or expected_file_type == "JSON" or head[:1] in (b"{", b"["):
        try:
            json.loads(raw_bytes.decode("utf-8-sig", errors="strict"))
            return ("JSON", "application/json", None)
        except Exception:
            if expected_file_type == "JSON":
                return (None, None, "Invalid JSON payload")

    # 5. XML
    if "xml" in ct or expected_file_type == "XML" or head_low.startswith(b"<?xml"):
        return ("XML", "application/xml", None)

    # 6. CSV / TSV
    url_type, _ = infer_file_type_from_url(document_url)
    if "csv" in ct or "tab-separated" in ct or url_type == "CSV" or expected_file_type == "CSV":
        try:
            sample = raw_bytes[:4096].decode("utf-8-sig", errors="replace")
            if "," in sample or "\t" in sample or "\n" in sample:
                return ("CSV", "text/csv", None)
        except Exception:
            pass

    # 7. Plain text
    if "text/plain" in ct or url_type == "TXT" or expected_file_type == "TXT":
        return ("TXT", "text/plain", None)

    return (None, None, f"Unrecognized or unsupported document format (content-type: {content_type or 'unknown'})")


def extract_proof_content(
    raw_bytes: bytes,
    *,
    file_type: str,
    mime_type: str,
) -> ProofExtractionResult:
    """Extract DPDP-scrubbed text preview, page/row counts, and INR amounts from verified proof bytes."""
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    byte_size = len(raw_bytes)

    if file_type == "PDF":
        pdf_doc = extract_pdf_bytes(raw_bytes, enable_ocr_fallback=False)
        preview = pdf_doc.full_text[:PREVIEW_CHAR_LIMIT].strip() if pdf_doc.full_text else None
        tables_count = sum(len(p.tables) for p in pdf_doc.pages)
        return ProofExtractionResult(
            file_type="PDF",
            mime_type=mime_type,
            sha256_hash=sha256_hash,
            byte_size=byte_size,
            page_count=pdf_doc.page_count,
            extracted_text_preview=preview,
            extracted_amount_inr=extract_inr_amount(pdf_doc.full_text),
            pii_redactions=pdf_doc.total_pii_redactions,
            metadata={
                "is_scanned": pdf_doc.is_scanned,
                "tables_count": tables_count,
                "warnings": pdf_doc.warnings[:5],
            },
        )

    if file_type == "CSV":
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        rows = [r for r in reader if any(cell.strip() for cell in r)]
        headers = [c.strip() for c in rows[0]] if rows else []
        data_rows = rows[1:] if len(rows) > 1 else []
        preview_lines = [" | ".join(headers)] if headers else []
        for r in data_rows[:12]:
            preview_lines.append(" | ".join(c.strip() for c in r[:12]))
        scrubbed = scrub_text("\n".join(preview_lines))
        return ProofExtractionResult(
            file_type="CSV",
            mime_type=mime_type,
            sha256_hash=sha256_hash,
            byte_size=byte_size,
            row_count=len(data_rows),
            extracted_text_preview=scrubbed.cleaned_text[:PREVIEW_CHAR_LIMIT].strip() or None,
            extracted_amount_inr=extract_inr_amount(scrubbed.cleaned_text),
            pii_redactions=scrubbed.redactions_count,
            metadata={"columns": headers[:25], "total_columns": len(headers)},
        )

    if file_type == "XLSX":
        try:
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
            sheet_names = list(wb.sheetnames)
            total_rows = 0
            preview_lines: list[str] = []
            headers: list[str] = []
            if sheet_names:
                ws = wb[sheet_names[0]]
                for idx, row in enumerate(ws.iter_rows(values_only=True)):
                    cells = [str(c).strip() if c is not None else "" for c in row]
                    if not any(cells):
                        continue
                    if idx == 0:
                        headers = cells[:20]
                    else:
                        total_rows += 1
                    if len(preview_lines) < 15:
                        preview_lines.append(" | ".join(cells[:12]))
            wb.close()
            scrubbed = scrub_text("\n".join(preview_lines))
            return ProofExtractionResult(
                file_type="XLSX",
                mime_type=mime_type,
                sha256_hash=sha256_hash,
                byte_size=byte_size,
                row_count=total_rows,
                extracted_text_preview=scrubbed.cleaned_text[:PREVIEW_CHAR_LIMIT].strip() or None,
                extracted_amount_inr=extract_inr_amount(scrubbed.cleaned_text),
                pii_redactions=scrubbed.redactions_count,
                metadata={"sheets": sheet_names[:10], "columns": headers},
            )
        except ImportError:
            # Pure-stdlib XLSX fallback (reads sharedStrings.xml + sheet1.xml via zipfile)
            try:
                import zipfile
                import xml.etree.ElementTree as ET

                with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                    names = zf.namelist()
                    shared: list[str] = []
                    if "xl/sharedStrings.xml" in names:
                        ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                        for si in ss_root.iter():
                            if si.tag.endswith("}si"):
                                shared.append("".join(si.itertext()).strip())
                    sheet_files = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
                    headers: list[str] = []
                    preview_lines: list[str] = []
                    total_rows = 0
                    if sheet_files:
                        ws_root = ET.fromstring(zf.read(sheet_files[0]))
                        for r_idx, row_el in enumerate(el for el in ws_root.iter() if el.tag.endswith("}row")):
                            cells: list[str] = []
                            for c_el in row_el:
                                if not c_el.tag.endswith("}c"):
                                    continue
                                cell_type = c_el.attrib.get("t", "")
                                val_txt = ""
                                for child in c_el:
                                    if child.tag.endswith("}v") and child.text is not None:
                                        if cell_type == "s" and child.text.isdigit() and int(child.text) < len(shared):
                                            val_txt = shared[int(child.text)]
                                        else:
                                            val_txt = child.text.strip()
                                    elif child.tag.endswith("}is"):
                                        val_txt = "".join(child.itertext()).strip()
                                cells.append(val_txt)
                            if not any(cells):
                                continue
                            if r_idx == 0:
                                headers = cells[:20]
                            else:
                                total_rows += 1
                            if len(preview_lines) < 15:
                                preview_lines.append(" | ".join(cells[:12]))
                scrubbed = scrub_text("\n".join(preview_lines))
                return ProofExtractionResult(
                    file_type="XLSX",
                    mime_type=mime_type,
                    sha256_hash=sha256_hash,
                    byte_size=byte_size,
                    row_count=total_rows,
                    extracted_text_preview=scrubbed.cleaned_text[:PREVIEW_CHAR_LIMIT].strip() or None,
                    extracted_amount_inr=extract_inr_amount(scrubbed.cleaned_text),
                    pii_redactions=scrubbed.redactions_count,
                    metadata={"sheets": [Path(s).stem for s in sheet_files[:10]], "columns": headers, "parser": "stdlib_xml"},
                )
            except Exception as exc:
                return ProofExtractionResult(
                    file_type="XLSX",
                    mime_type=mime_type,
                    sha256_hash=sha256_hash,
                    byte_size=byte_size,
                    metadata={"extraction_warning": str(exc)},
                )
        except Exception as exc:
            return ProofExtractionResult(
                file_type="XLSX",
                mime_type=mime_type,
                sha256_hash=sha256_hash,
                byte_size=byte_size,
                metadata={"extraction_warning": str(exc)},
            )

    if file_type == "DOCX":
        try:
            import zipfile
            import xml.etree.ElementTree as ET

            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            paragraphs = [
                "".join(p.itertext()).strip()
                for p in root.iter()
                if p.tag.endswith("}p") and "".join(p.itertext()).strip()
            ]
            scrubbed = scrub_text("\n".join(paragraphs[:80]))
            return ProofExtractionResult(
                file_type="DOCX",
                mime_type=mime_type,
                sha256_hash=sha256_hash,
                byte_size=byte_size,
                extracted_text_preview=scrubbed.cleaned_text[:PREVIEW_CHAR_LIMIT].strip() or None,
                extracted_amount_inr=extract_inr_amount(scrubbed.cleaned_text),
                pii_redactions=scrubbed.redactions_count,
                metadata={"paragraphs_count": len(paragraphs)},
            )
        except Exception as exc:
            return ProofExtractionResult(
                file_type="DOCX",
                mime_type=mime_type,
                sha256_hash=sha256_hash,
                byte_size=byte_size,
                metadata={"extraction_warning": str(exc)},
            )

    # TXT / XML / JSON
    decoded = raw_bytes.decode("utf-8-sig", errors="replace")
    if file_type == "JSON":
        try:
            decoded = json.dumps(json.loads(decoded), indent=2, ensure_ascii=False)
        except Exception:
            pass
    scrubbed = scrub_text(decoded[:8000])
    return ProofExtractionResult(
        file_type=file_type,
        mime_type=mime_type,
        sha256_hash=sha256_hash,
        byte_size=byte_size,
        row_count=decoded.count("\n") + 1 if decoded else 0,
        extracted_text_preview=scrubbed.cleaned_text[:PREVIEW_CHAR_LIMIT].strip() or None,
        extracted_amount_inr=extract_inr_amount(scrubbed.cleaned_text),
        pii_redactions=scrubbed.redactions_count,
    )


def _file_extension_for_type(file_type: str) -> str:
    return {
        "PDF": "pdf",
        "CSV": "csv",
        "TXT": "txt",
        "XLSX": "xlsx",
        "DOCX": "docx",
        "XML": "xml",
        "JSON": "json",
    }.get(file_type.upper(), "bin")


def harvest_proofs_for_signals(
    session: Any,
    signals: list[Any],
    *,
    client: PoliteLiveScraper | None = None,
    max_proofs_per_signal: int = 3,
    fetch_content: bool = True,
    base_local_dir: Path | None = None,
) -> dict[str, Any]:
    """Discover, download, verify, archive, and link official proof documents for a list of `ScrapedSignal` rows."""
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.db.models import EntityLink, ProofDocument
    from services.connectors.db_utils import get_or_create_source, record_raw_document
    from services.connectors.storage import archive_raw_bytes

    http_client = client or PoliteLiveScraper(timeout_seconds=15.0, max_retries=1)
    stats: dict[str, Any] = {
        "signals_scanned": 0,
        "signals_with_proofs": 0,
        "candidates_discovered": 0,
        "proofs_verified": 0,
        "proofs_discovered_only": 0,
        "proofs_failed": 0,
        "entity_links_created": 0,
        "bytes_archived": 0,
        "pii_redactions": 0,
        "by_file_type": {},
    }

    source_cache: dict[str, uuid.UUID] = {}
    verified_proof_rows: list[ProofDocument] = []

    for sig in signals:
        stats["signals_scanned"] += 1
        meta = dict(sig.raw_metadata_json or {})
        candidates = discover_proof_candidates_for_signal(
            source_url=sig.source_url,
            title=sig.title,
            metadata=meta,
            client=http_client if fetch_content else None,
            max_candidates=max_proofs_per_signal,
            fetch_html_page=fetch_content,
        )
        if not candidates:
            continue

        stats["candidates_discovered"] += len(candidates)
        if sig.scraper_code not in source_cache:
            src = get_or_create_source(
                session,
                source_code=sig.scraper_code,
                portal_name=sig.ministry_or_agency or sig.scraper_code,
                base_url=sig.source_url,
                tier="TIER_1_HOURLY",
            )
            source_cache[sig.scraper_code] = src.source_id
        source_id = source_cache[sig.scraper_code]

        signal_got_verified = False
        primary_raw_doc_id: uuid.UUID | None = None

        for cand in candidates:
            url_hash = compute_url_hash(cand.document_url)
            existing = session.execute(
                select(ProofDocument).where(
                    ProofDocument.signal_id == sig.signal_id,
                    ProofDocument.document_url_hash == url_hash,
                )
            ).scalar_one_or_none()

            if existing is not None and existing.verification_status == "VERIFIED_ARCHIVED":
                signal_got_verified = True
                if primary_raw_doc_id is None and existing.raw_doc_id is not None:
                    primary_raw_doc_id = existing.raw_doc_id
                continue

            now_utc = datetime.now(timezone.utc)
            raw_doc_id: uuid.UUID | None = None
            status = "DISCOVERED_ONLY"
            ftype = cand.expected_file_type
            mime = EXTENSION_MAP.get(f".{ftype.lower()}", (ftype, "application/octet-stream"))[1]
            sha256_hash: str | None = None
            byte_size: int | None = None
            page_count: int | None = None
            row_count: int | None = None
            preview: str | None = None
            extracted_amt: Decimal | None = None
            pii_redactions = 0
            http_status: int | None = None
            s3_key: str | None = None
            err_msg: str | None = None
            proof_meta: dict[str, Any] = {
                "source_page_url": sig.source_url,
                "relevance_score": cand.relevance_score,
            }

            if fetch_content:
                resp = http_client.fetch(cand.document_url, check_robots=False)
                http_status = resp.status_code
                if not resp.ok or not resp.body:
                    status = "FETCH_FAILED"
                    err_msg = resp.error or f"HTTP {resp.status_code}"
                    stats["proofs_failed"] += 1
                elif len(resp.body) > MAX_PROOF_BYTES:
                    status = "SKIPPED_TOO_LARGE"
                    byte_size = len(resp.body)
                    err_msg = f"Document exceeds {MAX_PROOF_BYTES // (1024 * 1024)} MB safety limit"
                    stats["proofs_failed"] += 1
                else:
                    detected_type, detected_mime, reject_reason = classify_downloaded_proof(
                        resp.body,
                        content_type=resp.content_type,
                        document_url=resp.url,
                        expected_file_type=cand.expected_file_type,
                    )
                    if reject_reason or detected_type is None or detected_mime is None:
                        status = "FETCH_FAILED"
                        err_msg = reject_reason or "Unsupported document format"
                        stats["proofs_failed"] += 1
                    else:
                        extracted = extract_proof_content(
                            resp.body,
                            file_type=detected_type,
                            mime_type=detected_mime,
                        )
                        archived = archive_raw_bytes(
                            source_code=f"{sig.scraper_code}_proofs",
                            content=resp.body,
                            extension=_file_extension_for_type(extracted.file_type),
                            base_local_dir=base_local_dir,
                        )
                        raw_doc = record_raw_document(
                            session,
                            source_id=source_id,
                            source_url=resp.url,
                            sha256_hash=archived.sha256_hash,
                            s3_key=archived.s3_key,
                            mime_type=extracted.mime_type,
                            extractor_version="phase10.4b-proof-harvester-v1.0",
                        )
                        raw_doc_id = raw_doc.doc_id
                        status = "VERIFIED_ARCHIVED"
                        ftype = extracted.file_type
                        mime = extracted.mime_type
                        sha256_hash = extracted.sha256_hash
                        byte_size = extracted.byte_size
                        page_count = extracted.page_count
                        row_count = extracted.row_count
                        preview = extracted.extracted_text_preview
                        extracted_amt = extracted.extracted_amount_inr
                        pii_redactions = extracted.pii_redactions
                        s3_key = archived.s3_key
                        proof_meta.update(extracted.metadata)

                        signal_got_verified = True
                        if primary_raw_doc_id is None:
                            primary_raw_doc_id = raw_doc_id
                        stats["proofs_verified"] += 1
                        stats["bytes_archived"] += byte_size
                        stats["pii_redactions"] += pii_redactions
                        stats["by_file_type"][ftype] = stats["by_file_type"].get(ftype, 0) + 1
            else:
                stats["proofs_discovered_only"] += 1

            if existing is None:
                proof_row = ProofDocument(
                    proof_id=uuid.uuid4(),
                    signal_id=sig.signal_id,
                    raw_doc_id=raw_doc_id,
                    scraper_code=sig.scraper_code,
                    document_url=cand.document_url,
                    document_url_hash=url_hash,
                    document_title=cand.document_title,
                    file_type=ftype,
                    mime_type=mime,
                    discovery_method=cand.discovery_method,
                    verification_status=status,
                    sha256_hash=sha256_hash,
                    byte_size=byte_size,
                    page_count=page_count,
                    row_count=row_count,
                    extracted_text_preview=preview,
                    extracted_amount_inr=extracted_amt,
                    pii_redactions=pii_redactions,
                    http_status=http_status,
                    s3_key=s3_key,
                    error_message=err_msg,
                    metadata_json=proof_meta,
                    fetched_at=now_utc if fetch_content else None,
                )
                session.add(proof_row)
                session.flush()
            else:
                proof_row = existing
                proof_row.raw_doc_id = raw_doc_id or proof_row.raw_doc_id
                proof_row.file_type = ftype
                proof_row.mime_type = mime
                proof_row.verification_status = status
                proof_row.sha256_hash = sha256_hash or proof_row.sha256_hash
                proof_row.byte_size = byte_size if byte_size is not None else proof_row.byte_size
                proof_row.page_count = page_count if page_count is not None else proof_row.page_count
                proof_row.row_count = row_count if row_count is not None else proof_row.row_count
                proof_row.extracted_text_preview = preview or proof_row.extracted_text_preview
                proof_row.extracted_amount_inr = extracted_amt if extracted_amt is not None else proof_row.extracted_amount_inr
                proof_row.pii_redactions = pii_redactions
                proof_row.http_status = http_status
                proof_row.s3_key = s3_key or proof_row.s3_key
                proof_row.error_message = err_msg
                proof_row.metadata_json = {**(proof_row.metadata_json or {}), **proof_meta}
                proof_row.fetched_at = now_utc if fetch_content else proof_row.fetched_at
                session.flush()

            if status == "VERIFIED_ARCHIVED":
                verified_proof_rows.append(proof_row)
                # Wire entity_links edge: SCRAPED_SIGNAL --(HAS_OFFICIAL_PROOF)--> PROOF_DOCUMENT
                res = session.execute(
                    pg_insert(EntityLink)
                    .values(
                        link_id=uuid.uuid4(),
                        from_type="SCRAPED_SIGNAL",
                        from_id=sig.signal_id,
                        to_type="PROOF_DOCUMENT",
                        to_id=proof_row.proof_id,
                        relation_type="HAS_OFFICIAL_PROOF",
                        confidence_score=1.0,
                    )
                    .on_conflict_do_nothing(constraint="uq_entity_links_edge")
                )
                if res.rowcount:
                    stats["entity_links_created"] += 1

                # Upgrade signal amount_inr if signal had none and proof document carried an official ₹ figure
                if sig.amount_inr is None and extracted_amt is not None:
                    sig.amount_inr = extracted_amt

        if signal_got_verified:
            stats["signals_with_proofs"] += 1
            if primary_raw_doc_id is not None:
                updated_meta = dict(sig.raw_metadata_json or {})
                if sig.source_doc_id and sig.source_doc_id != primary_raw_doc_id and "batch_raw_doc_id" not in updated_meta:
                    updated_meta["batch_raw_doc_id"] = str(sig.source_doc_id)
                updated_meta["primary_proof_raw_doc_id"] = str(primary_raw_doc_id)
                updated_meta["has_verified_proof"] = True
                sig.raw_metadata_json = updated_meta
                sig.source_doc_id = primary_raw_doc_id
                session.flush()

    # Index newly verified proofs into Phase 5 SearchChunk for RAG Q&A citations
    if verified_proof_rows:
        try:
            from services.intelligence.indexer import index_proof_documents

            stats["proofs_indexed"] = index_proof_documents(session, verified_proof_rows)
        except Exception:
            stats["proofs_indexed"] = 0

    return stats


def harvest_proofs_from_db(
    session: Any,
    *,
    scraper_code: str = "all",
    signal_id: uuid.UUID | None = None,
    max_signals: int = 30,
    max_proofs_per_signal: int = 3,
    only_missing: bool = True,
    client: PoliteLiveScraper | None = None,
    base_local_dir: Path | None = None,
) -> dict[str, Any]:
    """Query stored `ScrapedSignal` rows and run the Proof Harvester across them."""
    from sqlalchemy import desc, exists, select

    from app.db.models import ProofDocument, ScrapedSignal

    stmt = select(ScrapedSignal)
    if signal_id is not None:
        stmt = stmt.where(ScrapedSignal.signal_id == signal_id)
    else:
        if scraper_code and scraper_code.strip().lower() != "all":
            stmt = stmt.where(ScrapedSignal.scraper_code == scraper_code.strip().lower())
        if only_missing:
            verified_exists = exists().where(
                ProofDocument.signal_id == ScrapedSignal.signal_id,
                ProofDocument.verification_status == "VERIFIED_ARCHIVED",
            )
            stmt = stmt.where(~verified_exists)
        stmt = stmt.order_by(desc(ScrapedSignal.published_at).nullslast(), desc(ScrapedSignal.scraped_at)).limit(
            max_signals
        )

    signals = list(session.execute(stmt).scalars().all())
    stats = harvest_proofs_for_signals(
        session,
        signals,
        client=client,
        max_proofs_per_signal=max_proofs_per_signal,
        fetch_content=True,
        base_local_dir=base_local_dir,
    )
    session.commit()
    return {
        "scraper_code": scraper_code,
        "signal_id": str(signal_id) if signal_id else None,
        **stats,
    }
