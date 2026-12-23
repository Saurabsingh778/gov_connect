"""Comprehensive unit & integration tests for GovConnect Phase 10.2:
Contractor Award & Debarment Intelligence ("Follow the Contractor").
"""

from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("GOVCONNECT_OFFLINE_TRANSLATE", "1")

REPO_ROOT = Path(__file__).resolve().parents[2]
API_DIR = REPO_ROOT / "apps" / "api"
for p in (str(REPO_ROOT), str(API_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402

from app.db.models import ContractAward, Contractor, DebarmentOrder  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from services.connectors.provenance import (  # noqa: E402
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    allow_sample_data,
    classify_signal_provenance,
)
from services.intelligence.rag_qa import synthesize_grounded_answer  # noqa: E402
from services.intelligence.watchlist_engine import (  # noqa: E402
    match_record_to_filter,
    signal_to_watchlist_record,
)
from services.scrapers.contractors import (  # noqa: E402
    _fallback_cppp_aoc_items,
    _fallback_debarment_items,
    classify_debarment_reason,
    clean_canonical_name,
    compute_agency_concentration,
    compute_contractor_risk,
    detect_entity_type,
    normalize_contractor_name,
    parse_cppp_aoc_html_items,
    parse_debarment_html_items,
    parse_indian_date_str,
)
from services.scrapers.engine import enrich_and_scrub_signal  # noqa: E402
from services.scrapers.portals import SCRAPER_REGISTRY  # noqa: E402

SAMPLE_CPPP_AOC_HTML = """<html><body>
  <table>
    <tr>
      <th>Tender Title</th><th>Org Chain</th><th>Awarded To</th><th>Award Value</th><th>Bidders</th><th>Award Date</th>
    </tr>
    <tr>
      <td><a href="/cppp/aoc/101">NHAI/2026/UP/NH19-PKG4 Four-Laning of NH-19 Corridor in Uttar Pradesh</a></td>
      <td>National Highways Authority of India (NHAI)</td>
      <td>M/s. Vindhya Highways Infra Pvt. Ltd. (U45201DL2014PTC268412)</td>
      <td>Rs. 684.50 Crore</td>
      <td>1</td>
      <td>12-11-2026</td>
    </tr>
    <tr>
      <td><a href="/cppp/aoc/102">RVNL/2026/MH/ELECT-09 Signalling &amp; Kavach Electrification in Maharashtra</a></td>
      <td>Ministry of Railways</td>
      <td>Deccan Rail Systems Limited</td>
      <td>₹412.25 Cr</td>
      <td>4</td>
      <td>28/11/2026</td>
    </tr>
  </table>
</body></html>""".encode("utf-8")

SAMPLE_DEBARMENT_HTML = """<html><body>
  <table>
    <tr><th>Order Ref</th><th>Name of Firm</th><th>Reason</th><th>Start Date</th><th>End Date</th></tr>
    <tr>
      <td><a href="/debarred/order-41.pdf">NHAI/DEB/2026/041</a></td>
      <td>M/s Vindhya Highways Infra Private Limited</td>
      <td>Substandard concrete and bridge pier structural failure in Uttar Pradesh; contact 9876543210 or fraud@gmail.com PAN ABCDE1234F</td>
      <td>15-10-2026</td>
      <td>15-10-2028</td>
    </tr>
    <tr>
      <td><a href="/debarred/order-12.pdf">IR/VIG/BAN/2022/118</a></td>
      <td>Deccan Rail Systems Ltd.</td>
      <td>Poor performance and delayed commissioning in Maharashtra</td>
      <td>10-05-2022</td>
      <td>10-05-2024</td>
    </tr>
    <tr>
      <td>GEM/SUSP/2026/9001</td>
      <td>Apex Eastern Logistics LLP</td>
      <td>Forged OEM certificate submitted; banned for 3 years</td>
      <td>01-09-2026</td>
      <td>-</td>
    </tr>
  </table>
</body></html>""".encode("utf-8")


class TestPhase102Contractors(unittest.TestCase):
    def test_registry_includes_phase_10_2_scrapers(self) -> None:
        self.assertIn("cppp_award_of_contract", SCRAPER_REGISTRY)
        self.assertIn("debarment_watchlists", SCRAPER_REGISTRY)
        self.assertEqual(SCRAPER_REGISTRY["cppp_award_of_contract"].signal_type, "CONTRACT_AWARD")
        self.assertEqual(SCRAPER_REGISTRY["debarment_watchlists"].signal_type, "DEBARMENT_ORDER")
        self.assertGreaterEqual(len(SCRAPER_REGISTRY), 11)

    def test_contractor_name_normalization_and_entity_resolution(self) -> None:
        n1 = normalize_contractor_name("M/s. Vindhya Highways Infra Pvt. Ltd.")
        n2 = normalize_contractor_name("VINDHYA HIGHWAYS INFRA PRIVATE LIMITED")
        n3 = normalize_contractor_name("Messrs Vindhya Highways Infra Ltd")
        self.assertEqual(n1, n2)
        self.assertEqual(n2, n3)
        self.assertEqual(n1, "vindhya highways infra")

        self.assertEqual(normalize_contractor_name("Larsen & Toubro Limited"), "larsen and toubro")
        self.assertEqual(clean_canonical_name("M/s. Apex Builders Pvt. Ltd."), "Apex Builders Pvt. Ltd.")
        self.assertEqual(detect_entity_type("Apex Builders Pvt. Ltd."), "PRIVATE_LTD")
        self.assertEqual(detect_entity_type("Deccan Rail Systems Limited"), "PUBLIC_LTD")
        self.assertEqual(detect_entity_type("Apex Logistics LLP"), "LLP")
        self.assertEqual(detect_entity_type("IRCON International Ltd."), "PSU")
        self.assertEqual(detect_entity_type("Alpha-Beta Joint Venture JV"), "JV_CONSORTIUM")

    def test_indian_date_parser_formats(self) -> None:
        self.assertEqual(parse_indian_date_str("15-10-2026"), date(2026, 10, 15))
        self.assertEqual(parse_indian_date_str("28/11/2026"), date(2026, 11, 28))
        self.assertEqual(parse_indian_date_str("2026-12-22"), date(2026, 12, 22))
        self.assertEqual(parse_indian_date_str("04 Dec 2026"), date(2026, 12, 4))
        self.assertIsNone(parse_indian_date_str("Not a date"))
        self.assertIsNone(parse_indian_date_str(None))

    def test_debarment_reason_and_severity_classification(self) -> None:
        self.assertEqual(classify_debarment_reason("CCI cartel and bid-rigging order"), ("BID_RIGGING", "CRITICAL"))
        self.assertEqual(classify_debarment_reason("Submitted forged bank guarantee"), ("FORGERY_FRAUD", "CRITICAL"))
        self.assertEqual(classify_debarment_reason("CBI vigilance bribery case"), ("CORRUPTION", "CRITICAL"))
        self.assertEqual(classify_debarment_reason("Bridge collapse structural failure"), ("SAFETY_VIOLATION", "CRITICAL"))
        self.assertEqual(classify_debarment_reason("Abandoned site non-execution default"), ("NON_EXECUTION", "HIGH"))
        self.assertEqual(classify_debarment_reason("Unsatisfactory poor performance"), ("POOR_PERFORMANCE", "HIGH"))
        self.assertEqual(classify_debarment_reason("Administrative review notice"), ("OTHER", "MEDIUM"))

    def test_cppp_aoc_html_parser_extracts_awards_bidders_and_values(self) -> None:
        items = parse_cppp_aoc_html_items(SAMPLE_CPPP_AOC_HTML, "https://eprocure.gov.in")
        self.assertEqual(len(items), 2)

        first = enrich_and_scrub_signal(items[0])
        self.assertEqual(first.signal_type, "CONTRACT_AWARD")
        self.assertEqual(first.severity_or_tag, "RED_FLAG_AWARD")
        self.assertEqual(first.state, "Uttar Pradesh")
        self.assertEqual(first.amount_inr, Decimal("6845000000.00"))
        self.assertEqual(first.metadata["bidder_count"], 1)
        self.assertEqual(first.metadata["tender_ref_no"], "NHAI/2026/UP/NH19-PKG4")
        self.assertEqual(first.metadata["registration_id"], "U45201DL2014PTC268412")
        self.assertEqual(first.metadata["data_provenance"], PROVENANCE_OFFICIAL)

        second = enrich_and_scrub_signal(items[1])
        self.assertEqual(second.severity_or_tag, "CONTRACT_AWARD")
        self.assertEqual(second.state, "Maharashtra")
        self.assertEqual(second.amount_inr, Decimal("4122500000.00"))
        self.assertEqual(second.metadata["bidder_count"], 4)

    def test_cppp_aoc_html_parser_deduplicates_duplicate_rows(self) -> None:
        dup_html = SAMPLE_CPPP_AOC_HTML.replace(
            b"</table>",
            """<tr>
              <td><a href="/cppp/aoc/102">RVNL/2026/MH/ELECT-09 Signalling &amp; Kavach Electrification in Maharashtra</a></td>
              <td>Ministry of Railways</td>
              <td>Deccan Rail Systems Limited</td>
              <td>₹412.25 Cr</td>
              <td>4</td>
              <td>28/11/2026</td>
            </tr></table>""".encode("utf-8"),
        )
        items = parse_cppp_aoc_html_items(dup_html, "https://eprocure.gov.in")
        self.assertEqual(len(items), 2)

    def test_debarment_html_parser_active_and_expired_orders(self) -> None:
        items = parse_debarment_html_items(
            SAMPLE_DEBARMENT_HTML,
            "https://nhai.gov.in",
            as_of_date=date(2026, 12, 22),
        )
        self.assertEqual(len(items), 3)

        active_nhai = items[0]
        self.assertEqual(active_nhai.signal_type, "DEBARMENT_ORDER")
        self.assertEqual(active_nhai.severity_or_tag, "DEBARMENT_RED_FLAG")
        self.assertTrue(active_nhai.metadata["is_active"])
        self.assertEqual(active_nhai.metadata["reason_category"], "SAFETY_VIOLATION")
        self.assertEqual(active_nhai.metadata["severity"], "CRITICAL")
        self.assertEqual(active_nhai.metadata["debarment_end_date"], "2028-10-15")

        expired_ir = items[1]
        self.assertEqual(expired_ir.severity_or_tag, "DEBARMENT_EXPIRED")
        self.assertFalse(expired_ir.metadata["is_active"])
        self.assertEqual(expired_ir.metadata["reason_category"], "POOR_PERFORMANCE")

        duration_gem = items[2]
        self.assertTrue(duration_gem.metadata["is_active"])
        self.assertEqual(duration_gem.metadata["reason_category"], "FORGERY_FRAUD")
        self.assertEqual(duration_gem.metadata["debarment_end_date"], "2029-09-01")

    def test_dpdp_pii_scrubbing_on_contractor_and_debarment_signals(self) -> None:
        items = parse_debarment_html_items(
            SAMPLE_DEBARMENT_HTML,
            "https://nhai.gov.in",
            as_of_date=date(2026, 12, 22),
        )
        scrubbed = enrich_and_scrub_signal(items[0])
        combined = f"{scrubbed.title} {scrubbed.summary or ''}"
        self.assertNotIn("9876543210", combined)
        self.assertNotIn("fraud@gmail.com", combined)
        self.assertNotIn("ABCDE1234F", combined)

    def test_risk_scoring_clean_contractor_is_low(self) -> None:
        score, level, flags = compute_contractor_risk()
        self.assertEqual(score, 0.0)
        self.assertEqual(level, "LOW")
        self.assertEqual(flags, [])

    def test_risk_scoring_active_debarment_and_awarded_while_debarred_critical(self) -> None:
        score, level, flags = compute_contractor_risk(
            active_debarments=1,
            awarded_while_debarred=True,
            single_bid_ratio=1.0,
            cag_audit_links=1,
        )
        self.assertLessEqual(score, 100.0)
        self.assertGreaterEqual(score, 80.0)
        self.assertEqual(level, "CRITICAL")
        self.assertIn("ACTIVE_DEBARMENT", flags)
        self.assertIn("AWARDED_WHILE_DEBARRED", flags)
        self.assertIn("SINGLE_BIDDER_PATTERN", flags)
        self.assertIn("CAG_AUDIT_LINKED", flags)

    def test_risk_scoring_historical_single_bid_cag_and_concentration(self) -> None:
        score, level, flags = compute_contractor_risk(
            historical_debarments=1,
            single_bid_ratio=0.5,
            max_agency_share_pct=55.0,
        )
        self.assertEqual(score, 45.0)
        self.assertEqual(level, "HIGH")
        self.assertEqual(
            flags,
            ["HISTORICAL_DEBARMENT", "SINGLE_BIDDER_PATTERN", "REPEAT_WINNER_CONCENTRATION"],
        )

    def test_agency_concentration_monopoly_hhi_and_balanced_market(self) -> None:
        awards = [
            # NHAI: 100% monopoly to single firm, 2 single-bid awards, debarred
            {
                "ministry_or_agency": "NHAI",
                "contractor_id": "c1",
                "contractor_name": "Vindhya Highways",
                "award_value_inr": Decimal("500"),
                "bidder_count": 1,
                "is_debarred": True,
            },
            {
                "ministry_or_agency": "NHAI",
                "contractor_id": "c1",
                "contractor_name": "Vindhya Highways",
                "award_value_inr": Decimal("500"),
                "bidder_count": 1,
                "is_debarred": True,
            },
            # Railways: 4 equal firms -> HHI = 4 * 25^2 = 2500
            *[
                {
                    "ministry_or_agency": "Ministry of Railways",
                    "contractor_id": f"r{i}",
                    "contractor_name": f"Rail Firm {i}",
                    "award_value_inr": Decimal("100"),
                    "bidder_count": 4,
                    "is_debarred": False,
                }
                for i in range(4)
            ],
        ]
        res = compute_agency_concentration(awards, min_awards=1)
        self.assertEqual(len(res), 2)
        nhai = res[0]
        self.assertEqual(nhai["ministry_or_agency"], "NHAI")
        self.assertEqual(nhai["hhi_score"], 10000.0)
        self.assertEqual(nhai["top_contractor_share_pct"], 100.0)
        self.assertEqual(nhai["repeat_winners_count"], 1)
        self.assertEqual(nhai["single_bidder_awards"], 2)
        self.assertEqual(nhai["debarred_contractor_awards"], 2)
        self.assertEqual(nhai["concentration_risk"], "HIGH")

        rail = res[1]
        self.assertEqual(rail["ministry_or_agency"], "Ministry of Railways")
        self.assertEqual(rail["hhi_score"], 2500.0)
        self.assertEqual(rail["top_contractor_share_pct"], 25.0)
        self.assertEqual(rail["repeat_winners_count"], 0)

    def test_agency_concentration_min_awards_filter_and_zero_value_fallback(self) -> None:
        awards = [
            {
                "ministry_or_agency": "Agency A",
                "contractor_id": "c1",
                "contractor_name": "Firm 1",
                "award_value_inr": None,
                "bidder_count": 2,
                "is_debarred": False,
            },
            {
                "ministry_or_agency": "Agency B",
                "contractor_id": "c1",
                "contractor_name": "Firm 1",
                "award_value_inr": None,
                "bidder_count": 2,
                "is_debarred": False,
            },
            {
                "ministry_or_agency": "Agency B",
                "contractor_id": "c2",
                "contractor_name": "Firm 2",
                "award_value_inr": None,
                "bidder_count": 3,
                "is_debarred": False,
            },
        ]
        res = compute_agency_concentration(awards, min_awards=2)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["ministry_or_agency"], "Agency B")
        self.assertEqual(res[0]["hhi_score"], 5000.0)

    def test_fallbacks_are_strictly_tagged_sample_with_no_timestamp(self) -> None:
        for gen in (_fallback_cppp_aoc_items, _fallback_debarment_items):
            items = gen()
            self.assertGreater(len(items), 0)
            for it in items:
                self.assertIsNone(it.published_at)
                self.assertEqual(classify_signal_provenance(it.metadata, external_id=it.external_id), PROVENANCE_SAMPLE)

    def test_production_sample_guard_blocks_contractor_fallback_ingestion(self) -> None:
        with patch.dict(os.environ, {"APP_ENV": "production", "ALLOW_SAMPLE_DATA": ""}):
            self.assertFalse(allow_sample_data())
            self.assertFalse(allow_sample_data(explicit=True))

    def test_watchlist_engine_matches_debarment_red_flags_and_contractor_filters(self) -> None:
        deb_sig = {
            "title": "Debarment Order (NHAI): Vindhya Highways Infrastructure Pvt. Ltd. — Safety Violation",
            "summary": "Debarred for 2 years in Uttar Pradesh",
            "external_id": "NHAI/DEB/2026/041",
            "scraper_code": "debarment_watchlists",
            "signal_type": "DEBARMENT_ORDER",
            "ministry_or_agency": "National Highways Authority of India (NHAI)",
            "state": "Uttar Pradesh",
            "severity_or_tag": "DEBARMENT_RED_FLAG",
            "raw_metadata_json": {
                "contractor_name": "Vindhya Highways Infrastructure Pvt. Ltd.",
                "is_active": True,
            },
        }
        rec = signal_to_watchlist_record(deb_sig)
        ok, reason = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"debarred_only": True, "contractor_name": "Vindhya Highways", "state": "Uttar Pradesh"},
        )
        self.assertTrue(ok)
        self.assertIn("DebarmentRedFlag", reason)
        self.assertIn("Contractor=Vindhya Highways", reason)

        ok_mismatch, _ = match_record_to_filter(rec, "SCRAPED_SIGNAL", {"contractor_name": "Nonexistent Firm"})
        self.assertFalse(ok_mismatch)

    def test_rag_qa_synthesizes_contractor_award_and_debarment_citations(self) -> None:
        hits = [
            {
                "entity_type": "DEBARMENT_ORDER",
                "entity_id": "00000000-0000-0000-0000-000000000101",
                "title": "Debarment Order (NHAI/DEB/2026/041): Vindhya Highways — SAFETY_VIOLATION",
                "hybrid_score": 0.91,
                "metadata": {
                    "ref_no": "NHAI/DEB/2026/041",
                    "state": "Uttar Pradesh",
                    "status": "ACTIVE_DEBARMENT",
                    "data_provenance": "OFFICIAL",
                },
            },
            {
                "entity_type": "CONTRACT_AWARD",
                "entity_id": "00000000-0000-0000-0000-000000000102",
                "title": "Contract Award (AOC-01): NH-19 Corridor — Vindhya Highways",
                "hybrid_score": 0.84,
                "metadata": {
                    "ref_no": "AOC-01",
                    "state": "Uttar Pradesh",
                    "value_inr": "6840000000.00",
                    "status": "AWARDED",
                },
            },
            {
                "entity_type": "CONTRACTOR",
                "entity_id": "00000000-0000-0000-0000-000000000103",
                "title": "Contractor: Vindhya Highways Infrastructure Pvt. Ltd. (CRITICAL Risk)",
                "hybrid_score": 0.79,
                "metadata": {
                    "state": "Uttar Pradesh",
                    "status": "DEBARRED",
                    "value_inr": "10130000000.00",
                },
            },
        ]
        res = synthesize_grounded_answer("Which NHAI highway contractors are currently debarred?", hits)
        self.assertTrue(res["grounded"])
        self.assertIn("1 contractor debarment order", res["answer"])
        self.assertIn("1 contract award", res["answer"])
        self.assertIn("1 contractor profile", res["answer"])
        self.assertIn("[1]", res["answer"])
        self.assertIn("[2]", res["answer"])
        self.assertIn("[3]", res["answer"])
        self.assertEqual(len(res["citations"]), 3)

    def test_orm_models_and_alembic_migration_0009_chain(self) -> None:
        self.assertEqual(Contractor.__tablename__, "contractors")
        self.assertEqual(ContractAward.__tablename__, "contract_awards")
        self.assertEqual(DebarmentOrder.__tablename__, "debarment_orders")
        for col in ("contractor_id", "canonical_name", "normalized_name", "risk_score", "risk_level", "is_debarred"):
            self.assertIn(col, Contractor.__table__.columns)

        mig_path = REPO_ROOT / "apps" / "api" / "migrations" / "versions" / "0009_phase10_contractors.py"
        self.assertTrue(mig_path.exists())
        spec = importlib.util.spec_from_file_location("mig_0009", mig_path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.revision, "0009_phase10_contractors")
        self.assertEqual(mod.down_revision, "0008_phase9_live_scrapers")
        self.assertTrue(callable(mod.upgrade))
        self.assertTrue(callable(mod.downgrade))

    def test_fastapi_contractor_routes_registered_in_openapi(self) -> None:
        schema = app.openapi()
        paths = schema.get("paths", {})
        expected_paths = (
            "/api/v1/contractors/overview",
            "/api/v1/contractors",
            "/api/v1/contractors/concentration",
            "/api/v1/contractors/debarments",
            "/api/v1/contractors/{contractor_id}",
            "/api/v1/exports/contractors",
        )
        for p in expected_paths:
            self.assertIn(p, paths, f"Missing expected OpenAPI route: {p}")

    def test_export_contractors_rejects_forged_api_key_with_401(self) -> None:
        fake_result = MagicMock()
        fake_result.scalar_one_or_none.return_value = None
        fake_db = AsyncMock()
        fake_db.execute.return_value = fake_result

        async def _override_db():
            yield fake_db

        app.dependency_overrides[get_db] = _override_db
        try:
            client = TestClient(app)
            resp = client.get(
                "/api/v1/exports/contractors?format=csv",
                headers={"X-API-Key": "gc_live_forged_invalid_key_123456"},
            )
            self.assertEqual(resp.status_code, 401)
        finally:
            app.dependency_overrides.pop(get_db, None)


    def test_registry_uses_verified_live_epublish_urls_and_gem_headers(self) -> None:
        self.assertIn(
            "epublish/app?page=ResultOfTenders",
            SCRAPER_REGISTRY["cppp_award_of_contract"].portal_url,
        )
        self.assertIn(
            "epublish/app?page=FrontEndDebarmentList",
            SCRAPER_REGISTRY["debarment_watchlists"].portal_url,
        )
        gem_html = """<html><body><table>
          <tr><th>S.No</th><th>Seller Name</th><th>Action Reason</th><th>Start Date</th><th>End Date</th></tr>
          <tr><td>1</td><td>Delta MedTech Supplies Pvt. Ltd.</td><td>Non-compliance and forged document</td><td>01-10-2026</td><td>01-10-2028</td></tr>
        </table></body></html>""".encode("utf-8")
        items = parse_debarment_html_items(
            gem_html,
            "https://gem.gov.in",
            authority_hint="Government e-Marketplace (GeM)",
            as_of_date=date(2026, 12, 22),
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].metadata["contractor_name"], "Delta MedTech Supplies Pvt. Ltd.")
        self.assertEqual(items[0].metadata["reason_category"], "FORGERY_FRAUD")
        self.assertTrue(items[0].metadata["is_active"])


    def test_parse_gem_defaulter_json_deduplicates_and_extracts_buyer_authority(self) -> None:
        import json
        from services.scrapers.contractors import parse_gem_defaulter_json_items

        overall_payload = json.dumps({
            "draw": 1,
            "iTotalRecords": "15134",
            "iTotalDisplayRecords": "1426",
            "aaData": [
                ["3RD DIMENSION", "8ACK200001680242", "Overall GeM Suspension"],
                ["3RD DIMENSION", "8ACK200001680242", "Overall GeM Suspension"],
            ],
        }).encode("utf-8")
        overall = parse_gem_defaulter_json_items(overall_payload, status_type="Overall_GeMSuspension", max_items=10)
        self.assertEqual(len(overall), 1)
        self.assertEqual(overall[0].external_id, "GEM/SUSP/8ACK200001680242")
        self.assertEqual(overall[0].ministry_or_agency, "Government e-Marketplace (GeM)")
        self.assertEqual(overall[0].metadata["data_provenance"], "OFFICIAL")
        self.assertTrue(overall[0].metadata["is_active"])
        self.assertEqual(overall[0].metadata["registration_id"], "8ACK200001680242")

        buyer_payload = json.dumps({
            "draw": 1,
            "iTotalRecords": "15134",
            "iTotalDisplayRecords": "78",
            "aaData": [
                ["A V VALVES LTD", "46E7190000852251", "Debarred for NUMALIGARH REFINERY Limited"],
                ["ABANI CONSTRUCTION", "7G6R210003068877", "Debarred for Rourkela Steel Plant"],
            ],
        }).encode("utf-8")
        buyer = parse_gem_defaulter_json_items(buyer_payload, status_type="Buyer_Specific_Debarment", max_items=10)
        self.assertEqual(len(buyer), 2)
        self.assertEqual(buyer[0].ministry_or_agency, "NUMALIGARH REFINERY Limited")
        self.assertEqual(buyer[0].metadata["severity"], "CRITICAL")
        self.assertTrue(buyer[0].external_id.startswith("GEM/DEB/46E7190000852251/"))
        self.assertEqual(buyer[1].ministry_or_agency, "Rourkela Steel Plant")

    def test_scrape_debarment_watchlists_live_uses_gem_json_endpoint(self) -> None:
        import json
        from services.scrapers.contractors import scrape_debarment_watchlists_live
        from services.scrapers.engine import FetchResponse

        class MockGemClient:
            def __init__(self) -> None:
                self.calls: list[dict[str, str]] = []

            def post_form(self, url: str, data: dict[str, str], **kwargs) -> FetchResponse:
                self.calls.append({"url": url, **data})
                if data["statustype"] == "Buyer_Specific_Debarment":
                    body = json.dumps({
                        "aaData": [
                            ["A V VALVES LTD", "46E7190000852251", "Debarred for NUMALIGARH REFINERY Limited"],
                        ]
                    }).encode("utf-8")
                else:
                    body = json.dumps({
                        "aaData": [
                            ["3RD DIMENSION", "8ACK200001680242", "Overall GeM Suspension"],
                            ["3RD DIMENSION", "8ACK200001680242", "Overall GeM Suspension"],
                        ]
                    }).encode("utf-8")
                return FetchResponse(url=url, status_code=200, body=body, content_type="application/json", ok=True)

        client = MockGemClient()
        mode, status, items, err = scrape_debarment_watchlists_live(client, max_items=10)
        self.assertEqual(mode, "LIVE_HTTP")
        self.assertEqual(status, 200)
        self.assertIsNone(err)
        self.assertEqual(len(items), 2)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual({it.metadata["gem_status_type"] for it in items}, {"Buyer_Specific_Debarment", "Overall_GeMSuspension"})
        self.assertTrue(all(it.metadata["data_provenance"] == "OFFICIAL" for it in items))


if __name__ == "__main__":
    unittest.main()
