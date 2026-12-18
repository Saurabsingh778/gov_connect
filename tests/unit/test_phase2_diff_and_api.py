"""Unit tests for Phase 2: Corrigendum Matcher, Structured/Clause Diff Engine, Entity Graph, and API schemas."""

import sys
import types
import unittest
import uuid
from datetime import datetime, timezone
from decimal import Decimal

# Lightweight stub ONLY when running in minimal environments without SQLAlchemy
if "sqlalchemy" not in sys.modules:
    try:
        import sqlalchemy  # noqa: F401
    except ImportError:
        sa = types.ModuleType("sqlalchemy")
        sa.create_engine = lambda *a, **kw: None
        sa.select = lambda *a, **kw: None
        sa.func = types.SimpleNamespace(
            count=lambda *a, **kw: None,
            sum=lambda *a, **kw: None,
            coalesce=lambda *a, **kw: None,
        )
        sa.or_ = lambda *a, **kw: None
        sa_orm = types.ModuleType("sqlalchemy.orm")
        sa_orm.Session = object
        sa_orm.sessionmaker = lambda *a, **kw: None
        sa_pg = types.ModuleType("sqlalchemy.dialects.postgresql")
        sa_pg.insert = lambda *a, **kw: None
        sys.modules["sqlalchemy"] = sa
        sys.modules["sqlalchemy.orm"] = sa_orm
        sys.modules["sqlalchemy.dialects"] = types.ModuleType("sqlalchemy.dialects")
        sys.modules["sqlalchemy.dialects.postgresql"] = sa_pg

        app_db_models = types.ModuleType("app.db.models")
        for _name in (
            "Department",
            "DocumentVersion",
            "EntityLink",
            "GeoRegion",
            "OfficialDirectory",
            "OgdRecord",
            "Project",
            "RawDocument",
            "Source",
            "Tender",
        ):
            setattr(app_db_models, _name, type(_name, (), {}))
        sys.modules["app.db.models"] = app_db_models

from app.schemas.api import (
    DocumentVersionOut,
    EntityDiffResponse,
    EntityLinkOut,
    GeoSummaryItem,
    GeoSummaryResponse,
    PaginatedResponse,
    ProjectDetailOut,
    ProjectOut,
    SourceHealthOut,
    SystemSourcesResponse,
    TenderDetailOut,
    TenderOut,
)
from services.diff_engine.corrigendum_matcher import (
    match_corrigendum_to_parent,
    normalize_ref_stem,
)
from services.diff_engine.diff_calculator import (
    compute_clause_diffs,
    compute_field_diffs,
    compute_version_diff,
)
from services.diff_engine.entity_graph import (
    build_geo_lookup,
    compute_tender_project_relevance,
    resolve_geo_region_id,
)
from services.doc_intel.geo_extractor import (
    extract_indian_state,
    extract_indian_states,
)


class TestCorrigendumMatcher(unittest.TestCase):
    def test_exact_parent_ref_match(self) -> None:
        parent_id = uuid.uuid4()
        corr_id = uuid.uuid4()
        candidates = [
            {
                "tender_id": parent_id,
                "official_ref_no": "UPPWD/2026/NH-91/NIT-01",
                "title": "Aligarh Corridor",
                "department_id": None,
            },
            {
                "tender_id": corr_id,
                "official_ref_no": "UPPWD/2026/NH-91/CORR-01",
                "title": "Corrigendum-1: Aligarh Corridor",
                "department_id": None,
                "parent_ref_no": "UPPWD/2026/NH-91/NIT-01",
                "is_corrigendum": True,
            },
        ]
        m = match_corrigendum_to_parent(candidates[1], candidates)
        self.assertIsNotNone(m)
        assert m is not None
        self.assertEqual(m.parent_tender_id, parent_id)
        self.assertEqual(m.strategy, "EXACT_PARENT_REF")
        self.assertEqual(m.confidence_score, 1.0)

    def test_ref_stem_match_without_parent_hint(self) -> None:
        parent_id = uuid.uuid4()
        corr_id = uuid.uuid4()
        self.assertEqual(normalize_ref_stem("UPPWD/2026/NH-91/CORR-01"), "UPPWD/2026/NH-91")
        self.assertEqual(normalize_ref_stem("UPPWD/2026/NH-91/NIT-01"), "UPPWD/2026/NH-91")

        candidates = [
            {
                "tender_id": parent_id,
                "official_ref_no": "UPPWD/2026/NH-91/NIT-01",
                "title": "Four-laning Aligarh Road",
                "department_id": None,
                "is_corrigendum": False,
            },
            {
                "tender_id": corr_id,
                "official_ref_no": "UPPWD/2026/NH-91/CORR-01",
                "title": "Corrigendum-1",
                "department_id": None,
                "is_corrigendum": True,
            },
        ]
        m = match_corrigendum_to_parent(candidates[1], candidates)
        self.assertIsNotNone(m)
        assert m is not None
        self.assertEqual(m.parent_tender_id, parent_id)
        self.assertEqual(m.strategy, "REF_STEM_MATCH")
        self.assertGreaterEqual(m.confidence_score, 0.9)

    def test_fuzzy_dept_title_match(self) -> None:
        dept_id = uuid.uuid4()
        parent_id = uuid.uuid4()
        corr_id = uuid.uuid4()
        candidates = [
            {
                "tender_id": parent_id,
                "official_ref_no": "REF-AAA-100",
                "title": "Strengthening of Aligarh Bulandshahr Highway Package II",
                "department_id": dept_id,
                "is_corrigendum": False,
            },
            {
                "tender_id": corr_id,
                "official_ref_no": "REF-BBB-999",
                "title": "Corrigendum-2: Strengthening of Aligarh Bulandshahr Highway Package II",
                "department_id": dept_id,
                "is_corrigendum": True,
            },
        ]
        m = match_corrigendum_to_parent(candidates[1], candidates)
        self.assertIsNotNone(m)
        assert m is not None
        self.assertEqual(m.parent_tender_id, parent_id)
        self.assertEqual(m.strategy, "FUZZY_DEPT_TITLE")
        self.assertGreaterEqual(m.confidence_score, 0.78)


class TestDiffEngine(unittest.TestCase):
    def test_field_diffs_compute_date_and_currency_deltas(self) -> None:
        v1 = {
            "bid_close_date": "2026-12-15T17:00:00+05:30",
            "estimated_value_inr": "100000000.00",
            "status": "OPEN",
        }
        v2 = {
            "bid_close_date": "2026-12-25T17:00:00+05:30",
            "estimated_value_inr": "115000000.00",
            "status": "EXTENDED",
        }
        diffs = compute_field_diffs(v1, v2)
        by_field = {d["field"]: d for d in diffs}
        self.assertEqual(by_field["bid_close_date"]["delta_days"], 10.0)
        self.assertEqual(by_field["estimated_value_inr"]["delta_inr"], "15000000.00")
        self.assertEqual(by_field["estimated_value_inr"]["delta_percent"], 15.0)
        self.assertEqual(by_field["status"]["new_value"], "EXTENDED")

    def test_clause_diffs_detect_added_removed_modified(self) -> None:
        old_clauses = [
            "1. Minimum annual turnover of bidder shall be Rs. 20 Crore.",
            "2. Earnest Money Deposit shall be submitted via Demand Draft.",
            "3. Completion period is 18 months from award date.",
        ]
        new_clauses = [
            "1. Minimum annual turnover of bidder shall be Rs. 15 Crore.",
            "3. Completion period is 18 months from award date.",
            "4. Joint venture bids up to 2 partners are permitted.",
        ]
        diffs = compute_clause_diffs(old_clauses, new_clauses)
        change_types = {d["change_type"] for d in diffs}
        self.assertIn("MODIFIED", change_types)
        self.assertIn("ADDED", change_types)

    def test_full_version_diff_generates_highlights(self) -> None:
        summary = compute_version_diff(
            {
                "bid_close_date": "2026-12-10T17:00:00+05:30",
                "estimated_value_inr": "50000000.00",
                "status": "OPEN",
                "clauses": ["Bidder must have 5 years of highway experience."],
            },
            {
                "bid_close_date": "2026-12-24T17:00:00+05:30",
                "estimated_value_inr": "55000000.00",
                "status": "EXTENDED",
                "clauses": ["Bidder must have 3 years of highway experience."],
            },
        )
        self.assertTrue(summary["has_changes"])
        self.assertEqual(summary["field_change_count"], 3)
        self.assertEqual(summary["clause_change_count"], 1)
        self.assertTrue(any("extended by 14 days" in h for h in summary["highlights"]))


class TestEntityGraphHelpers(unittest.TestCase):
    def test_geo_alias_resolution(self) -> None:
        up_id = uuid.uuid4()
        od_id = uuid.uuid4()
        lookup = build_geo_lookup(
            [
                {"region_id": up_id, "name": "Uttar Pradesh", "aliases_json": ["UP", "U.P."]},
                {"region_id": od_id, "name": "Odisha", "aliases_json": ["Orissa"]},
            ]
        )
        self.assertEqual(resolve_geo_region_id("UP", lookup), up_id)
        self.assertEqual(resolve_geo_region_id("Orissa", lookup), od_id)
        self.assertIsNone(resolve_geo_region_id("Atlantis", lookup))

    def test_indian_state_extraction_from_titles_and_agencies(self) -> None:
        # Direct state in title
        st, all_st = extract_indian_state("Assam Resilient Rural Bridges Program", "PWD")
        self.assertEqual(st, "Assam")
        self.assertEqual(all_st, ["Assam"])

        # City fallback when state not named
        st, all_st = extract_indian_state("Amaravati Integrated Urban Development Program", None)
        self.assertEqual(st, "Andhra Pradesh")
        self.assertEqual(all_st, ["Andhra Pradesh"])

        # Agency fallback + historical alias
        st, all_st = extract_indian_state("State Capability Program", "Finance Department, Government of Orissa")
        self.assertEqual(st, "Odisha")
        self.assertEqual(all_st, ["Odisha"])

        # Multi-state agency -> primary None (keep pan-India), all_st preserves both for entity_links
        st, all_st = extract_indian_state(
            "Enhancing Landscape and Ecosystem Management (ELEMENT) Project",
            "Government of Tripura, Government of Nagaland",
        )
        self.assertIsNone(st)
        self.assertEqual(all_st, ["Tripura", "Nagaland"])

        # Truly national project -> no false positives on "in"/"up"/"go"
        st, all_st = extract_indian_state(
            "First Low-Carbon Energy Programmatic Development Policy Loan",
            "Ministry of New and Renewable Energy",
        )
        self.assertIsNone(st)
        self.assertEqual(all_st, [])

        self.assertEqual(extract_indian_states("Chennai & Bengaluru Corridor"), ["Tamil Nadu", "Karnataka"])

    def test_tender_project_relevance_scoring(self) -> None:
        high = compute_tender_project_relevance(
            "Flood Embankment Strengthening and Drainage Works in Assam",
            "Assam Integrated Flood and Riverbank Embankment Strengthening Project",
            same_state=True,
        )
        low = compute_tender_project_relevance(
            "Supply of Desktop Computers for Secretariat",
            "Rural Solar Microgrid Electrification Programme",
            same_state=False,
        )
        self.assertGreaterEqual(high, 0.72)
        self.assertEqual(low, 0.0)


class TestApiSchemasAndRoutes(unittest.TestCase):
    def test_api_v1_response_schemas_serialize_cleanly(self) -> None:
        now = datetime.now(timezone.utc)
        tid = uuid.uuid4()
        pid = uuid.uuid4()
        sid = uuid.uuid4()
        tender = TenderOut(
            tender_id=tid,
            official_ref_no="NHAI/2026/001",
            title="Four-laning of NH-91",
            source_id=sid,
            estimated_value_inr=Decimal("250000000.00"),
            status="OPEN",
            state="Uttar Pradesh",
            district="Aligarh",
            created_at=now,
        )
        page = PaginatedResponse[TenderOut](total=1, page=1, page_size=20, items=[tender])
        self.assertEqual(page.total, 1)
        self.assertEqual(page.items[0].official_ref_no, "NHAI/2026/001")

        geo = GeoSummaryResponse(
            level="state",
            cached=False,
            regions=[
                GeoSummaryItem(
                    region="Assam",
                    tender_count=100,
                    tender_total_value_inr=Decimal("123456789.00"),
                    project_count=2,
                    project_total_budget_inr=Decimal("980000000.00"),
                )
            ],
        )
        self.assertEqual(geo.regions[0].region, "Assam")

        diff_resp = EntityDiffResponse(
            entity_id=tid,
            version_count=1,
            versions=[
                DocumentVersionOut(
                    version_id=uuid.uuid4(),
                    parent_entity_type="TENDER",
                    parent_entity_id=tid,
                    version_num=1,
                    doc_id=uuid.uuid4(),
                    extracted_json={"status": "OPEN"},
                    published_at=now,
                )
            ],
            links=[
                EntityLinkOut(
                    link_id=uuid.uuid4(),
                    from_type="TENDER",
                    from_id=tid,
                    to_type="GEO_REGION",
                    to_id=uuid.uuid4(),
                    relation_type="LOCATED_IN",
                    confidence_score=0.95,
                )
            ],
        )
        self.assertEqual(diff_resp.version_count, 1)
        self.assertEqual(len(diff_resp.links), 1)

        detail = TenderDetailOut(
            **tender.model_dump(),
            versions=diff_resp.versions,
            links=diff_resp.links,
        )
        self.assertEqual(detail.tender_id, tid)

        proj = ProjectOut(
            project_id=pid,
            official_project_code="WB-IN-P178581",
            name="Assam Resilient Rural Bridges Program",
            sector="Transportation",
            state="Assam",
            sanctioned_budget_inr=Decimal("37968000000.00"),
            status="IN_PROGRESS",
            created_at=now,
        )
        proj_detail = ProjectDetailOut(**proj.model_dump(), versions=[], links=diff_resp.links)
        self.assertEqual(proj_detail.project_id, pid)
        self.assertEqual(proj_detail.state, "Assam")

        sys_resp = SystemSourcesResponse(
            cached=False,
            table_counts={"tenders": 100, "projects": 50},
            sources=[
                SourceHealthOut(
                    source_id=sid,
                    source_code="ocds_civicdatalab_bootstrap",
                    portal_name="CivicDataLab",
                    base_url="https://civicdatalab.in",
                    tier="TIER_3_WEEKLY",
                    polling_cron="0 3 * * 0",
                    health_status="ACTIVE",
                )
            ],
        )
        self.assertEqual(sys_resp.table_counts["tenders"], 100)

    def test_fastapi_app_mounts_v1_routes_when_sqlalchemy_installed(self) -> None:
        if not hasattr(sys.modules.get("sqlalchemy"), "__version__"):
            self.skipTest("Real SQLAlchemy not installed in this test environment")
        from app.main import app

        paths = set(app.openapi()["paths"].keys())
        expected = {
            "/health",
            "/api/v1/tenders",
            "/api/v1/tenders/{tender_id}",
            "/api/v1/projects",
            "/api/v1/projects/{project_id}",
            "/api/v1/directory",
            "/api/v1/departments",
            "/api/v1/geo/summary",
            "/api/v1/entities/{entity_id}/diffs",
            "/api/v1/system/sources",
        }
        for path in expected:
            self.assertIn(path, paths)


if __name__ == "__main__":
    unittest.main()
