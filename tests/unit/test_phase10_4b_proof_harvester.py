"""Unit tests for Phase 10.4b: Official Proof & Document Evidence Harvester."""

from __future__ import annotations

import io
import zipfile
from decimal import Decimal

from pypdf import PdfWriter

from app.db.models import ProofDocument
from app.api.v1.scrapers import scrapers_router
from services.scrapers.engine import FetchResponse
from services.scrapers.proof_harvester import (
    classify_downloaded_proof,
    discover_proof_candidates_for_signal,
    discover_proof_links_from_html,
    extract_proof_content,
    infer_file_type_from_url,
)


def _make_minimal_pdf_bytes() -> bytes:
    """Create a valid 1-page PDF in memory using pypdf."""
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _make_sample_xlsx_bytes() -> bytes:
    """Create a minimal valid OOXML .xlsx workbook using openpyxl if installed, else pure stdlib zipfile."""
    try:
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "StateAllocations"
        ws.append(["State", "Allocation", "Contact"])
        ws.append(["Uttar Pradesh", "Rs. 4,250 crore", "officer@nic.in"])
        ws.append(["Maharashtra", "Rs. 3,100 crore", "9876543210"])
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    except ImportError:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "xl/worksheets/sheet1.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                '<row r="1"><c r="A1" t="inlineStr"><is><t>State</t></is></c>'
                '<c r="B1" t="inlineStr"><is><t>Allocation</t></is></c>'
                '<c r="C1" t="inlineStr"><is><t>Contact</t></is></c></row>'
                '<row r="2"><c r="A2" t="inlineStr"><is><t>Uttar Pradesh</t></is></c>'
                '<c r="B2" t="inlineStr"><is><t>Rs. 4,250 crore</t></is></c>'
                '<c r="C2" t="inlineStr"><is><t>officer@nic.in</t></is></c></row>'
                '<row r="3"><c r="A3" t="inlineStr"><is><t>Maharashtra</t></is></c>'
                '<c r="B3" t="inlineStr"><is><t>Rs. 3,100 crore</t></is></c>'
                '<c r="C3" t="inlineStr"><is><t>9876543210</t></is></c></row>'
                "</sheetData></worksheet>",
            )
        return buf.getvalue()


def test_infer_file_type_from_url() -> None:
    assert infer_file_type_from_url("https://cag.gov.in/uploads/download_audit_report/2026/Report_No_12.pdf") == (
        "PDF",
        "application/pdf",
    )
    assert infer_file_type_from_url("https://data.gov.in/files/budget_actuals_2026.csv?download=1") == (
        "CSV",
        "text/csv",
    )
    assert infer_file_type_from_url("https://cga.nic.in/MonthlyReport/summary.txt") == ("TXT", "text/plain")
    assert infer_file_type_from_url("https://eprocure.gov.in/boq_schedule.xlsx")[0] == "XLSX"
    assert infer_file_type_from_url("https://pib.gov.in/PressReleasePage.aspx?PRID=2088123") == (None, None)


def test_discover_proof_links_from_html_anchors_iframes_onclick_and_junk_filtering() -> None:
    html = b"""
    <html>
      <body>
        <a href="/privacy-policy.pdf">Privacy Policy PDF</a>
        <a href="https://twitter.com/pib_india">Follow us</a>
        <a href="/WriteReadData/Report_No_7_Bharatmala.pdf">Download Full Audit Report No. 7 on Bharatmala (PDF)</a>
        <a href="/data/state_expenditure_2026.csv">State Expenditure CSV Dataset</a>
        <iframe src="/ShowPDF?id=99412" title="Official Gazette Notification"></iframe>
        <button onclick="window.open('/annexures/boq_highway_pkg3.xlsx', '_blank')">Download BOQ Excel</button>
        <a href="/notes/press_summary.txt">Plain Text Press Note</a>
      </body>
    </html>
    """
    candidates = discover_proof_links_from_html(
        html,
        "https://cag.gov.in/en/audit-report/details/123",
        signal_title="CAG Performance Audit Report No. 7 on Bharatmala Highway Corridors",
        max_candidates=10,
    )
    urls = [c.document_url for c in candidates]
    types = {c.expected_file_type for c in candidates}
    methods = {c.discovery_method for c in candidates}

    assert "https://cag.gov.in/WriteReadData/Report_No_7_Bharatmala.pdf" in urls
    assert "https://cag.gov.in/data/state_expenditure_2026.csv" in urls
    assert "https://cag.gov.in/ShowPDF?id=99412" in urls
    assert "https://cag.gov.in/annexures/boq_highway_pkg3.xlsx" in urls
    assert "https://cag.gov.in/notes/press_summary.txt" in urls
    # Junk privacy policy & social links must be filtered out
    assert not any("privacy-policy" in u for u in urls)
    assert not any("twitter.com" in u for u in urls)
    # Highest-relevance candidate should be the matching Bharatmala PDF report
    assert candidates[0].document_url.endswith("Report_No_7_Bharatmala.pdf")
    assert {"PDF", "CSV", "XLSX", "TXT"}.issubset(types)
    assert {"HTML_ANCHOR", "IFRAME_EMBED", "ONCLICK_HANDLER"}.issubset(methods)


def test_classify_downloaded_proof_magic_bytes_and_fake_html_rejection() -> None:
    pdf_bytes = _make_minimal_pdf_bytes()
    ftype, mime, err = classify_downloaded_proof(
        pdf_bytes, content_type="application/octet-stream", document_url="https://sansad.in/ShowPDF?id=1"
    )
    assert ftype == "PDF"
    assert mime == "application/pdf"
    assert err is None

    # Fake HTML 404/login page disguised at a .pdf URL MUST be rejected
    fake_html = b"<!DOCTYPE html><html><head><title>404 Not Found</title></head><body>Session Expired</body></html>"
    ftype2, mime2, err2 = classify_downloaded_proof(
        fake_html, content_type="text/html; charset=utf-8", document_url="https://egazette.gov.in/doc.pdf"
    )
    assert ftype2 is None
    assert mime2 is None
    assert err2 is not None and "HTML" in err2

    # Valid CSV
    csv_bytes = b"State,Amount_Cr\nUttar Pradesh,4200\nMaharashtra,3100\n"
    ftype3, mime3, err3 = classify_downloaded_proof(
        csv_bytes, content_type="text/csv", document_url="https://cga.nic.in/accounts.csv", expected_file_type="CSV"
    )
    assert ftype3 == "CSV"
    assert mime3 == "text/csv"
    assert err3 is None


def test_extract_proof_content_pdf_csv_txt_xlsx_with_dpdp_scrubbing() -> None:
    # 1. PDF
    pdf_res = extract_proof_content(_make_minimal_pdf_bytes(), file_type="PDF", mime_type="application/pdf")
    assert pdf_res.file_type == "PDF"
    assert pdf_res.page_count == 1
    assert len(pdf_res.sha256_hash) == 64

    # 2. CSV with PII + INR amount
    csv_payload = (
        "Ministry,Sanction_Amount,Contact_Phone,Email\n"
        "Ministry of Railways,Rs. 18658 crore,9876543210,director.rail@gov.in\n"
        "Ministry of Finance,Rs. 1200 crore,9123456789,budget@nic.in\n"
    ).encode("utf-8")
    csv_res = extract_proof_content(csv_payload, file_type="CSV", mime_type="text/csv")
    assert csv_res.row_count == 2
    assert csv_res.pii_redactions >= 1
    assert "9876543210" not in (csv_res.extracted_text_preview or "")
    assert csv_res.extracted_amount_inr == Decimal("186580000000.00")
    assert csv_res.metadata["columns"] == ["Ministry", "Sanction_Amount", "Contact_Phone", "Email"]

    # 3. TXT with PII + INR amount
    txt_payload = (
        "Official Notification S.O. 1422(E): Sanctioned Rs. 950 crore for NH-44 corridor. "
        "Nodal officer mobile 9988776655 email nodal@nhai.org."
    ).encode("utf-8")
    txt_res = extract_proof_content(txt_payload, file_type="TXT", mime_type="text/plain")
    assert txt_res.file_type == "TXT"
    assert txt_res.pii_redactions >= 1
    assert "9988776655" not in (txt_res.extracted_text_preview or "")
    assert txt_res.extracted_amount_inr == Decimal("9500000000.00")

    # 4. XLSX with PII + INR amount
    xlsx_res = extract_proof_content(
        _make_sample_xlsx_bytes(),
        file_type="XLSX",
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    assert xlsx_res.file_type == "XLSX"
    assert xlsx_res.row_count == 2
    assert xlsx_res.pii_redactions >= 1
    assert "9876543210" not in (xlsx_res.extracted_text_preview or "")
    assert xlsx_res.extracted_amount_inr == Decimal("42500000000.00")
    assert xlsx_res.metadata["sheets"]


def test_discover_proof_candidates_for_signal_via_metadata_and_html_fetch() -> None:
    class _FakeClient:
        def fetch(self, url: str, *, check_robots: bool = True) -> FetchResponse:
            return FetchResponse(
                url=url,
                status_code=200,
                body=b'<html><body><a href="/files/official_order_2026.pdf">Official Order PDF</a></body></html>',
                content_type="text/html",
                ok=True,
            )

    cands = discover_proof_candidates_for_signal(
        source_url="https://pib.gov.in/PressReleasePage.aspx?PRID=999",
        title="Cabinet Approves Highway Project",
        metadata={"csv_url": "https://pib.gov.in/files/annexure_projects.csv"},
        client=_FakeClient(),  # type: ignore[arg-type]
        max_candidates=5,
        fetch_html_page=True,
    )
    urls = [c.document_url for c in cands]
    assert "https://pib.gov.in/files/annexure_projects.csv" in urls
    assert "https://pib.gov.in/files/official_order_2026.pdf" in urls


def test_proof_document_model_and_api_routes_registered() -> None:
    assert ProofDocument.__tablename__ == "proof_documents"
    cols = set(ProofDocument.__table__.columns.keys())
    assert {
        "proof_id",
        "signal_id",
        "raw_doc_id",
        "document_url",
        "file_type",
        "verification_status",
        "sha256_hash",
        "extracted_text_preview",
        "pii_redactions",
    }.issubset(cols)

    paths = {getattr(route, "path", None) for route in scrapers_router.routes}
    assert "/scrapers/proofs" in paths
    assert "/scrapers/proofs/summary" in paths
    assert "/scrapers/proofs/harvest" in paths
