"""Unit tests for GovConnect Phase 8: DPDP-Compliant Public Employee & Workforce Strength Intelligence."""

from __future__ import annotations

import importlib.util
import unittest

from services.connectors.sdk import registry
from services.connectors.wave5.money_flow_connector import FISCAL_YEAR_HEADLINES
from services.connectors.wave6.workforce_connector import (
    CENTRAL_ESTABLISHMENT_BASELINE,
    STATE_ESTABLISHMENT_BASELINE,
    WORKFORCE_FISCAL_YEARS,
    PublicWorkforceConnector,
    build_official_workforce_dataset,
    is_dpdp_safe_official_email,
    sanitize_dpdp_record,
)
from services.doc_intel.pii_scrubber import scrub_text


class TestPhase8PublicWorkforce(unittest.TestCase):
    def test_wave6_connector_is_registered_in_sdk(self) -> None:
        entry = registry.get("wave6_pru_workforce_intelligence")
        self.assertIsNotNone(entry)
        manifest, cls = entry
        self.assertEqual(manifest.source_code, "wave6_pru_workforce_intelligence")
        self.assertEqual(manifest.entity_kind, "WORKFORCE")
        self.assertIs(cls, PublicWorkforceConnector)

    def test_sanctioned_filled_vacant_arithmetic_and_coverage(self) -> None:
        data = build_official_workforce_dataset()
        strength = data["workforce_strength"]
        expected_rows = (len(CENTRAL_ESTABLISHMENT_BASELINE) + len(STATE_ESTABLISHMENT_BASELINE)) * len(WORKFORCE_FISCAL_YEARS) * 3
        self.assertEqual(len(strength), expected_rows)

        groups = {r["service_group"] for r in strength}
        self.assertEqual(groups, {"GROUP_A", "GROUP_B", "GROUP_C"})

        for r in strength:
            sanc = int(r["sanctioned_strength"])
            filled = int(r["filled_strength"])
            vacant = int(r["vacant_strength"])
            self.assertEqual(sanc, filled + vacant, f"Arithmetic mismatch in {r}")
            self.assertGreater(sanc, 0)
            self.assertGreaterEqual(filled, 0)
            self.assertGreaterEqual(vacant, 0)
            expected_pct = round((vacant / sanc) * 100.0, 2)
            self.assertAlmostEqual(r["vacancy_rate_pct"], expected_pct, places=2)

    def test_pay_pension_outflows_align_with_phase7_revenue_expenditure(self) -> None:
        data = build_official_workforce_dataset()
        outflows = data["pay_pension_outflows"]
        self.assertEqual(len(outflows), len(FISCAL_YEAR_HEADLINES) * 4)

        fy27 = [o for o in outflows if o["fiscal_year"] == "FY2026-27"]
        self.assertEqual(len(fy27), 4)
        total_share = round(sum(o["share_of_rev_exp_pct"] for o in fy27), 2)
        # Combined Union Pay + Civil/Defence/Railway Pensions should be in realistic ~15%–25% of Rev Exp
        self.assertGreater(total_share, 15.0)
        self.assertLess(total_share, 25.0)
        for o in fy27:
            self.assertTrue(o["linked_flow_code"], "Missing Phase 7 linked_flow_code")
            self.assertTrue(o["major_head_code"], "Missing Major Head code")

    def test_strict_dpdp_zero_private_pii_enforcement(self) -> None:
        # 1. Verify sanitizer strips personal email, mobile, Aadhaar, and PAN
        dirty = {
            "officer_name": "Officer Name 9876543210 ABCDE1234F",
            "designation": "Nodal Officer",
            "office_email": "officer.private@gmail.com",
            "office_landline": "+91-9876543210",
            "notes": "Aadhaar 2345 6789 0123",
        }
        cleaned = sanitize_dpdp_record(dirty)
        self.assertIsNone(cleaned["office_email"])
        self.assertIsNone(cleaned["office_landline"])
        self.assertIn("[REDACTED_MOBILE]", cleaned["officer_name"])
        self.assertIn("[REDACTED_PAN]", cleaned["officer_name"])
        self.assertIn("[REDACTED_AADHAAR]", cleaned["notes"])

        # 2. Verify allowed official email check
        self.assertTrue(is_dpdp_safe_official_email("secyexp@nic.in"))
        self.assertTrue(is_dpdp_safe_official_email("secretary@meity.gov.in"))
        self.assertFalse(is_dpdp_safe_official_email("someone@gmail.com"))
        self.assertFalse(is_dpdp_safe_official_email("someone@yahoo.com"))

        # 3. Verify zero PII leaks anywhere in the built dataset
        data = build_official_workforce_dataset()
        for off in data["nodal_officers"]:
            if off.get("office_email"):
                self.assertTrue(is_dpdp_safe_official_email(off["office_email"]))
            for field in ("officer_name", "designation", "office_landline"):
                val = off.get(field)
                if val:
                    self.assertEqual(scrub_text(val).redactions_count, 0, f"PII detected in {field}: {val}")

        for circ in data["posting_circulars"]:
            for field in ("title", "officer_name", "from_designation", "to_designation"):
                val = circ.get(field)
                if val:
                    self.assertEqual(scrub_text(val).redactions_count, 0, f"PII detected in circular {field}: {val}")

    def test_wave6_connector_passes_canary(self) -> None:
        connector = PublicWorkforceConnector()
        result = connector.run()
        self.assertEqual(result["status"], "SUCCESS")
        self.assertGreaterEqual(result["records_normalized"], 400)
        for field, rate in result["canary_fill_rates"].items():
            self.assertGreaterEqual(rate, 0.95, f"Canary failed for {field}")
        self.assertGreaterEqual(result["metadata"]["pay_pension_outflows"], 40)
        self.assertGreaterEqual(result["metadata"]["nodal_officers"], 20)
        self.assertGreaterEqual(result["metadata"]["posting_circulars"], 15)

    def test_phase8_workforce_routes_mounted_when_fastapi_installed(self) -> None:
        if not importlib.util.find_spec("fastapi") or not importlib.util.find_spec("sqlalchemy"):
            self.skipTest("fastapi/sqlalchemy not installed in sandbox")
        from app.main import app

        paths = {getattr(route, "path", None) for route in app.routes} | set(app.openapi().get("paths", {}).keys())
        for expected in (
            "/api/v1/workforce/overview",
            "/api/v1/workforce/strength",
            "/api/v1/workforce/pay-pension",
            "/api/v1/workforce/circulars",
            "/api/v1/workforce/nodal-officers",
            "/api/v1/workforce/compare",
            "/api/v1/exports/workforce",
        ):
            self.assertIn(expected, paths)


if __name__ == "__main__":
    unittest.main()
