"""Phase 10.4 Unit & API Tests: Live RBI Weekly SDL & G-Sec Borrowing Yields."""

from __future__ import annotations

import unittest
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.session import get_db
from app.main import app
from services.connectors.provenance import PROVENANCE_OFFICIAL, PROVENANCE_SAMPLE
from services.intelligence.watchlist_engine import match_record_to_filter, signal_to_watchlist_record
from services.scrapers.engine import FetchResponse, PoliteLiveScraper, enrich_and_scrub_signal
from services.scrapers.portals import SCRAPER_REGISTRY
from services.scrapers.rbi_yields import (
    _fallback_rbi_yield_items,
    compute_gsec_benchmark_and_spreads,
    derive_indian_fiscal_year,
    normalize_rbi_state_name,
    parse_rbi_auction_summary_html,
    parse_rbi_date,
    parse_rbi_full_auction_html,
    parse_rbi_sdl_yield_price_result_html,
    scrape_rbi_sdl_gsec_yields_live,
)


SAMPLE_RBI_SGS_FULL_RESULT_HTML = b"""
<html>
<body>
  <p>Date : Dec 01, 2026</p>
  <h2>State Government Securities - Full Auction Result</h2>
  <p>The result of the auction of State Government Securities held on December 01, 2026 is as under:</p>
  <table>
    <tr>
      <th></th>
      <th>ANDHRA PRADESH SGS 2036</th>
      <th>MAHARASHTRA SGS 2039</th>
      <th>UTTARPRADESH SGS 2038</th>
      <th>MADHYAPRADESH SGS 2036*</th>
    </tr>
    <tr>
      <td>Notified Amount</td>
      <td>1000</td>
      <td>2000</td>
      <td>1500</td>
      <td>500</td>
    </tr>
    <tr>
      <td>Tenor</td>
      <td>Re-issue of 7.51% ANDHRA SGS 2036 issued on 15-JUL-2026</td>
      <td>13-Years</td>
      <td>12 -Years</td>
      <td>10-Years</td>
    </tr>
    <tr>
      <td>Competitive Bids Received (ii) Amount</td>
      <td>3875</td>
      <td>6879.160</td>
      <td>5160</td>
      <td>3080</td>
    </tr>
    <tr>
      <td>Cut-off Yield (%)</td>
      <td>8.0497</td>
      <td>8.0856</td>
      <td>7.9889</td>
      <td>-</td>
    </tr>
    <tr>
      <td>Cut off Price (&#8377;)</td>
      <td>96.42</td>
      <td>96.40</td>
      <td>100.91</td>
      <td>-</td>
    </tr>
    <tr>
      <td>Competitive Bids Accepted (ii) Amount</td>
      <td>969.287</td>
      <td>1895.025</td>
      <td>1413.705</td>
      <td>-</td>
    </tr>
    <tr>
      <td>Non-Competitive Bids Accepted (ii) Amount</td>
      <td>30.713</td>
      <td>104.975</td>
      <td>86.295</td>
      <td>-</td>
    </tr>
    <tr>
      <td>Weighted Average Yield (%)</td>
      <td>8.0280</td>
      <td>8.0710</td>
      <td>7.9712</td>
      <td>-</td>
    </tr>
  </table>
</body>
</html>
"""

SAMPLE_RBI_GSEC_SUMMARY_HTML = b"""
<html>
<body>
  <p>Date : Dec 21, 2026</p>
  <h2>Auction of Government of India Dated Securities</h2>
  <table>
    <tr>
      <th>Sr No</th>
      <th>Security</th>
      <th>Date of Repayment</th>
      <th>Notified Amount (&#8377; Crore)</th>
      <th>Cut-off Yield (%)</th>
    </tr>
    <tr>
      <td>1</td>
      <td>6.20% GS 2029</td>
      <td>Aug 17, 2029</td>
      <td>9,000</td>
      <td>6.58</td>
    </tr>
    <tr>
      <td>2</td>
      <td>6.79% GS 2036</td>
      <td>Oct 07, 2036</td>
      <td>14,000</td>
      <td>6.94</td>
    </tr>
    <tr>
      <td>3</td>
      <td>7.63% GS 2056</td>
      <td>Sep 15, 2056</td>
      <td>9,000</td>
      <td>7.31</td>
    </tr>
    <tr>
      <td></td>
      <td>Total</td>
      <td></td>
      <td>32,000</td>
      <td></td>
    </tr>
  </table>
</body>
</html>
"""



SAMPLE_RBI_DEBT_MANAGER_INDEX_HTML = b"""
<html><body>
  <table>
    <tr><td>Dec 22, 2026</td><td><a href="FS_PressRelease.aspx?prid=64237&amp;fn=2757">Result of Yield/Price Based Auction of State Government Securities</a></td></tr>
    <tr><td>Dec 22, 2026</td><td><a href="BS_PressReleaseDisplay.aspx?prid=64237">Result of Yield/Price Based Auction of State Government Securities</a></td></tr>
    <tr><td>Dec 18, 2026</td><td><a href="FS_PressRelease.aspx?prid=64218&amp;fn=2757">Government Stock - Auction Results: Cut-off</a></td></tr>
    <tr><td>Dec 11, 2026</td><td><a href="FS_PressRelease.aspx?prid=64178&amp;fn=2757">Government Stock - Auction Results: Cut-off</a></td></tr>
  </table>
</body></html>
"""

SAMPLE_RBI_SDL_YIELD_PRICE_HTML = b"""
<html><body>
  <p>Date : Dec 22, 2026</p>
  <h2>Result of Yield/Price Based Auction of State Government Securities</h2>
  <table>
    <tr>
      <th>Sr. No</th>
      <th>State/UT</th>
      <th>Amount to be raised (&#8377; Crore)</th>
      <th>Amount Accepted (&#8377; Crore)</th>
      <th>Cut off Price (&#8377;)/ Yield (%)</th>
      <th>Tenor (Year)</th>
    </tr>
    <tr>
      <td>1</td>
      <td>Assam*</td>
      <td>750</td>
      <td>750</td>
      <td>97.77/7.9996</td>
      <td>Re-issue of 7.66% Assam SGS 2036, issued on June 17, 2026</td>
    </tr>
    <tr>
      <td>2</td>
      <td>Bihar</td>
      <td>1,500</td>
      <td>1,500</td>
      <td>8.05</td>
      <td>13</td>
    </tr>
    <tr>
      <td></td>
      <td></td>
      <td>1,500</td>
      <td>1,500</td>
      <td>8.09</td>
      <td>16</td>
    </tr>
    <tr>
      <td>3</td>
      <td>Jharkhand$</td>
      <td>500</td>
      <td>-</td>
      <td>-</td>
      <td>10</td>
    </tr>
    <tr>
      <td>4</td>
      <td>Karnataka</td>
      <td>2,000</td>
      <td>2,000</td>
      <td>8.00</td>
      <td>07</td>
    </tr>
    <tr>
      <td>5</td>
      <td>Uttar Pradesh</td>
      <td>1,500</td>
      <td>1,500</td>
      <td>100.71/8.0635</td>
      <td>Re-issue of 8.15% Uttar Pradesh SGS 2039, issued on Nov 10, 2026</td>
    </tr>
    <tr>
      <td></td>
      <td>Total</td>
      <td>7,750</td>
      <td>7,250</td>
      <td></td>
      <td></td>
    </tr>
    <tr>
      <td colspan="6">*Assam has exercised greenshoe option; $Jharkhand rejected all bids.</td>
    </tr>
  </table>
</body></html>
"""

SAMPLE_RBI_GSEC_CUTOFF_2031_HTML = b"""
<html><body>
  <p>Date : Dec 18, 2026</p>
  <h2>Government Stock - Auction Results: Cut-off</h2>
  <table>
    <tr>
      <th></th>
      <th>6.53% GS 2031</th>
      <th>7.71% GS 2066</th>
    </tr>
    <tr>
      <td>I. Notified Amount</td>
      <td>&#8377;19,000 crore</td>
      <td>&#8377;13,000 crore</td>
    </tr>
    <tr>
      <td>II. Cut off Price (&#8377;) / Implicit Yield at cut-off</td>
      <td>97.59/7.1378%</td>
      <td>99.38/7.7597%</td>
    </tr>
    <tr>
      <td>III. Amount accepted in the auction</td>
      <td>&#8377;19,000 crore</td>
      <td>&#8377;13,000 crore</td>
    </tr>
  </table>
</body></html>
"""

SAMPLE_RBI_GSEC_CUTOFF_2036_HTML = b"""
<html><body>
  <p>Date : Dec 11, 2026</p>
  <h2>Government Stock - Auction Results: Cut-off</h2>
  <table>
    <tr>
      <th></th>
      <th>New GS 2036</th>
    </tr>
    <tr>
      <td>I. Notified Amount</td>
      <td>&#8377;34,000 crore</td>
    </tr>
    <tr>
      <td>II. Cut off Yield</td>
      <td>7.21%</td>
    </tr>
    <tr>
      <td>III. Amount accepted in the auction</td>
      <td>&#8377;34,000 crore</td>
    </tr>
  </table>
</body></html>
"""


class _FakeScalarResult:
    def __init__(self, items):
        self._items = items

    def scalars(self):
        return self

    def all(self):
        return self._items


class _FakeAsyncSession:
    def __init__(self, responses):
        self._responses = list(responses)

    async def execute(self, _stmt):
        if not self._responses:
            return _FakeScalarResult([])
        return self._responses.pop(0)


class TestPhase104RbiYields(unittest.TestCase):
    def test_state_normalization_and_fiscal_year_derivation(self) -> None:
        self.assertEqual(normalize_rbi_state_name("UTTARPRADESH"), "Uttar Pradesh")
        self.assertEqual(normalize_rbi_state_name("TAMILNADU"), "Tamil Nadu")
        self.assertEqual(normalize_rbi_state_name("MADHYAPRADESH"), "Madhya Pradesh")
        self.assertEqual(normalize_rbi_state_name("WESTBENGAL"), "West Bengal")
        self.assertEqual(normalize_rbi_state_name("HIMACHAL PR"), "Himachal Pradesh")
        self.assertEqual(normalize_rbi_state_name("JAMMU AND KASHMIR"), "Jammu and Kashmir")
        self.assertEqual(normalize_rbi_state_name("NCT OF DELHI"), "Delhi")

        self.assertEqual(derive_indian_fiscal_year(date(2026, 12, 1)), "FY2026-27")
        self.assertEqual(derive_indian_fiscal_year(date(2027, 2, 15)), "FY2026-27")
        self.assertEqual(derive_indian_fiscal_year(date(2026, 4, 1)), "FY2026-27")
        self.assertEqual(derive_indian_fiscal_year(date(2026, 3, 31)), "FY2025-26")

        self.assertEqual(parse_rbi_date("Date : Dec 01, 2026"), date(2026, 12, 1))
        self.assertEqual(
            parse_rbi_date("auction of State Government Securities held on November 17, 2026 is as under:"),
            date(2026, 11, 17),
        )

    def test_parse_rbi_sgs_full_auction_html_and_spread_calculation(self) -> None:
        sgs_rows = parse_rbi_full_auction_html(
            SAMPLE_RBI_SGS_FULL_RESULT_HTML,
            source_url="https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64092",
        )
        self.assertEqual(len(sgs_rows), 4)

        by_state = {r.state: r for r in sgs_rows}
        self.assertIn("Andhra Pradesh", by_state)
        self.assertIn("Maharashtra", by_state)
        self.assertIn("Uttar Pradesh", by_state)
        self.assertIn("Madhya Pradesh", by_state)

        ap = by_state["Andhra Pradesh"]
        self.assertEqual(ap.instrument_category, "SDL")
        self.assertEqual(ap.auction_date, date(2026, 12, 1))
        self.assertEqual(ap.fiscal_year, "FY2026-27")
        self.assertEqual(ap.maturity_year, 2036)
        self.assertEqual(ap.tenor_years, 10)
        self.assertTrue(ap.is_reissue)
        self.assertAlmostEqual(ap.cut_off_yield_pct or 0.0, 8.0497, places=4)
        self.assertAlmostEqual(ap.weighted_avg_yield_pct or 0.0, 8.0280, places=4)
        self.assertEqual(ap.accepted_amount_cr, Decimal("1000"))
        self.assertAlmostEqual(ap.bid_cover_ratio or 0.0, 3.88, places=2)

        # Rejected tranche ("-") parses cleanly with None yield
        mp = by_state["Madhya Pradesh"]
        self.assertIsNone(mp.cut_off_yield_pct)
        self.assertEqual(mp.notified_amount_cr, Decimal("500"))

        # Combine with G-Sec summary table and compute 10Y benchmark & spreads
        gsec_rows = parse_rbi_auction_summary_html(
            SAMPLE_RBI_GSEC_SUMMARY_HTML,
            source_url="https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64231",
        )
        self.assertEqual(len(gsec_rows), 3)
        self.assertEqual(gsec_rows[1].security_name, "6.79% GS 2036")
        self.assertEqual(gsec_rows[1].tenor_years, 10)

        combined = sgs_rows + gsec_rows
        bench = compute_gsec_benchmark_and_spreads(combined)
        self.assertAlmostEqual(bench, 6.94, places=2)
        # AP yield 8.0497% vs 6.94% 10Y G-Sec -> +111.0 bps
        self.assertAlmostEqual(ap.spread_over_gsec_bps or 0.0, 111.0, places=1)
        self.assertAlmostEqual(gsec_rows[1].spread_over_gsec_bps or 0.0, 0.0, places=1)

    def test_live_scraper_discovers_rss_and_parses_rbi_tables(self) -> None:
        rss_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>State Government Securities - Full Auction Result</title>
            <link>https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64092</link>
          </item>
          <item>
            <title>Auction of Government of India Dated Securities</title>
            <link>https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64231</link>
          </item>
        </channel></rss>"""

        class _MockClient(PoliteLiveScraper):
            def fetch(self, url: str, **_kwargs) -> FetchResponse:
                if "pressreleases_rss.xml" in url:
                    return FetchResponse(url=url, status_code=200, body=rss_xml, ok=True)
                if "prid=64092" in url:
                    return FetchResponse(url=url, status_code=200, body=SAMPLE_RBI_SGS_FULL_RESULT_HTML, ok=True)
                if "prid=64231" in url:
                    return FetchResponse(url=url, status_code=200, body=SAMPLE_RBI_GSEC_SUMMARY_HTML, ok=True)
                return FetchResponse(url=url, status_code=404, body=b"", ok=False, error="HTTP 404")

        mode, status, signals, err = scrape_rbi_sdl_gsec_yields_live(_MockClient(), max_items=20)
        self.assertEqual(mode, "LIVE_HTTP")
        self.assertEqual(status, 200)
        self.assertIsNone(err)
        self.assertEqual(len(signals), 7)
        self.assertTrue(all(s.metadata["data_provenance"] == PROVENANCE_OFFICIAL for s in signals))

        # Check DPDP scrubbing & enrichment works cleanly
        enriched = enrich_and_scrub_signal(signals[0])
        self.assertEqual(enriched.signal_type, "SOVEREIGN_YIELD_AUCTION")
        self.assertEqual(enriched.metadata["data_provenance"], PROVENANCE_OFFICIAL)

    def test_fallback_provenance_and_registry_and_migration(self) -> None:
        self.assertIn("rbi_sdl_gsec_yields", SCRAPER_REGISTRY)
        self.assertEqual(SCRAPER_REGISTRY["rbi_sdl_gsec_yields"].signal_type, "SOVEREIGN_YIELD_AUCTION")

        fb = _fallback_rbi_yield_items()
        self.assertGreaterEqual(len(fb), 4)
        for item in fb:
            self.assertIsNone(item.published_at)
            self.assertTrue(item.metadata.get("is_sample"))
            self.assertEqual(item.metadata.get("data_provenance"), PROVENANCE_SAMPLE)

        mig_path = Path("apps/api/migrations/versions/0011_phase10_4_rbi_yields.py")
        self.assertTrue(mig_path.exists())
        mig_txt = mig_path.read_text()
        self.assertIn('revision = "0011_phase10_4_rbi_yields"', mig_txt)
        self.assertIn('down_revision = "0010_phase10_3_districts"', mig_txt)
        self.assertIn("sovereign_yield_auctions", mig_txt)

    def test_watchlist_min_spread_bps_filter(self) -> None:
        high_spread_sig = {
            "title": "RBI SDL Auction (Punjab): PUNJAB SGS 2041 @ 8.04% (+109 bps vs 10Y G-Sec)",
            "summary": "High state borrowing spread",
            "scraper_code": "rbi_sdl_gsec_yields",
            "signal_type": "SOVEREIGN_YIELD_AUCTION",
            "state": "Punjab",
            "severity_or_tag": "HIGH_YIELD_SPREAD",
            "raw_metadata_json": {
                "spread_over_gsec_bps": 109.0,
                "cut_off_yield_pct": 8.04,
            },
        }
        rec = signal_to_watchlist_record(high_spread_sig)
        ok, reason = match_record_to_filter(rec, "SCRAPED_SIGNAL", {"state": "Punjab", "min_spread_bps": 100})
        self.assertTrue(ok)
        self.assertIn("Spread>=100bps", reason)

        ok_low, _ = match_record_to_filter(rec, "SCRAPED_SIGNAL", {"min_spread_bps": 125})
        self.assertFalse(ok_low)

    def test_borrowing_yields_api_and_export_and_production_sample_guard(self) -> None:
        now_dt = date(2026, 12, 1)
        row_gsec = SimpleNamespace(
            auction_id=uuid.uuid4(),
            auction_ref_no="RBI-GSEC-2026-12-01-6-94-GS-2036",
            instrument_category="GSEC",
            security_name="6.94% GS 2036",
            state=None,
            fiscal_year="FY2026-27",
            auction_date=now_dt,
            maturity_year=2036,
            tenor_years=10,
            is_reissue=True,
            notified_amount_inr=Decimal("140000000000"),
            accepted_amount_inr=Decimal("140000000000"),
            cut_off_yield_pct=6.94,
            weighted_avg_yield_pct=6.93,
            cut_off_price_inr=100.0,
            benchmark_gsec_10y_yield_pct=6.94,
            spread_over_gsec_bps=0.0,
            bid_cover_ratio=2.8,
            source_url="https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64231",
            data_provenance=PROVENANCE_OFFICIAL,
        )
        row_sdl = SimpleNamespace(
            auction_id=uuid.uuid4(),
            auction_ref_no="RBI-SDL-2026-12-01-MAHARASHTRA-SGS-2039",
            instrument_category="SDL",
            security_name="MAHARASHTRA SGS 2039",
            state="Maharashtra",
            fiscal_year="FY2026-27",
            auction_date=now_dt,
            maturity_year=2039,
            tenor_years=13,
            is_reissue=False,
            notified_amount_inr=Decimal("20000000000"),
            accepted_amount_inr=Decimal("20000000000"),
            cut_off_yield_pct=8.0856,
            weighted_avg_yield_pct=8.0710,
            cut_off_price_inr=96.40,
            benchmark_gsec_10y_yield_pct=6.94,
            spread_over_gsec_bps=114.6,
            bid_cover_ratio=3.44,
            source_url="https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64092",
            data_provenance=PROVENANCE_OFFICIAL,
        )

        async def _override_db():
            yield _FakeAsyncSession([_FakeScalarResult([row_sdl, row_gsec])])

        app.dependency_overrides[get_db] = _override_db
        try:
            with TestClient(app) as client:
                resp = client.get("/api/v1/finance/borrowing-yields?fy=FY2026-27")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["data_provenance"], PROVENANCE_OFFICIAL)
                self.assertAlmostEqual(body["benchmark_10y_gsec_yield_pct"], 6.94, places=2)
                self.assertEqual(len(body["state_rankings"]), 1)
                self.assertEqual(body["state_rankings"][0]["state"], "Maharashtra")
                self.assertAlmostEqual(body["state_rankings"][0]["latest_spread_bps"], 114.6, places=1)
                self.assertEqual(len(body["recent_auctions"]), 2)

            async def _override_db_csv():
                yield _FakeAsyncSession([_FakeScalarResult([row_sdl])])

            app.dependency_overrides[get_db] = _override_db_csv
            with TestClient(app) as client:
                csv_resp = client.get("/api/v1/exports/borrowing-yields?format=csv")
                self.assertEqual(csv_resp.status_code, 200)
                self.assertIn("MAHARASHTRA SGS 2039", csv_resp.text)
                self.assertIn("114.6", csv_resp.text)

            # Production guard: empty result when only samples excluded
            async def _override_db_empty():
                yield _FakeAsyncSession([_FakeScalarResult([])])

            app.dependency_overrides[get_db] = _override_db_empty
            with patch.object(settings, "app_env", "production"):
                with TestClient(app) as client:
                    prod_resp = client.get("/api/v1/finance/borrowing-yields")
                    self.assertEqual(prod_resp.status_code, 200)
                    self.assertEqual(prod_resp.json()["total_auctions"], 0)
        finally:
            app.dependency_overrides.clear()



    def test_parse_rbi_sdl_yield_price_and_gsec_cutoff_tables(self) -> None:
        sdl_rows = parse_rbi_sdl_yield_price_result_html(
            SAMPLE_RBI_SDL_YIELD_PRICE_HTML,
            source_url="https://www.rbi.org.in/scripts/FS_PressRelease.aspx?prid=64237&fn=2757",
        )
        self.assertEqual(len(sdl_rows), 6)

        # Footnote symbol stripped + re-issue + price/yield slash cell
        assam = sdl_rows[0]
        self.assertEqual(assam.state, "Assam")
        self.assertTrue(assam.is_reissue)
        self.assertEqual(assam.maturity_year, 2036)
        self.assertEqual(assam.tenor_years, 10)
        self.assertAlmostEqual(assam.cut_off_price_inr or 0.0, 97.77, places=2)
        self.assertAlmostEqual(assam.cut_off_yield_pct or 0.0, 7.9996, places=4)

        # Continuation row inherits Bihar state cleanly
        bihar_1 = sdl_rows[1]
        bihar_2 = sdl_rows[2]
        self.assertEqual(bihar_1.state, "Bihar")
        self.assertEqual(bihar_1.maturity_year, 2039)
        self.assertEqual(bihar_2.state, "Bihar")
        self.assertEqual(bihar_2.tenor_years, 16)
        self.assertEqual(bihar_2.maturity_year, 2042)
        self.assertAlmostEqual(bihar_2.cut_off_yield_pct or 0.0, 8.09, places=2)

        # Rejected tranche ("-") parses with None yield and None accepted amount
        jharkhand = sdl_rows[3]
        self.assertEqual(jharkhand.state, "Jharkhand")
        self.assertIsNone(jharkhand.cut_off_yield_pct)
        self.assertIsNone(jharkhand.accepted_amount_cr)
        self.assertEqual(jharkhand.notified_amount_cr, Decimal("500"))

        # Leading-zero tenor "07" -> 7 years -> 2033
        karnataka = sdl_rows[4]
        self.assertEqual(karnataka.state, "Karnataka")
        self.assertEqual(karnataka.tenor_years, 7)
        self.assertEqual(karnataka.maturity_year, 2033)
        self.assertAlmostEqual(karnataka.cut_off_yield_pct or 0.0, 8.00, places=2)

        # G-Sec Cut-off table with combined price/yield slash cell & ₹X,XXX crore
        gsec_18 = parse_rbi_full_auction_html(
            SAMPLE_RBI_GSEC_CUTOFF_2031_HTML,
            source_url="https://www.rbi.org.in/scripts/FS_PressRelease.aspx?prid=64218&fn=2757",
        )
        self.assertEqual(len(gsec_18), 2)
        self.assertEqual(gsec_18[0].security_name, "6.53% GS 2031")
        self.assertEqual(gsec_18[0].accepted_amount_cr, Decimal("19000"))
        self.assertAlmostEqual(gsec_18[0].cut_off_price_inr or 0.0, 97.59, places=2)
        self.assertAlmostEqual(gsec_18[0].cut_off_yield_pct or 0.0, 7.1378, places=4)

        gsec_11 = parse_rbi_full_auction_html(
            SAMPLE_RBI_GSEC_CUTOFF_2036_HTML,
            source_url="https://www.rbi.org.in/scripts/FS_PressRelease.aspx?prid=64178&fn=2757",
        )
        self.assertEqual(len(gsec_11), 1)
        self.assertEqual(gsec_11[0].security_name, "New GS 2036")
        self.assertEqual(gsec_11[0].tenor_years, 10)
        self.assertAlmostEqual(gsec_11[0].cut_off_yield_pct or 0.0, 7.21, places=2)

    def test_live_scraper_discovers_debt_manager_index_and_computes_live_spreads(self) -> None:
        fetched_urls: list[str] = []

        class _MockDebtManagerClient(PoliteLiveScraper):
            def fetch(self, url: str, **_kwargs) -> FetchResponse:
                fetched_urls.append(url)
                if "fn=2757" in url and "prid=" not in url:
                    return FetchResponse(url=url, status_code=200, body=SAMPLE_RBI_DEBT_MANAGER_INDEX_HTML, ok=True)
                if "prid=64237" in url:
                    return FetchResponse(url=url, status_code=200, body=SAMPLE_RBI_SDL_YIELD_PRICE_HTML, ok=True)
                if "prid=64218" in url:
                    return FetchResponse(url=url, status_code=200, body=SAMPLE_RBI_GSEC_CUTOFF_2031_HTML, ok=True)
                if "prid=64178" in url:
                    return FetchResponse(url=url, status_code=200, body=SAMPLE_RBI_GSEC_CUTOFF_2036_HTML, ok=True)
                return FetchResponse(url=url, status_code=404, body=b"", ok=False, error="HTTP 404")

        mode, status, signals, err = scrape_rbi_sdl_gsec_yields_live(_MockDebtManagerClient(), max_items=30)
        self.assertEqual(mode, "LIVE_HTTP")
        self.assertEqual(status, 200)
        self.assertIsNone(err)
        # 3 G-Sec rows (prid=64218 + prid=64178) + 6 SDL rows (prid=64237) = 9 unique rows
        self.assertEqual(len(signals), 9)
        # Deduplication by prid prevents fetching prid=64237 twice
        self.assertEqual(sum(1 for u in fetched_urls if "prid=64237" in u), 1)
        # Live 10Y G-Sec benchmark is New GS 2036 @ 7.21%, so Assam @ 7.9996% -> +79.0 bps
        assam_sig = next(s for s in signals if s.state == "Assam")
        self.assertAlmostEqual(assam_sig.metadata["benchmark_gsec_10y_yield_pct"], 7.21, places=2)
        self.assertAlmostEqual(assam_sig.metadata["spread_over_gsec_bps"], 79.0, places=1)



    def test_nested_aspnet_tables_with_colspan_and_rowspan_parse_cleanly(self) -> None:
        nested_gsec_html = b"""
        <html><body>
        <table class="tablebg"><tr><td>
          <p>Date : Dec 18, 2026</p>
          <table class="tablebg">
            <tr>
              <td colspan="2"></td>
              <td>6.53% GS 2031</td>
              <td>7.71% GS 2066</td>
            </tr>
            <tr>
              <td>I.</td>
              <td>Notified Amount</td>
              <td>&#8377;19,000 crore</td>
              <td>&#8377;14,000 crore</td>
            </tr>
            <tr>
              <td>II.</td>
              <td>Cut off Price (&#8377;) / Implicit Yield at cut-off</td>
              <td>97.59/7.1378%</td>
              <td>99.38/7.7597%</td>
            </tr>
            <tr>
              <td>III.</td>
              <td>Amount accepted in the auction</td>
              <td>&#8377;19,000 crore</td>
              <td>&#8377;14,000 crore</td>
            </tr>
          </table>
        </td></tr></table>
        </body></html>
        """
        gsec_rows = parse_rbi_full_auction_html(
            nested_gsec_html,
            source_url="https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64218",
        )
        self.assertEqual(len(gsec_rows), 2)
        self.assertEqual(gsec_rows[0].security_name, "6.53% GS 2031")
        self.assertEqual(gsec_rows[0].accepted_amount_cr, Decimal("19000"))
        self.assertAlmostEqual(gsec_rows[0].cut_off_price_inr or 0.0, 97.59, places=2)
        self.assertAlmostEqual(gsec_rows[0].cut_off_yield_pct or 0.0, 7.1378, places=4)

        nested_sdl_html = b"""
        <html><body>
        <table class="tablebg"><tr><td>
          <p>Date : Dec 22, 2026</p>
          <table class="tablebg">
            <tr>
              <th>Sr. No</th>
              <th>State/UT</th>
              <th>Amount to be raised (&#8377; Crore)</th>
              <th>Amount Accepted (&#8377; Crore)</th>
              <th>Cut off Price (&#8377;)/ Yield (%)</th>
              <th>Tenor (Year)</th>
            </tr>
            <tr>
              <td rowspan="2">3.</td>
              <td rowspan="2">Chhattisgarh<sup>#</sup></td>
              <td>1000</td>
              <td>1000</td>
              <td>98.79/8.0387</td>
              <td>Re-issue of 7.88% Chhattisgarh SGS 2038, issued on September 16, 2026</td>
            </tr>
            <tr>
              <td>800</td>
              <td>501.058</td>
              <td>98.69/8.1197</td>
              <td>Re-issue of 7.99% Chhattisgarh SGS 2047, issued on September 16, 2026</td>
            </tr>
            <tr>
              <td colspan="2">Total</td>
              <td>1800</td>
              <td>1501.058</td>
              <td></td>
              <td></td>
            </tr>
          </table>
        </td></tr></table>
        </body></html>
        """
        sdl_rows = parse_rbi_full_auction_html(
            nested_sdl_html,
            source_url="https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=64237",
        )
        self.assertEqual(len(sdl_rows), 2)
        self.assertEqual(sdl_rows[0].state, "Chhattisgarh")
        self.assertEqual(sdl_rows[0].maturity_year, 2038)
        self.assertEqual(sdl_rows[1].state, "Chhattisgarh")
        self.assertEqual(sdl_rows[1].maturity_year, 2047)
        self.assertEqual(sdl_rows[1].accepted_amount_cr, Decimal("501.058"))


if __name__ == "__main__":
    unittest.main()
