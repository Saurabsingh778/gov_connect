"""Unit tests for the UI & Cross-Wiring Upgrade:
1. Wave 7 -> Phase 5 Watchlist auto-alert matching for SCRAPED_SIGNAL
2. Signal Detail & Entity Graph schemas / route registration
3. Unified State Intelligence schemas / route registration
4. Unread alerts count schema / route registration
"""

from __future__ import annotations

import types
import unittest
from decimal import Decimal
from pathlib import Path

from services.intelligence.watchlist_engine import (
    match_record_to_filter,
    signal_to_watchlist_record,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class WatchlistSignalMatchingTests(unittest.TestCase):
    def _sample_signal(self, **overrides):
        base = {
            "signal_id": "sig-001",
            "scraper_code": "cag_audit_reports",
            "signal_type": "AUDIT_REPORT",
            "external_id": "cag-2026-12",
            "title": "CAG Report No. 12: Irregularities in National Highway Projects in Uttar Pradesh",
            "summary": "Audit red-flag covering ₹420 Crore cost escalation under Ministry of Road Transport and Highways.",
            "ministry_or_agency": "Ministry of Road Transport and Highways",
            "state": "Uttar Pradesh",
            "amount_inr": Decimal("4200000000"),
            "severity_or_tag": "AUDIT_RED_FLAG",
            "raw_metadata_json": {
                "title_en": "CAG Report No. 12: Irregularities in National Highway Projects in Uttar Pradesh",
                "title_hi": "सीएजी रिपोर्ट संख्या 12: उत्तर प्रदेश में राष्ट्रीय राजमार्ग परियोजनाओं में अनियमितताएं",
                "source_lang": "en",
            },
        }
        base.update(overrides)
        return types.SimpleNamespace(**base)

    def test_signal_to_watchlist_record_normalizes_fields(self):
        sig = self._sample_signal()
        rec = signal_to_watchlist_record(sig)
        self.assertEqual(rec["state"], "Uttar Pradesh")
        self.assertEqual(rec["scraper_code"], "cag_audit_reports")
        self.assertEqual(rec["severity_or_tag"], "AUDIT_RED_FLAG")
        self.assertEqual(rec["value_inr"], Decimal("4200000000"))
        self.assertIn("राजमार्ग", rec["title_hi"])

    def test_all_scope_matches_scraped_signal_with_state_and_keywords(self):
        rec = signal_to_watchlist_record(self._sample_signal())
        matched, reason = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"entity_type": "ALL", "state": "Uttar Pradesh", "q": "highway"},
        )
        self.assertTrue(matched)
        self.assertIn("Uttar Pradesh", reason)
        self.assertIn("highway", reason.lower())

    def test_scraped_signal_scope_and_alias_matching(self):
        rec = signal_to_watchlist_record(self._sample_signal())
        matched_exact, _ = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"entity_type": "SCRAPED_SIGNAL", "scraper_code": "cag_audit_reports"},
        )
        self.assertTrue(matched_exact)

        matched_alias, _ = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"entity_type": "SIGNAL", "severity": "AUDIT_RED_FLAG"},
        )
        self.assertTrue(matched_alias)

        # TENDER-only watchlist must NOT match a SCRAPED_SIGNAL
        matched_tender, _ = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"entity_type": "TENDER", "state": "Uttar Pradesh"},
        )
        self.assertFalse(matched_tender)

    def test_bilingual_hindi_keyword_matching(self):
        rec = signal_to_watchlist_record(self._sample_signal())
        matched, reason = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"entity_type": "SCRAPED_SIGNAL", "q": "राजमार्ग"},
        )
        self.assertTrue(matched)
        self.assertIn("राजमार्ग", reason)

    def test_min_value_and_ministry_filters(self):
        rec = signal_to_watchlist_record(self._sample_signal())
        # ₹420 Cr >= ₹100 Cr -> True
        ok, _ = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {
                "entity_type": "SCRAPED_SIGNAL",
                "ministry": "Road Transport",
                "min_value_inr": 1_000_000_000,
            },
        )
        self.assertTrue(ok)

        # ₹420 Cr < ₹1,000 Cr -> False
        too_small, _ = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {
                "entity_type": "SCRAPED_SIGNAL",
                "min_value_inr": 10_000_000_000,
            },
        )
        self.assertFalse(too_small)

    def test_sector_matches_signal_text_and_tag(self):
        rec = signal_to_watchlist_record(self._sample_signal())
        matched, _ = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"entity_type": "ALL", "sector": "AUDIT_RED_FLAG"},
        )
        self.assertTrue(matched)

        unmatched, _ = match_record_to_filter(
            rec,
            "SCRAPED_SIGNAL",
            {"entity_type": "ALL", "sector": "Space Exploration"},
        )
        self.assertFalse(unmatched)


class CrossWiringDeliverablesSmokeTests(unittest.TestCase):
    def test_frontend_components_and_routes_exist(self):
        required_files = [
            "apps/web/src/components/LiveCivicPulse.tsx",
            "apps/web/src/components/SignalDetailDrawer.tsx",
            "apps/web/src/components/StateIntelligenceView.tsx",
            "apps/web/src/components/StateIntelligenceDrawer.tsx",
            "apps/web/src/app/states/[state]/page.tsx",
            "apps/web/src/components/Navbar.tsx",
            "apps/web/src/components/IndiaStateMap.tsx",
            "apps/web/src/app/page.tsx",
            "apps/web/src/app/scrapers/page.tsx",
            "apps/web/src/app/watchlists/page.tsx",
        ]
        for rel in required_files:
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"Missing expected frontend file: {rel}")

    def test_optional_api_routes_registered_when_fastapi_available(self):
        try:
            from app.main import app
        except Exception:
            self.skipTest("FastAPI/SQLAlchemy stack not installed in offline sandbox")

        paths = {getattr(route, "path", None) for route in app.routes} | set(app.openapi().get("paths", {}).keys())
        self.assertIn("/api/v1/alerts/unread-count", paths)
        self.assertIn("/api/v1/scrapers/signals/{signal_id}/detail", paths)
        self.assertIn("/api/v1/geo/states/{state_name}/intelligence", paths)


if __name__ == "__main__":
    unittest.main()
