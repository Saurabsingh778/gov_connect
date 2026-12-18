"""Unit tests for Phase 1 Wave 3 connectors and Document Intelligence pipeline."""

import sys
import types
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

# Provide lightweight stub for sqlalchemy if running in minimal test environments
# without database drivers installed (pure-function parser tests don't touch DB).
if "sqlalchemy" not in sys.modules:
    sa_stub = types.ModuleType("sqlalchemy")
    sa_stub.select = MagicMock()
    sa_stub.func = MagicMock()
    sa_stub.create_engine = MagicMock()
    sa_orm = types.ModuleType("sqlalchemy.orm")
    sa_orm.Session = object
    sa_orm.sessionmaker = MagicMock()
    sa_dialects = types.ModuleType("sqlalchemy.dialects")
    sa_pg = types.ModuleType("sqlalchemy.dialects.postgresql")
    sa_pg.insert = MagicMock()
    sys.modules["sqlalchemy"] = sa_stub
    sys.modules["sqlalchemy.orm"] = sa_orm
    sys.modules["sqlalchemy.dialects"] = sa_dialects
    sys.modules["sqlalchemy.dialects.postgresql"] = sa_pg

if "app.db.models" not in sys.modules:
    app_mod = types.ModuleType("app")
    app_core = types.ModuleType("app.core")
    app_cfg = types.ModuleType("app.core.config")
    app_cfg.settings = types.SimpleNamespace(
        database_url_sync="postgresql+psycopg2://localhost/test",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="test",
        s3_secret_key="test",
        s3_bucket_raw_docs="test",
        effective_data_gov_api_key="test",
    )
    app_db = types.ModuleType("app.db")
    app_models = types.ModuleType("app.db.models")
    for cls_name in ("Source", "RawDocument", "Department", "Tender", "DocumentVersion", "Project", "OfficialDirectory", "GeoRegion", "OgdRecord"):
        setattr(app_models, cls_name, type(cls_name, (), {}))
    sys.modules["app"] = app_mod
    sys.modules["app.core"] = app_core
    sys.modules["app.core.config"] = app_cfg
    sys.modules["app.db"] = app_db
    sys.modules["app.db.models"] = app_models

from services.connectors.http_client import PoliteHttpClient
from services.connectors.wave3.cppp_connector import parse_cppp_listing_html
from services.connectors.wave3.official_directory_connector import (
    parse_official_directory_csv,
    parse_official_directory_html,
)
from services.connectors.wave3.projects_connector import (
    parse_projects_csv,
    parse_projects_json,
    parse_worldbank_india_projects_json,
)
from services.doc_intel.pdf_extractor import extract_pdf_bytes
from services.doc_intel.tender_parser import (
    detect_corrigendum,
    extract_tender_fields,
    parse_indian_currency_inr,
    parse_indian_date,
)


def _build_minimal_pdf(text_lines: list[str]) -> bytes:
    """Create a valid minimal single-page PDF with native text for testing."""
    escaped = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in text_lines]
    stream_cmds = ["BT", "/F1 11 Tf", "50 750 Td", "15 TL"]
    for i, ln in enumerate(escaped):
        stream_cmds.append(f"({ln}) Tj" if i == 0 else f"T* ({ln}) Tj")
    stream_cmds.append("ET")
    stream_bytes = "\n".join(stream_cmds).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1") + stream_bytes + b"\nendstream\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(out)


class TestDocumentIntelligence(unittest.TestCase):
    def test_parse_indian_currency_units(self) -> None:
        self.assertEqual(parse_indian_currency_inr("₹ 14.85 Crore"), Decimal("148500000.00"))
        self.assertEqual(parse_indian_currency_inr("Rs. 50 Lakh"), Decimal("5000000.00"))
        self.assertEqual(parse_indian_currency_inr("INR 2,50,000"), Decimal("250000.00"))
        self.assertEqual(parse_indian_currency_inr("12.5 Lacs"), Decimal("1250000.00"))
        self.assertIsNone(parse_indian_currency_inr("NA"))

    def test_parse_indian_dates(self) -> None:
        dt1 = parse_indian_date("28-Dec-2026 05:00 PM")
        self.assertIsNotNone(dt1)
        assert dt1 is not None
        self.assertEqual((dt1.year, dt1.month, dt1.day, dt1.hour), (2026, 12, 28, 17))

        dt2 = parse_indian_date("15/01/2027 10:30")
        self.assertIsNotNone(dt2)
        assert dt2 is not None
        self.assertEqual((dt2.year, dt2.month, dt2.day, dt2.hour, dt2.minute), (2027, 1, 15, 10, 30))

    def test_detect_corrigendum(self) -> None:
        is_c, ver, parent = detect_corrigendum(
            "Corrigendum-2 for NH-91 Road Strengthening",
            "Original Tender Ref No: UPPWD/2026/NH-91/NIT-01",
        )
        self.assertTrue(is_c)
        self.assertEqual(ver, 3)
        self.assertEqual(parent, "UPPWD/2026/NH-91/NIT-01")

        is_c2, ver2, _ = detect_corrigendum("Notice Inviting Tender for Solar Microgrid")
        self.assertFalse(is_c2)
        self.assertEqual(ver2, 1)

    def test_pdf_extraction_and_tender_field_parsing_with_pii_scrub(self) -> None:
        pdf_bytes = _build_minimal_pdf(
            [
                "Corrigendum-1: Four-laning of Aligarh-Bulandshahr Corridor",
                "Tender Ref No: UPPWD/2026/NH-91/CORR-01",
                "Original Tender Ref No: UPPWD/2026/NH-91/NIT-01",
                "Department: Public Works Department, Uttar Pradesh",
                "Estimated Cost: Rs. 14.85 Crore",
                "EMD Amount: Rs. 29.70 Lakh",
                "Bid Opening Date: 01-Dec-2026 10:00 AM",
                "Bid Submission Closing Date: 28-Dec-2026 05:00 PM",
                "Contact Nodal Officer: +91 9876543210 or personal.id@gmail.com or ce.uppwd@nic.in",
            ]
        )
        pdf_doc = extract_pdf_bytes(pdf_bytes, enable_ocr_fallback=False)
        self.assertEqual(pdf_doc.page_count, 1)
        self.assertFalse(pdf_doc.is_scanned)
        self.assertGreaterEqual(pdf_doc.total_pii_redactions, 2)
        self.assertNotIn("9876543210", pdf_doc.full_text)
        self.assertNotIn("personal.id@gmail.com", pdf_doc.full_text)
        self.assertIn("ce.uppwd@nic.in", pdf_doc.full_text)

        tender = extract_tender_fields(
            text=pdf_doc.full_text,
            source_code="cppp_central_tenders_feed",
            source_url="https://eprocure.gov.in/cppp/sample.pdf",
            raw_doc_sha256=pdf_doc.sha256_hash,
            state="Uttar Pradesh",
            district="Aligarh",
        )
        self.assertEqual(tender.official_ref_no, "UPPWD/2026/NH-91/CORR-01")
        self.assertEqual(tender.estimated_value_inr, Decimal("148500000.00"))
        self.assertEqual(tender.emd_amount_inr, Decimal("2970000.00"))
        self.assertTrue(tender.is_corrigendum)
        self.assertEqual(tender.version_num, 2)
        self.assertEqual(tender.parent_ref_no, "UPPWD/2026/NH-91/NIT-01")


class TestWave3Connectors(unittest.TestCase):
    def test_captcha_detection(self) -> None:
        self.assertTrue(PoliteHttpClient.looks_like_captcha("<html><div class='g-recaptcha'></div></html>"))
        self.assertTrue(PoliteHttpClient.looks_like_captcha("Please enter captcha code shown below"))
        self.assertFalse(PoliteHttpClient.looks_like_captcha("<html><table><tr><td>Active Tenders</td></tr></table></html>"))

    def test_parse_cppp_listing_html(self) -> None:
        html = """
        <html><body>
          <table>
            <tr>
              <th>Sl.No</th>
              <th>Title and Ref.No./Tender ID</th>
              <th>Organisation Chain</th>
              <th>e-Published Date</th>
              <th>Closing Date</th>
              <th>Tender Value</th>
            </tr>
            <tr>
              <td>1</td>
              <td><a href="/cppp/tenders/123">Construction of Smart Classroom Block [2026_CPWD_881234_1]</a></td>
              <td>Central Public Works Department</td>
              <td>10-Dec-2026 09:00 AM</td>
              <td>29-Dec-2026 03:00 PM</td>
              <td>₹ 4.50 Crore</td>
            </tr>
            <tr>
              <td>2</td>
              <td><a href="/cppp/corr/456">Corrigendum-1: Extension for Bridge Works [2026_NHAI_991122_2]</a></td>
              <td>National Highways Authority of India</td>
              <td>12-Dec-2026 11:00 AM</td>
              <td>05-Jan-2027 05:00 PM</td>
              <td>Rs. 85 Lakh</td>
            </tr>
          </table>
        </body></html>
        """
        rows = parse_cppp_listing_html(html)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["official_ref_no"], "2026_CPWD_881234_1")
        self.assertEqual(rows[0]["estimated_value_inr"], Decimal("45000000.00"))
        self.assertFalse(rows[0]["is_corrigendum"])

        self.assertEqual(rows[1]["official_ref_no"], "2026_NHAI_991122_2")
        self.assertTrue(rows[1]["is_corrigendum"])
        self.assertEqual(rows[1]["status"], "EXTENDED")
        self.assertEqual(rows[1]["estimated_value_inr"], Decimal("8500000.00"))

    def test_parse_official_directory_enforces_dpdp(self) -> None:
        html = """
        <table>
          <tr><th>Ministry</th><th>Designation</th><th>Name</th><th>Email</th><th>Sanctioned Strength</th><th>Filled Strength</th></tr>
          <tr>
            <td>Ministry of Road Transport and Highways</td>
            <td>Chief Engineer (NH)</td>
            <td>R. K. Sharma (+91 9811223344)</td>
            <td>ce.nh@gov.in</td>
            <td>120</td>
            <td>98</td>
          </tr>
          <tr>
            <td>Public Works Department</td>
            <td>Executive Engineer</td>
            <td>A. Verma</td>
            <td>personal.verma@gmail.com</td>
            <td>50</td>
            <td>45</td>
          </tr>
        </table>
        """
        rows = parse_official_directory_html(html, as_of=date(2026, 12, 15))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["office_email"], "ce.nh@gov.in")
        self.assertNotIn("9811223344", rows[0]["officer_name"])
        self.assertEqual(rows[0]["sanctioned_strength"], 120)
        # Personal Gmail must be rejected/stripped
        self.assertIsNone(rows[1]["office_email"])

    def test_parse_official_directory_csv(self) -> None:
        csv_text = (
            "department,designation,officer_name,office_email,jurisdiction,sanctioned_strength,filled_strength\n"
            "UP PWD,Superintending Engineer,S. Kumar,se.aligarh@nic.in,Uttar Pradesh,40,34\n"
        )
        rows = parse_official_directory_csv(csv_text, as_of=date(2026, 12, 15))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["office_email"], "se.aligarh@nic.in")
        self.assertEqual(rows[0]["filled_strength"], 34)

    def test_parse_projects_csv_and_json(self) -> None:
        csv_text = (
            "project_code,project_name,sector,state_name,city_name,cost_in_crore,project_status\n"
            "SCM-UP-001,Aligarh Smart Drainage Upgrade,Urban Infrastructure,Uttar Pradesh,Aligarh,42.5,IN_PROGRESS\n"
        )
        csv_rows = parse_projects_csv(csv_text)
        self.assertEqual(len(csv_rows), 1)
        self.assertEqual(csv_rows[0]["official_project_code"], "SCM-UP-001")
        self.assertEqual(csv_rows[0]["sanctioned_budget_inr"], Decimal("425000000.00"))

        json_text = '{"projects":[{"name":"PMGSY Rural Road Package IV","state":"Bihar","district":"Patna","budget":"Rs. 75 Lakh"}]}'
        json_rows = parse_projects_json(json_text)
        self.assertEqual(len(json_rows), 1)
        self.assertEqual(json_rows[0]["sanctioned_budget_inr"], Decimal("7500000.00"))
        self.assertTrue(json_rows[0]["official_project_code"].startswith("PROJ-"))

    def test_parse_worldbank_projects_infers_indian_states(self) -> None:
        wb_payload = {
            "projects": {
                "P507508": {
                    "id": "P507508",
                    "project_name": "Amaravati Integrated Urban Development Program",
                    "totalcommamt": "800,000,000",
                    "status": "Active",
                },
                "P178581": {
                    "id": "P178581",
                    "project_name": "Assam Resilient Rural Bridges Program",
                    "impagency": "Public Works Roads Department, Government of Assam",
                    "totalcommamt": "452,000,000",
                    "status": "Active",
                },
                "P179935": {
                    "id": "P179935",
                    "project_name": "Enhancing Landscape and Ecosystem Management (ELEMENT) Project",
                    "impagency": "Government of Tripura, Government of Nagaland",
                    "totalcommamt": "225,000,000",
                    "status": "Active",
                },
                "P181032": {
                    "id": "P181032",
                    "project_name": "First Low-Carbon Energy Programmatic Development Policy Loan",
                    "impagency": "Ministry of New and Renewable Energy",
                    "totalcommamt": "1,500,000,000",
                    "status": "Active",
                },
            }
        }
        rows = parse_worldbank_india_projects_json(wb_payload)
        by_code = {r["official_project_code"]: r for r in rows}
        self.assertEqual(by_code["WB-IN-P507508"]["state"], "Andhra Pradesh")
        self.assertEqual(by_code["WB-IN-P178581"]["state"], "Assam")
        self.assertEqual(by_code["WB-IN-P179935"]["state"], "India")
        self.assertEqual(by_code["WB-IN-P181032"]["state"], "India")


if __name__ == "__main__":
    unittest.main()
