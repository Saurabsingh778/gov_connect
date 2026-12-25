"""Phase 10.3 Unit & API Tests: District Drill-Down (PMGSY/MPLADS/eGramSwaraj), PARIVESH Clearances & NHAI 3A/3D Land Gazettes."""

from __future__ import annotations

import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from services.intelligence.rag_qa import synthesize_grounded_answer
from services.intelligence.watchlist_engine import match_record_to_filter, signal_to_watchlist_record
from services.scrapers.districts_clearances import (
    _fallback_district_works_items,
    _fallback_land_gazette_items,
    _fallback_parivesh_items,
    classify_clearance_stage,
    classify_clearance_type,
    classify_gazette_section,
    compute_bottleneck_pipeline,
    compute_clearance_stall_status,
    extract_district_from_text,
    extract_highway_code,
    parse_district_works_html,
    parse_land_gazettes_html,
    parse_parivesh_clearances_html,
)
from services.scrapers.engine import enrich_and_scrub_signal
from services.scrapers.portals import SCRAPER_REGISTRY


class TestPhase103DistrictsAndClearances(unittest.TestCase):
    def test_extract_highway_code_variants(self) -> None:
        self.assertEqual(extract_highway_code("Four-Laning of NH-19 Agra-Aligarh Package"), "NH-19")
        self.assertEqual(extract_highway_code("Widening of NH 44B Nagpur corridor"), "NH-44B")
        self.assertEqual(extract_highway_code("DFCCIL-WDFC Freight Terminal Bharuch"), "DFCCIL-WDFC")
        self.assertIsNone(extract_highway_code("Rural school solar microgrid installation"))

    def test_extract_district_from_text_known_and_regex(self) -> None:
        self.assertEqual(
            extract_district_from_text("PMGSY road in Aligarh, Uttar Pradesh", "Uttar Pradesh"),
            "Aligarh",
        )
        self.assertEqual(
            extract_district_from_text("NH-44 widening across Wardha District, Maharashtra", "Maharashtra"),
            "Wardha",
        )
        self.assertEqual(
            extract_district_from_text("Land acquisition notification for District: Satna", None),
            "Satna",
        )
        self.assertEqual(
            extract_district_from_text("Irrigation canal in Kalahandi District", None),
            "Kalahandi",
        )

    def test_classify_gazette_section_nh_act_and_rfctlarr(self) -> None:
        self.assertEqual(classify_gazette_section("Notification under Section 3A of NH Act"), "NH_ACT_3A")
        self.assertEqual(classify_gazette_section("Declaration u/s 3D vesting highway land"), "NH_ACT_3D")
        self.assertEqual(classify_gazette_section("Compensation award under Section 3G"), "NH_ACT_3G")
        self.assertEqual(classify_gazette_section("RFCTLARR Act Section 11 preliminary notification"), "RFCTLARR_11")
        self.assertEqual(classify_gazette_section("Section 19 declaration under RFCTLARR"), "RFCTLARR_19")
        self.assertEqual(classify_gazette_section("General administrative circular"), "OTHER")

    def test_classify_clearance_type_and_stage(self) -> None:
        self.assertEqual(classify_clearance_type("FP/MH/ROAD/148201/2025", "Forest diversion"), "FC")
        self.assertEqual(classify_clearance_type("IA/GJ/MIS/501882/2026", "CRZ coastal terminal"), "CRZ")
        self.assertEqual(classify_clearance_type("WL/MP/INFRA/1002/2026", "NBWL sanctuary"), "WILDLIFE")
        self.assertEqual(classify_clearance_type("IA/UP/INFRA2/492104/2025", "Highway EC"), "EC")

        self.assertEqual(classify_clearance_stage("Essential Details Sought (EDS) raised"), "EDS_RAISED")
        self.assertEqual(classify_clearance_stage("Stage-I In-Principle Forest Clearance"), "STAGE_1_FC")
        self.assertEqual(classify_clearance_stage("Stage-II Final Forest Clearance"), "STAGE_2_FC")
        self.assertEqual(classify_clearance_stage("EC Granted by MoEFCC"), "EC_GRANTED")
        self.assertEqual(classify_clearance_stage("Deferred for site inspection"), "DEFERRED")
        self.assertEqual(classify_clearance_stage("Rejected and delisted"), "REJECTED")

    def test_compute_clearance_stall_status(self) -> None:
        ref = date(2026, 12, 22)
        # EDS raised > 60 days -> stalled
        stalled, days = compute_clearance_stall_status("EDS_RAISED", date(2026, 8, 1), as_of_date=ref)
        self.assertTrue(stalled)
        self.assertGreater(days or 0, 120)

        # APPLIED > 180 days -> stalled
        stalled2, days2 = compute_clearance_stall_status("APPLIED", date(2026, 4, 1), as_of_date=ref)
        self.assertTrue(stalled2)
        self.assertGreater(days2 or 0, 180)

        # APPLIED fresh (30 days) -> not stalled
        stalled3, days3 = compute_clearance_stall_status("APPLIED", date(2026, 11, 22), as_of_date=ref)
        self.assertFalse(stalled3)
        self.assertEqual(days3, 30)

        # EC_GRANTED -> never stalled, reports turnaround days
        stalled4, days4 = compute_clearance_stall_status("EC_GRANTED", date(2026, 6, 1), date(2026, 9, 1), as_of_date=ref)
        self.assertFalse(stalled4)
        self.assertEqual(days4, 92)

    def test_bottleneck_pipeline_links_clearance_land_tender_project(self) -> None:
        clearances = [
            {
                "proposal_no": "IA/UP/INFRA2/492104/2025",
                "project_name": "Four-Laning of NH-19 Agra-Aligarh Corridor",
                "highway_or_project_code": "NH-19",
                "state": "Uttar Pradesh",
                "district": "Aligarh",
                "stage": "EDS_RAISED",
                "is_stalled": True,
                "stall_days": 245,
                "project_cost_inr": Decimal("6840000000"),
            },
            {
                "proposal_no": "IA/GJ/MIS/501882/2026",
                "project_name": "DFCCIL-WDFC Coastal Terminal Bharuch",
                "highway_or_project_code": "DFCCIL-WDFC",
                "state": "Gujarat",
                "district": "Bharuch",
                "stage": "EC_GRANTED",
                "is_stalled": False,
                "stall_days": 92,
                "project_cost_inr": Decimal("5120000000"),
            },
        ]
        notices = [
            {
                "gazette_ref_no": "S.O. 4812(E)",
                "title": "Section 3A NH-19 land acquisition in Aligarh",
                "section_type": "NH_ACT_3A",
                "highway_or_project_code": "NH-19",
                "state": "Uttar Pradesh",
                "district": "Aligarh",
            },
            {
                "gazette_ref_no": "S.O. 5340(E)",
                "title": "Section 3A NH-31 land acquisition in Patna",
                "section_type": "NH_ACT_3A",
                "highway_or_project_code": "NH-31",
                "state": "Bihar",
                "district": "Patna",
            },
        ]
        tenders = [
            {
                "official_ref_no": "NHAI/2026/UP/NH19-PKG4",
                "title": "Four-Laning of NH-19 Agra-Aligarh Package-IV",
                "state": "Uttar Pradesh",
                "district": "Aligarh",
            }
        ]
        projects = [
            {
                "official_project_code": "PRJ-DFCCIL-WDFC-01",
                "name": "DFCCIL-WDFC Bharuch Logistics Terminal",
                "state": "Gujarat",
                "district": "Bharuch",
                "status": "ACTIVE",
                "sanctioned_budget_inr": Decimal("5120000000"),
            }
        ]

        pipelines = compute_bottleneck_pipeline(clearances, notices, tenders, projects)
        self.assertEqual(len(pipelines), 3)
        # Sorted by severity: CRITICAL (NH-19 stalled clearance) first
        self.assertEqual(pipelines[0]["highway_or_project_code"], "NH-19")
        self.assertEqual(pipelines[0]["bottleneck_stage"], "CLEARANCE_STALLED")
        self.assertEqual(pipelines[0]["severity"], "CRITICAL")
        self.assertEqual(pipelines[0]["linked_tender_count"], 1)
        self.assertTrue(pipelines[0]["has_section_3a"])
        self.assertFalse(pipelines[0]["has_section_3d"])

        # Second: HIGH (NH-31 awaiting Section 3D)
        by_code = {p["highway_or_project_code"]: p for p in pipelines}
        self.assertEqual(by_code["NH-31"]["bottleneck_stage"], "LAND_ACQUISITION_PENDING")
        self.assertEqual(by_code["NH-31"]["severity"], "HIGH")

        # Third: LOW (DFCCIL-WDFC clearance granted & project active)
        self.assertEqual(by_code["DFCCIL-WDFC"]["bottleneck_stage"], "EXECUTION_ACTIVE")
        self.assertEqual(by_code["DFCCIL-WDFC"]["linked_project_count"], 1)

    def test_parse_district_works_html_extracts_pmgsy_and_deduplicates(self) -> None:
        html = """<html><body><table>
          <tr><th>S.No</th><th>State</th><th>District</th><th>Road Name</th><th>Length</th><th>Sanctioned Cost</th><th>Status</th></tr>
          <tr><td>1</td><td>Uttar Pradesh</td><td>Aligarh</td><td>PMGSY-III Upgradation of Iglas-Gonda Rural Link Road</td><td>18.4 km</td><td>₹14.85 Crore</td><td>In Progress</td></tr>
          <tr><td>2</td><td>Uttar Pradesh</td><td>Aligarh</td><td>PMGSY-III Upgradation of Iglas-Gonda Rural Link Road</td><td>18.4 km</td><td>₹14.85 Crore</td><td>In Progress</td></tr>
          <tr><td>3</td><td>Bihar</td><td>Patna</td><td>Construction of Bihta Panchayat Piped Drinking Water Network</td><td>—</td><td>₹2.45 Crore</td><td>Stalled</td></tr>
        </table></body></html>""".encode("utf-8")
        items = parse_district_works_html(html, "https://omms.nic.in", scheme_hint="PMGSY")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].signal_type, "DISTRICT_WORK")
        self.assertEqual(items[0].state, "Uttar Pradesh")
        self.assertEqual(items[0].metadata["district"], "Aligarh")
        self.assertEqual(items[0].metadata["physical_length_km"], 18.4)
        self.assertEqual(items[0].metadata["data_provenance"], "OFFICIAL")
        self.assertEqual(items[1].severity_or_tag, "DISTRICT_STALLED")

    def test_parse_parivesh_clearances_html_and_json(self) -> None:
        html = """<html><body><table>
          <tr><th>Proposal No</th><th>Project Name</th><th>State</th><th>Status</th><th>Applied Date</th></tr>
          <tr><td>IA/UP/INFRA2/492104/2025</td><td>Four-Laning of NH-19 Agra-Aligarh Corridor (14.8 ha forest)</td><td>Uttar Pradesh</td><td>EDS Raised</td><td>18-11-2025</td></tr>
        </table></body></html>""".encode("utf-8")
        items = parse_parivesh_clearances_html(html, as_of_date=date(2026, 12, 22))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].external_id, "IA/UP/INFRA2/492104/2025")
        self.assertEqual(items[0].metadata["highway_or_project_code"], "NH-19")
        self.assertEqual(items[0].metadata["district"], "Aligarh")
        self.assertTrue(items[0].metadata["is_stalled"])
        self.assertEqual(items[0].metadata["forest_area_ha"], 14.8)

        json_bytes = json.dumps({
            "data": [
                {
                    "proposalNo": "FP/MH/ROAD/148201/2025",
                    "projectName": "Diversion of forest land for NH-44 Wardha Corridor",
                    "stateName": "Maharashtra",
                    "districtName": "Wardha",
                    "proposalStatus": "Stage-I In-Principle",
                    "dateOfSubmission": "20-12-2025",
                    "forestArea": 38.6,
                }
            ]
        }).encode("utf-8")
        j_items = parse_parivesh_clearances_html(json_bytes, as_of_date=date(2026, 12, 22))
        self.assertEqual(len(j_items), 1)
        self.assertEqual(j_items[0].metadata["clearance_type"], "FC")
        self.assertEqual(j_items[0].metadata["stage"], "STAGE_1_FC")
        self.assertTrue(j_items[0].metadata["is_stalled"])

    def test_parse_land_gazettes_html_extracts_3a_3d_villages_and_hectares(self) -> None:
        html = """<html><body><table>
          <tr><th>Gazette No</th><th>Subject</th><th>Date</th></tr>
          <tr><td>S.O. 4812(E)</td><td>Notification under Section 3A of the National Highways Act for NH-19 across 14 villages (62.4 ha) in Aligarh District, Uttar Pradesh</td><td>14-08-2026</td></tr>
          <tr><td>S.O. 5194(E)</td><td>Declaration under Section 3D vesting 48.2 hectares across 9 villages in Wardha District, Maharashtra for NH-44</td><td>02-10-2026</td></tr>
        </table></body></html>""".encode("utf-8")
        items = parse_land_gazettes_html(html)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].external_id, "S.O. 4812(E)")
        self.assertEqual(items[0].metadata["section_type"], "NH_ACT_3A")
        self.assertEqual(items[0].metadata["highway_or_project_code"], "NH-19")
        self.assertEqual(items[0].metadata["villages_count"], 14)
        self.assertEqual(items[0].metadata["land_area_ha"], 62.4)
        self.assertEqual(items[1].metadata["section_type"], "NH_ACT_3D")
        self.assertEqual(items[1].metadata["district"], "Wardha")

    def test_fallbacks_are_strictly_tagged_sample_with_no_timestamp(self) -> None:
        all_fallbacks = (
            _fallback_district_works_items()
            + _fallback_parivesh_items()
            + _fallback_land_gazette_items()
        )
        self.assertGreaterEqual(len(all_fallbacks), 10)
        for item in all_fallbacks:
            self.assertIsNone(item.published_at)
            self.assertEqual(item.metadata.get("data_provenance"), "SAMPLE")
            self.assertTrue(item.metadata.get("is_sample"))

    def test_dpdp_pii_scrubbing_on_phase10_3_signals(self) -> None:
        items = _fallback_district_works_items()
        raw = items[0]
        raw.summary = "Contact 9876543210 or personal.user@gmail.com (PAN ABCDE1234F) for road site."
        scrubbed = enrich_and_scrub_signal(raw)
        self.assertNotIn("9876543210", scrubbed.summary or "")
        self.assertNotIn("personal.user@gmail.com", scrubbed.summary or "")
        self.assertNotIn("ABCDE1234F", scrubbed.summary or "")

    def test_registry_includes_all_14_portals(self) -> None:
        for code in ("district_works_portals", "parivesh_clearances", "nhai_land_gazettes"):
            self.assertIn(code, SCRAPER_REGISTRY)
        self.assertGreaterEqual(len(SCRAPER_REGISTRY), 14)

    def test_watchlist_engine_matches_district_and_stalled_clearances(self) -> None:
        sig = {
            "title": "PARIVESH EC (EDS_RAISED): Four-Laning of NH-19 Agra-Aligarh Corridor",
            "summary": "Stalled 245 days in Aligarh",
            "external_id": "IA/UP/INFRA2/492104/2025",
            "signal_type": "ENV_CLEARANCE",
            "state": "Uttar Pradesh",
            "severity_or_tag": "CLEARANCE_STALLED",
            "scraper_code": "parivesh_clearances",
            "ministry_or_agency": "MoEFCC",
            "raw_metadata_json": {"district": "Aligarh", "is_stalled": True},
        }
        rec = signal_to_watchlist_record(sig)
        matched, reason = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"state": "Uttar Pradesh", "district": "Aligarh", "stalled_clearances_only": True},
        )
        self.assertTrue(matched)
        self.assertIn("District=Aligarh", reason)
        self.assertIn("ClearanceStalled", reason)

        not_matched, _ = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"district": "Wardha"},
        )
        self.assertFalse(not_matched)

    def test_rag_qa_synthesizes_phase10_3_citations(self) -> None:
        hits = [
            {
                "entity_type": "ENV_CLEARANCE",
                "entity_id": "00000000-0000-0000-0000-000000000001",
                "title": "PARIVESH EC (IA/UP/INFRA2/492104/2025): NH-19 Agra-Aligarh Corridor",
                "hybrid_score": 0.88,
                "metadata": {"state": "Uttar Pradesh", "status": "STALLED", "ref_no": "IA/UP/INFRA2/492104/2025"},
            },
            {
                "entity_type": "LAND_GAZETTE",
                "entity_id": "00000000-0000-0000-0000-000000000002",
                "title": "Land Gazette NH_ACT_3A (S.O. 4812(E)): NH-19 Aligarh",
                "hybrid_score": 0.82,
                "metadata": {"state": "Uttar Pradesh", "status": "NH_ACT_3A", "ref_no": "S.O. 4812(E)"},
            },
            {
                "entity_type": "DISTRICT_WORK",
                "entity_id": "00000000-0000-0000-0000-000000000003",
                "title": "PMGSY (Aligarh, Uttar Pradesh): Iglas-Gonda Rural Link Road",
                "hybrid_score": 0.79,
                "metadata": {"state": "Uttar Pradesh", "status": "IN_PROGRESS", "value_inr": "148500000"},
            },
        ]
        res = synthesize_grounded_answer("What is stalling NH-19 and roads in Aligarh?", hits)
        self.assertTrue(res["grounded"])
        self.assertIn("PARIVESH clearance", res["answer"])
        self.assertIn("land acquisition gazette", res["answer"])
        self.assertIn("district work", res["answer"])
        self.assertIn("[1]", res["answer"])
        self.assertIn("[2]", res["answer"])
        self.assertIn("[3]", res["answer"])

    def test_orm_models_and_alembic_migration_0010_chain(self) -> None:
        from app.db.models import DistrictWork, EnvironmentalClearance, LandGazetteNotice

        self.assertEqual(DistrictWork.__tablename__, "district_works")
        self.assertEqual(EnvironmentalClearance.__tablename__, "environmental_clearances")
        self.assertEqual(LandGazetteNotice.__tablename__, "land_gazette_notices")

        mig = Path("apps/api/migrations/versions/0010_phase10_3_districts_clearances.py").read_text(encoding="utf-8")
        self.assertIn('revision = "0010_phase10_3_districts"', mig)
        self.assertIn('down_revision = "0009_phase10_contractors"', mig)

    def test_fastapi_phase10_3_routes_registered_and_export_rejects_forged_key(self) -> None:
        from fastapi.testclient import TestClient

        from app.db.session import get_db
        from app.main import app

        paths = set(app.openapi()["paths"].keys())
        for expected in (
            "/api/v1/districts/overview",
            "/api/v1/districts/by-state/{state_name}",
            "/api/v1/districts/works",
            "/api/v1/clearances",
            "/api/v1/clearances/land-gazettes",
            "/api/v1/clearances/bottlenecks",
            "/api/v1/exports/districts",
        ):
            self.assertIn(expected, paths)

        class _FakeResult:
            def scalar_one_or_none(self):
                return None

        class _FakeSession:
            async def execute(self, *args, **kwargs):
                return _FakeResult()

        async def _override_db():
            yield _FakeSession()

        app.dependency_overrides[get_db] = _override_db
        try:
            client = TestClient(app)
            resp = client.get(
                "/api/v1/exports/districts?dataset=works&format=csv",
                headers={"X-API-Key": "gc_live_forged_invalid_key_123456"},
            )
            self.assertEqual(resp.status_code, 401)
        finally:
            app.dependency_overrides.pop(get_db, None)


    def test_crosswire_reads_raw_metadata_json_on_scraped_signal(self) -> None:
        import uuid
        from types import SimpleNamespace
        from services.scrapers.districts_clearances import crosswire_districts_clearances_from_signals

        class _FakeScalars:
            def __init__(self, items):
                self._items = items
            def all(self):
                return self._items

        class _FakeExec:
            def __init__(self, items=None):
                self._items = items or []
            def scalars(self):
                return _FakeScalars(self._items)
            def scalar_one_or_none(self):
                return None

        class _FakeSession:
            def __init__(self):
                self.added = []
            def execute(self, stmt):
                return _FakeExec([])
            def add(self, obj):
                self.added.append(obj)
            def flush(self):
                pass

        sig = SimpleNamespace(
            signal_id=uuid.uuid4(),
            scraper_code="nhai_land_gazettes",
            signal_type="LAND_GAZETTE",
            external_id="S.O. 4812(E)",
            title="Section 3A NH-19 Aligarh",
            ministry_or_agency="MoRTH",
            state="Uttar Pradesh",
            amount_inr=None,
            source_url="https://egazette.gov.in/",
            raw_metadata_json={
                "data_provenance": "OFFICIAL",
                "gazette_ref_no": "S.O. 4812(E)",
                "section_type": "NH_ACT_3A",
                "highway_or_project_code": "NH-19",
                "title": "Section 3A NH-19 Aligarh",
                "state": "Uttar Pradesh",
                "district": "Aligarh",
                "villages_count": 14,
                "land_area_ha": 62.4,
            },
        )
        fake_db = _FakeSession()
        stats = crosswire_districts_clearances_from_signals(fake_db, [sig], uuid.uuid4())
        self.assertEqual(stats["land_gazettes_upserted"], 1)
        self.assertEqual(stats["entity_links_created"], 1)


    def test_parse_egramswaraj_live_state_json_and_priority_sort(self) -> None:
        from services.scrapers.districts_clearances import parse_egramswaraj_json_items

        payload = json.dumps([
            {"code": 35, "name": "Andaman And Nicobar Islands", "level": "S", "gpCount": 70, "count": 0},
            {"code": 28, "name": "Andhra Pradesh", "level": "S", "gpCount": 13330, "count": 240},
            {"code": 10, "name": "Bihar", "level": "S", "gpCount": 8051, "count": 280},
            {"code": 4, "name": "Chandigarh", "level": "S", "gpCount": 0, "count": 0},
        ]).encode("utf-8")
        items = parse_egramswaraj_json_items(payload, fiscal_year="2026-2027", max_items=10)
        self.assertEqual(len(items), 3)  # Chandigarh skipped (0 GPs)
        self.assertEqual(items[0].state, "Bihar")  # highest active count first
        self.assertEqual(items[0].external_id, "EGRAM/2026-2027/S-10")
        self.assertEqual(items[0].metadata["data_provenance"], "OFFICIAL")
        self.assertEqual(items[0].metadata["gp_total"], 8051)
        self.assertEqual(items[0].metadata["gp_active_count"], 280)

    def test_parse_moefcc_transferofecvesting_live_table(self) -> None:
        html = """<html><body><table>
          <tr><th>Sno.</th><th>Proposal No</th><th>File No</th><th>Proposal Name</th><th>State Name</th><th>District Name</th><th>Date of EC Granted</th><th>Date of EC Transferred</th><th>Transferred Letter</th></tr>
          <tr><td>1</td><td>IA/CG/CMIN/21032/2005</td><td>J-11015/96/2004-IA.II (M)</td><td>Chotia I captive coal mining project</td><td>Chhattisgarh</td><td>Korba</td><td>10 Nov 2005</td><td>04 Jun 2015</td><td></td></tr>
          <tr><td>2</td><td>IA/CG/CMIN/6998/2012</td><td>J-11015/03/2008.IA.II(M)</td><td>Parsa East &amp; Kanta Basan opencast mine</td><td>Chhattisgarh</td><td>Sarguja</td><td>04 Mar 2013</td><td>25 Jun 2015</td><td></td></tr>
        </table></body></html>""".encode("utf-8")
        items = parse_parivesh_clearances_html(html, "https://environmentclearance.nic.in")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].external_id, "IA/CG/CMIN/21032/2005")
        self.assertEqual(items[0].state, "Chhattisgarh")
        self.assertEqual(items[0].metadata["district"], "Korba")
        self.assertEqual(items[0].metadata["stage"], "EC_GRANTED")
        self.assertFalse(items[0].metadata["is_stalled"])
        self.assertEqual(items[0].metadata["data_provenance"], "OFFICIAL")


if __name__ == "__main__":
    unittest.main()
