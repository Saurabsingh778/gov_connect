"""Unit tests for GovConnect Phase 9 & 9.2: 7-Portal Live Civic Scraper Fleet & Bidirectional HI<->EN Translation."""

from __future__ import annotations

import importlib.util
import os
import unittest
from decimal import Decimal

os.environ.setdefault("GOVCONNECT_OFFLINE_TRANSLATE", "1")

from services.scrapers.engine import (
    RawSignalItem,
    compute_content_hash,
    enrich_and_scrub_signal,
    extract_inr_amount,
    parse_rss_feed,
)
from services.scrapers.portals import (
    SCRAPER_REGISTRY,
    parse_cag_html_items,
    parse_cppp_gem_html_items,
    parse_dopt_pesb_html_items,
    parse_gazette_sc_html_items,
    parse_pib_rss_items,
    parse_prs_bills_html_items,
    parse_rbi_rss_items,
)
from services.scrapers.translator import (
    build_bilingual_metadata,
    detect_script_language,
    translate_text,
)

SAMPLE_PIB_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>PIB Press Releases</title>
    <item>
      <title>Cabinet approves Rs. 14,500 crore Highway Corridor in Uttar Pradesh</title>
      <link>https://pib.gov.in/PressReleasePage.aspx?PRID=2026001</link>
      <description>CCEA approves 6-lane corridor across Uttar Pradesh and Bihar.</description>
      <pubDate>Mon, 21 Dec 2026 10:00:00 +0530</pubDate>
      <category>Ministry of Road Transport and Highways</category>
    </item>
  </channel>
</rss>"""

SAMPLE_RBI_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>RBI Press Releases</title>
    <item>
      <title>Auction of Government of India Dated Securities for Rs. 32,000 crore</title>
      <link>https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=59001</link>
      <description>Notified amount of Rs 32,000 crore under G-Sec sovereign borrowing calendar.</description>
      <pubDate>Mon, 21 Dec 2026 12:30:00 +0530</pubDate>
    </item>
  </channel>
</rss>"""

SAMPLE_CAG_HTML = b"""<html><body>
  <a href="/en/audit-report/details/999">Report No. 12 of 2026 - Performance Audit on National Highways (Cost Overrun Rs. 8,250 crore)</a>
  <a href="/about">About Us</a>
</body></html>"""

SAMPLE_PESB_HTML = b"""<html><body>
  <a href="/Home/BoardSelection/2026">PESB Selection for Chairman and Managing Director, NTPC Limited</a>
</body></html>"""

SAMPLE_CPPP_HTML = b"""<html><body>
  <table>
    <tr>
      <td>1</td>
      <td><a href="/cppp/tender/771">Four-Laning of NH-91 Highway Corridor in Uttar Pradesh (Rs. 485 crore)</a></td>
      <td>National Highways Authority of India</td>
      <td>30-Dec-2026</td>
    </tr>
  </table>
</body></html>"""

SAMPLE_PRS_HTML = b"""<html><body>
  <div class="views-row">
    <a href="/billtrack/the-finance-bill-2026">The Finance Bill, 2026</a>
    <span>Introduced in Lok Sabha - Ministry of Finance</span>
  </div>
</body></html>"""

SAMPLE_GAZETTE_SC_HTML = b"""<html><body>
  <a href="/notices/dpdp-2026.pdf">Supreme Court Circular on Constitution Bench Live-Streaming Guidelines 2026</a>
</body></html>"""


class TestPhase9LiveScrapers(unittest.TestCase):
    def test_scraper_registry_has_all_seven_portals(self) -> None:
        self.assertEqual(
            set(SCRAPER_REGISTRY.keys()),
            {
                "pib_press_releases",
                "rbi_press_releases",
                "cag_audit_reports",
                "dopt_pesb_postings",
                "cppp_gem_tenders",
                "prs_parliament_bills",
                "gazette_sc_notices",
                "sansad_parliament_qa",
                "cga_monthly_accounts",
                "cppp_award_of_contract",
                "debarment_watchlists",
                "district_works_portals",
                "parivesh_clearances",
                "nhai_land_gazettes",
                "rbi_sdl_gsec_yields",
            },
        )

    def test_extract_inr_amount_handles_crore_lakh_and_lakh_crore(self) -> None:
        self.assertEqual(extract_inr_amount("Cabinet approves Rs. 14,500 crore highway"), Decimal("145000000000.00"))
        self.assertEqual(extract_inr_amount("Devolution tranche of ₹1.25 lakh crore"), Decimal("1250000000000.00"))
        self.assertEqual(extract_inr_amount("Grant of ₹850 lakh released"), Decimal("85000000.00"))
        self.assertIsNone(extract_inr_amount("Routine administrative circular without money"))

    def test_pib_and_rbi_rss_parsers_and_enrichment(self) -> None:
        raw_pib = parse_rss_feed(SAMPLE_PIB_RSS)
        self.assertEqual(len(raw_pib), 1)

        pib_items = parse_pib_rss_items(SAMPLE_PIB_RSS)
        self.assertEqual(len(pib_items), 1)
        enriched = enrich_and_scrub_signal(pib_items[0])
        self.assertEqual(enriched.severity_or_tag, "CABINET_DECISION")
        self.assertEqual(enriched.amount_inr, Decimal("145000000000.00"))
        self.assertEqual(enriched.state, "Uttar Pradesh")
        self.assertEqual(enriched.metadata.get("source_lang"), "en")
        self.assertTrue(enriched.metadata.get("title_hi"))

        rbi_items = parse_rbi_rss_items(SAMPLE_RBI_RSS)
        self.assertEqual(len(rbi_items), 1)
        rbi_enriched = enrich_and_scrub_signal(rbi_items[0])
        self.assertEqual(rbi_enriched.severity_or_tag, "SOVEREIGN_DEBT")
        self.assertEqual(rbi_enriched.amount_inr, Decimal("320000000000.00"))

    def test_cag_pesb_cppp_prs_and_gazette_html_parsers(self) -> None:
        cag_items = parse_cag_html_items(SAMPLE_CAG_HTML)
        self.assertEqual(len(cag_items), 1)
        self.assertEqual(cag_items[0].severity_or_tag, "AUDIT_RED_FLAG")
        self.assertEqual(enrich_and_scrub_signal(cag_items[0]).amount_inr, Decimal("82500000000.00"))

        pesb_items = parse_dopt_pesb_html_items(SAMPLE_PESB_HTML, "https://pesb.gov.in")
        self.assertEqual(len(pesb_items), 1)
        self.assertEqual(pesb_items[0].signal_type, "PSU_BOARD_ORDER")
        self.assertEqual(pesb_items[0].source_url, "https://pesb.gov.in/Home/BoardSelection/2026")

        cppp_items = parse_cppp_gem_html_items(SAMPLE_CPPP_HTML, "https://eprocure.gov.in")
        self.assertEqual(len(cppp_items), 1)
        self.assertEqual(cppp_items[0].signal_type, "TENDER_ALERT")
        self.assertEqual(enrich_and_scrub_signal(cppp_items[0]).amount_inr, Decimal("4850000000.00"))

        prs_items = parse_prs_bills_html_items(SAMPLE_PRS_HTML, "https://prsindia.org")
        self.assertEqual(len(prs_items), 1)
        self.assertEqual(prs_items[0].signal_type, "PARLIAMENT_BILL")
        self.assertEqual(prs_items[0].severity_or_tag, "LEGISLATIVE_BILL")

        gaz_items = parse_gazette_sc_html_items(SAMPLE_GAZETTE_SC_HTML, "https://www.sci.gov.in")
        self.assertEqual(len(gaz_items), 1)
        self.assertEqual(gaz_items[0].signal_type, "GAZETTE_JUDGMENT")
        self.assertEqual(gaz_items[0].severity_or_tag, "LEGAL_GAZETTE")

    def test_bidirectional_hindi_english_translation_and_detection(self) -> None:
        hi_text = "निदेशक (वित्त) से संबंधित दिशानिर्देश दिनांक 19/08/2021"
        self.assertEqual(detect_script_language(hi_text), "hi")
        self.assertEqual(detect_script_language("Cabinet approves Rs. 500 crore highway"), "en")

        to_en = translate_text(hi_text, "en", allow_live=False)
        self.assertEqual(to_en["source_lang"], "hi")
        self.assertEqual(to_en["target_lang"], "en")
        self.assertIn("Director (Finance)", to_en["translated_text"])
        self.assertIn("Guidelines", to_en["translated_text"])

        to_hi = translate_text("Cabinet approves Performance Audit Report for Parliament", "hi", allow_live=False)
        self.assertEqual(to_hi["source_lang"], "en")
        self.assertEqual(to_hi["target_lang"], "hi")
        self.assertIn("मंत्रिमंडल", to_hi["translated_text"])
        self.assertIn("संसद", to_hi["translated_text"])

        bi = build_bilingual_metadata(hi_text, None, allow_live_hi_to_en=False, allow_live_en_to_hi=False)
        self.assertEqual(bi["source_lang"], "hi")
        self.assertEqual(bi["title_hi"], hi_text)
        self.assertIn("Director (Finance)", bi["title_en"])

    def test_dpdp_pii_scrubbing_and_deterministic_hashing(self) -> None:
        dirty = RawSignalItem(
            external_id="TEST-PII-1",
            title="Order for officer mobile 9876543210 email officer.personal@gmail.com",
            summary="Aadhaar 2345 6789 0123 should be scrubbed before DB save",
            source_url="https://pib.gov.in/test",
            signal_type="POLICY_RELEASE",
        )
        clean = enrich_and_scrub_signal(dirty)
        self.assertNotIn("9876543210", clean.title)
        self.assertNotIn("officer.personal@gmail.com", clean.title)
        self.assertNotIn("2345 6789 0123", clean.summary or "")

        h1 = compute_content_hash(clean.title, clean.summary, clean.source_url)
        h2 = compute_content_hash(clean.title, clean.summary, clean.source_url)
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 64)

    def test_phase9_scraper_routes_mounted_when_fastapi_installed(self) -> None:
        if not importlib.util.find_spec("fastapi") or not importlib.util.find_spec("sqlalchemy"):
            self.skipTest("fastapi/sqlalchemy not installed in sandbox")
        from app.main import app

        paths = {getattr(route, "path", None) for route in app.routes} | set(app.openapi().get("paths", {}).keys())
        for expected in (
            "/api/v1/scrapers/status",
            "/api/v1/scrapers/run",
            "/api/v1/scrapers/signals",
            "/api/v1/scrapers/runs",
            "/api/v1/scrapers/translate",
            "/api/v1/scrapers/translate-batch",
            "/api/v1/exports/signals",
        ):
            self.assertIn(expected, paths)


if __name__ == "__main__":
    unittest.main()
