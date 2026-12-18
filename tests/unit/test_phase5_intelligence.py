"""Unit tests for GovConnect Phase 5: Hybrid Semantic Search, Grounded Q&A, Watchlists & Schemas."""

from __future__ import annotations

import importlib.util
import math
import unittest
import uuid
from decimal import Decimal

from services.intelligence.embeddings import (
    EMBEDDING_DIM,
    cosine_similarity,
    embed_text,
    hybrid_score,
)
from services.intelligence.rag_qa import synthesize_grounded_answer


class TestPhase5EmbeddingsAndHybridSearch(unittest.TestCase):
    def test_embedding_is_deterministic_and_unit_normalized(self) -> None:
        v1 = embed_text("Assam highway bridge construction tender")
        v2 = embed_text("Assam highway bridge construction tender")
        self.assertEqual(len(v1), EMBEDDING_DIM)
        self.assertEqual(v1, v2)
        norm = math.sqrt(sum(x * x for x in v1))
        self.assertAlmostEqual(norm, 1.0, places=3)

    def test_domain_synonym_clusters_capture_semantic_similarity(self) -> None:
        q_vec = embed_text("expressway flyover corridor")
        road_vec = embed_text("national highway road transport project")
        health_vec = embed_text("district hospital vaccination clinic")

        sim_road = cosine_similarity(q_vec, road_vec)
        sim_health = cosine_similarity(q_vec, health_vec)
        self.assertGreater(sim_road, sim_health)

    def test_hybrid_score_ranks_relevant_document_above_unrelated(self) -> None:
        query = "rural water supply and sanitation in Assam"
        q_vec = embed_text(query)

        relevant_doc = "Assam Rural Water Supply and Sanitation Improvement Project"
        unrelated_doc = "Solar Photovoltaic Power Transmission Grid Expansion in Gujarat"

        rel_hyb, _, rel_lex = hybrid_score(query, q_vec, relevant_doc, relevant_doc, embed_text(relevant_doc))
        unrel_hyb, _, _ = hybrid_score(query, q_vec, unrelated_doc, unrelated_doc, embed_text(unrelated_doc))

        self.assertGreater(rel_hyb, unrel_hyb)
        self.assertGreater(rel_lex, 0.5)


class TestPhase5CitationEnforcedQA(unittest.TestCase):
    def test_grounded_answer_includes_inline_citations(self) -> None:
        pid = str(uuid.uuid4())
        tid = str(uuid.uuid4())
        hits = [
            {
                "entity_type": "PROJECT",
                "entity_id": pid,
                "title": "Assam Rural Water Supply Project",
                "hybrid_score": 0.72,
                "metadata": {
                    "state": "Assam",
                    "sector": "Water",
                    "value_inr": "12500000000",
                    "status": "ACTIVE",
                    "code": "P175001",
                },
            },
            {
                "entity_type": "TENDER",
                "entity_id": tid,
                "title": "Construction of Water Treatment Plant in Kamrup",
                "hybrid_score": 0.54,
                "metadata": {
                    "state": "Assam",
                    "value_inr": "45000000",
                    "status": "OPEN",
                    "ref_no": "AS/PHE/2026/01",
                },
            },
        ]
        result = synthesize_grounded_answer("What water projects exist in Assam?", hits)
        self.assertTrue(result["grounded"])
        self.assertEqual(len(result["citations"]), 2)
        self.assertIn("[1]", result["answer"])
        self.assertIn("[2]", result["answer"])
        self.assertEqual(result["citations"][0]["entity_id"], pid)

    def test_refuses_when_no_hits_meet_grounding_threshold(self) -> None:
        weak_hits = [
            {
                "entity_type": "PROJECT",
                "entity_id": str(uuid.uuid4()),
                "title": "Unrelated Project",
                "hybrid_score": 0.05,
                "metadata": {},
            }
        ]
        result = synthesize_grounded_answer("Mars colonization tender", weak_hits)
        self.assertFalse(result["grounded"])
        self.assertEqual(result["citations"], [])
        self.assertIn("No verified GovConnect records", result["answer"])


class TestPhase5WatchlistMatcherAndSchemas(unittest.TestCase):
    def test_watchlist_filter_matching_rules(self) -> None:
        if importlib.util.find_spec("sqlalchemy") is None:
            self.skipTest("sqlalchemy not installed in lightweight sandbox")

        from services.intelligence.watchlist_engine import match_record_to_filter

        rec = {
            "title": "Widening of National Highway in Assam",
            "ref_no": "PWD/AS/2026/99",
            "state": "Assam",
            "sector": "Transport",
            "status": "OPEN",
            "value_inr": Decimal("500000000"),
        }
        ok, reason = match_record_to_filter(
            rec,
            "TENDER",
            {"entity_type": "TENDER", "state": "assam", "q": "highway bridge", "min_value_inr": 100000000},
        )
        self.assertTrue(ok)
        self.assertIn("State=Assam", reason)
        self.assertIn("Keywords=highway", reason)

        # Rejects wrong state
        ok_state, _ = match_record_to_filter(rec, "TENDER", {"state": "Kerala"})
        self.assertFalse(ok_state)

        # Rejects below min value
        ok_val, _ = match_record_to_filter(rec, "TENDER", {"min_value_inr": 900000000})
        self.assertFalse(ok_val)

    def test_phase5_schemas_and_routes(self) -> None:
        from app.schemas.intelligence import (
            AnalyticsBucket,
            AnalyticsOverviewResponse,
            IssueReportCreate,
            QARequest,
            WatchlistCreate,
        )

        wl = WatchlistCreate(name="Assam Water Alerts", filter_query_json={"state": "Assam"})
        self.assertEqual(wl.alert_channel, "IN_APP")

        qa = QARequest(question="Water projects in Assam")
        self.assertEqual(qa.top_k, 6)

        issue = IssueReportCreate(
            entity_type="PROJECT",
            entity_id=uuid.uuid4(),
            issue_category="WRONG_STATE",
            description="Project belongs to Assam rather than National.",
        )
        self.assertEqual(issue.issue_category, "WRONG_STATE")

        overview = AnalyticsOverviewResponse(
            cached=False,
            total_tenders=100,
            total_projects=50,
            total_project_budget_inr=Decimal("1000000000"),
            total_search_chunks=221,
            open_issues_count=1,
            top_sectors=[AnalyticsBucket(label="Transport", count=10, total_value_inr=Decimal("500000000"))],
            top_states=[],
            tender_statuses=[],
            project_statuses=[],
            department_levels=[],
        )
        self.assertEqual(overview.total_search_chunks, 221)

        if importlib.util.find_spec("sqlalchemy") is None or importlib.util.find_spec("fastapi") is None:
            return

        from app.main import app

        paths = set(app.openapi()["paths"].keys())
        for expected in (
            "/api/v1/search/semantic",
            "/api/v1/qa",
            "/api/v1/watchlists",
            "/api/v1/watchlists/{watchlist_id}/evaluate",
            "/api/v1/watchlists/{watchlist_id}/alerts",
            "/api/v1/alerts/{alert_id}/read",
            "/api/v1/analytics/overview",
            "/api/v1/issues",
        ):
            self.assertIn(expected, paths)


if __name__ == "__main__":
    unittest.main()
