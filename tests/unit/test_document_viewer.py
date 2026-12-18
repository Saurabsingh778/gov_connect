"""Unit tests for GovConnect In-App Document Viewer (CSV, PDF, JSON, Text) & Document API Routes."""

from __future__ import annotations

import importlib.util
import unittest
import uuid

from services.intelligence.document_viewer import (
    detect_document_kind,
    infer_filename,
    infer_mime_type,
    parse_csv_preview,
    parse_json_preview,
    parse_pdf_preview,
)


def _minimal_pdf_bytes() -> bytes:
    """Return a valid minimal 1-page PDF document."""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R >> endobj\n"
        b"4 0 obj << /Length 44 >> stream\n"
        b"BT /F1 12 Tf 20 100 Td (GovConnect Tender) Tj ET\n"
        b"endstream endobj\n"
        b"xref\n0 5\n"
        b"0000000000 65535 f \n"
        b"0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"0000000115 00000 n \n"
        b"0000000200 00000 n \n"
        b"trailer << /Size 5 /Root 1 0 R >>\n"
        b"startxref\n295\n%%EOF\n"
    )


class TestDocumentViewerParsers(unittest.TestCase):
    def test_detect_document_kind_and_mime_inference(self) -> None:
        self.assertEqual(detect_document_kind(raw_bytes=b"%PDF-1.7\n..."), "pdf")
        self.assertEqual(
            detect_document_kind(source_url="https://raw.githubusercontent.com/org/repo/main/all_tenders.csv"),
            "csv",
        )
        self.assertEqual(detect_document_kind(raw_bytes=b'{"a": 1}'), "json")
        self.assertEqual(infer_filename("raw/a/b/all_tenders.csv", None, "csv"), "all_tenders.csv")
        self.assertEqual(infer_mime_type("pdf"), "application/pdf")
        self.assertEqual(infer_mime_type("csv"), "text/csv; charset=utf-8")

    def test_csv_preview_handles_bom_quoted_commas_highlight_and_search(self) -> None:
        csv_bytes = (
            '\ufeff"Tender ID","Title","Amount (INR)"\n'
            '2017_BTC_2895_1,"Construction of Center, Kokrajhar","4,78,33,868"\n'
            '2017_BTC_3541_1,"Road from NH 31C, Chirang","4,99,02,750"\n'
            '2018_PWD_1001_1,"Bridge across Brahmaputra","12,50,00,000"\n'
        ).encode("utf-8")

        # Highlight should float the matching row to the top
        res = parse_csv_preview(csv_bytes, highlight="2017_BTC_3541_1", page=1, page_size=2)
        self.assertEqual(res["columns"], ["Tender ID", "Title", "Amount (INR)"])
        self.assertEqual(res["total_rows"], 3)
        self.assertEqual(res["highlighted_count"], 1)
        self.assertEqual(len(res["rows"]), 2)
        self.assertTrue(res["rows"][0]["highlighted"])
        self.assertEqual(res["rows"][0]["cells"][0], "2017_BTC_3541_1")
        self.assertEqual(res["rows"][0]["cells"][1], "Road from NH 31C, Chirang")

        # Search filter narrows rows
        filtered = parse_csv_preview(csv_bytes, q="brahmaputra", page=1, page_size=10)
        self.assertEqual(filtered["filtered_rows"], 1)
        self.assertEqual(filtered["rows"][0]["cells"][0], "2018_PWD_1001_1")

    def test_json_and_pdf_preview_parsers(self) -> None:
        json_res = parse_json_preview(b'{"project":"Assam Water","budget":100}')
        self.assertIn('"project": "Assam Water"', json_res["text_preview"])
        self.assertFalse(json_res["truncated"])

        pdf_res = parse_pdf_preview(_minimal_pdf_bytes())
        self.assertIn("page_count", pdf_res)
        self.assertIn("pdf_pages", pdf_res)
        self.assertGreaterEqual(len(pdf_res["pdf_pages"]), 1)

    def test_document_preview_schema_and_fastapi_routes(self) -> None:
        from app.schemas.documents import CsvRowOut, DocumentPreviewResponse

        doc_id = uuid.uuid4()
        model = DocumentPreviewResponse(
            doc_id=doc_id,
            kind="csv",
            filename="all_tenders.csv",
            content_type="text/csv; charset=utf-8",
            byte_size=1024,
            raw_url=f"/api/v1/documents/{doc_id}/raw",
            download_url=f"/api/v1/documents/{doc_id}/raw?download=true",
            columns=["Tender ID", "Title"],
            rows=[CsvRowOut(row_number=1, cells=["T1", "Road Work"], highlighted=True)],
            total_rows=1,
            filtered_rows=1,
            highlighted_count=1,
        )
        self.assertEqual(model.kind, "csv")

        if importlib.util.find_spec("sqlalchemy") is None or importlib.util.find_spec("fastapi") is None:
            return

        from app.main import app

        paths = set(app.openapi()["paths"].keys())
        self.assertIn("/api/v1/documents/{doc_id}/preview", paths)
        self.assertIn("/api/v1/documents/{doc_id}/raw", paths)


if __name__ == "__main__":
    unittest.main()
