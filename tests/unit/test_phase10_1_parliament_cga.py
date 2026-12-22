"""Unit tests for GovConnect Phase 10.1: Parliamentary Q&A PDF Scraper (sansad.in) + Live CGA Monthly Accounts (cga.nic.in)."""

from __future__ import annotations

import json
import os
import sys
import unittest
from decimal import Decimal
from pathlib import Path

os.environ.setdefault("GOVCONNECT_OFFLINE_TRANSLATE", "1")

REPO_ROOT = Path(__file__).resolve().parents[2]
API_DIR = REPO_ROOT / "apps" / "api"
for p in (str(REPO_ROOT), str(API_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.connectors.provenance import (  # noqa: E402
    OFFICIAL_CGA_TAG,
    OFFICIAL_PARLIAMENT_QA_TAG,
    PROVENANCE_ESTIMATE,
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    classify_fiscal_collection_provenance,
    classify_fiscal_flow_provenance,
    classify_signal_provenance,
    classify_workforce_collection_provenance,
    classify_workforce_row_provenance,
)
from services.intelligence.rag_qa import synthesize_grounded_answer  # noqa: E402
from services.scrapers.cga_accounts import (  # noqa: E402
    _fallback_cga_accounts_items,
    extract_cga_monthly_metrics,
    parse_cga_html_items,
)
from services.scrapers.engine import enrich_and_scrub_signal  # noqa: E402
from services.scrapers.parliament_qa import (  # noqa: E402
    _fallback_parliament_qa_items,
    extract_parliament_qa_facts,
    parse_parliament_qa_html_items,
    parse_parliament_qa_json_items,
)
from services.scrapers.portals import SCRAPER_REGISTRY  # noqa: E402

SAMPLE_LS_HTML = """<html><body>
  <table>
    <tr>
      <td>1428</td>
      <td><a href="/getFile/loksabhaquestions/annex/183/AU1428.pdf">Unstarred Question No. 1428: Sanctioned strength of 14,78,500 and 2,48,895 posts are vacant in Indian Railways in Uttar Pradesh (Lucknow district)</a></td>
      <td>Ministry of Railways</td>
      <td>18-12-2026</td>
    </tr>
    <tr>
      <td>204</td>
      <td><a href="/getFile/loksabhaquestions/annex/183/AS204.pdf">Starred Question No. 204: 38 National Highway projects delayed under Bharatmala with cost overrun Rs. 12,400 crore in Maharashtra</a></td>
      <td>Ministry of Road Transport and Highways</td>
      <td>19-12-2026</td>
    </tr>
  </table>
</body></html>""".encode("utf-8")

SAMPLE_RS_JSON = json.dumps(
    {
        "listOfQuestions": [
            {
                "quesNo": "812",
                "type": "UNSTARRED",
                "subjects": "Pending MGNREGA wage dues of Rs. 6,420 crore in Bihar and West Bengal",
                "ministry": "Ministry of Rural Development",
                "dateOfAnswer": "20-12-2026",
                "answerText": "Rajya Sabha Unstarred Question No. 812 for FY2026-27: Pending MGNREGA dues stand at Rs. 6,420 crore with fund utilization of 84.5% across Patna district and Gaya district.",
                "questionsFilePath": "/getFile/annex/265/AU812.pdf",
            }
        ]
    }
).encode("utf-8")

SAMPLE_CGA_HTML = """<html><body>
  <h2>Union Government Accounts at a Glance — FY2026-27 (up to November 2026)</h2>
  <table>
    <tr><th>Item</th><th>BE 2026-27 (Rs Cr)</th><th>Actuals upto November 2026 (Rs Cr)</th><th>% of BE</th></tr>
    <tr><td>Total Receipts</td><td>36,51,547</td><td>22,10,400</td><td>60.53</td></tr>
    <tr><td>Tax Revenue (Net to Centre)</td><td>28,37,409</td><td>16,45,200</td><td>57.98</td></tr>
    <tr><td>Total Expenditure</td><td>53,47,315</td><td>30,92,500</td><td>57.83</td></tr>
    <tr><td>On Revenue Account</td><td>41,25,494</td><td>24,08,100</td><td>58.37</td></tr>
    <tr><td>On Capital Account</td><td>12,21,821</td><td>6,84,400</td><td>56.01</td></tr>
    <tr><td>Of which Interest Payments</td><td>14,03,972</td><td>7,90,100</td><td>56.28</td></tr>
    <tr><td>Fiscal Deficit</td><td>16,95,768</td><td>8,82,100</td><td>52.02</td></tr>
    <tr><td>Devolution of Share of Taxes to States</td><td>15,26,255</td><td>9,25,000</td><td>60.61</td></tr>
  </table>
</body></html>""".encode("utf-8")


class TestPhase101ParliamentAndCga(unittest.TestCase):
    def test_registry_includes_phase_10_1_scrapers(self) -> None:
        self.assertIn("sansad_parliament_qa", SCRAPER_REGISTRY)
        self.assertIn("cga_monthly_accounts", SCRAPER_REGISTRY)
        self.assertEqual(SCRAPER_REGISTRY["sansad_parliament_qa"].signal_type, "PARLIAMENT_QA")
        self.assertEqual(SCRAPER_REGISTRY["cga_monthly_accounts"].signal_type, "CGA_MONTHLY_ACTUAL")

    def test_parliament_qa_fact_extraction_vacancies_and_annexure_tables(self) -> None:
        text = (
            "LOK SABHA UNSTARRED QUESTION NO. 1428. Ministry of Railways. FY2026-27. "
            "State-wise vacancies in Aligarh district and Lucknow district of Uttar Pradesh."
        )
        tables = [
            [
                ["State / Zone", "Sanctioned", "Filled", "Vacant"],
                ["Northern Railway", "1,40,000", "1,12,000", "28,000"],
                ["North Central Railway", "60,000", "48,000", "12,000"],
            ]
        ]
        facts = extract_parliament_qa_facts(text, tables)
        self.assertEqual(facts["house"], "LOK_SABHA")
        self.assertEqual(facts["question_type"], "UNSTARRED")
        self.assertEqual(facts["question_no"], "1428")
        self.assertEqual(facts["ministry"], "Ministry of Railways")
        self.assertEqual(facts["fiscal_year"], "FY2026-27")
        self.assertIn("Uttar Pradesh", facts["states"])
        self.assertIn("Aligarh", facts["districts"])
        self.assertIn("Lucknow", facts["districts"])

        wf = facts["workforce_disclosure"]
        self.assertIsNotNone(wf)
        self.assertEqual(wf["sanctioned_strength"], 200000)
        self.assertEqual(wf["filled_strength"], 160000)
        self.assertEqual(wf["vacant_strength"], 40000)
        self.assertAlmostEqual(wf["vacancy_rate_pct"], 20.0, places=2)
        self.assertEqual(facts["severity"], "HIGH_IMPACT")

    def test_parliament_qa_html_and_json_parsers(self) -> None:
        html_items = parse_parliament_qa_html_items(
            SAMPLE_LS_HTML,
            "https://sansad.in",
            house_hint="LOK_SABHA",
            fetch_pdfs=False,
        )
        self.assertEqual(len(html_items), 2)
        first = enrich_and_scrub_signal(html_items[0])
        self.assertEqual(first.signal_type, "PARLIAMENT_QA")
        self.assertEqual(first.state, "Uttar Pradesh")
        self.assertEqual(first.metadata["data_provenance"], PROVENANCE_OFFICIAL)
        self.assertIsNotNone(first.metadata["workforce_disclosure"])
        self.assertEqual(first.metadata["workforce_disclosure"]["sanctioned_strength"], 1478500)
        self.assertEqual(first.metadata["workforce_disclosure"]["vacant_strength"], 248895)

        second = enrich_and_scrub_signal(html_items[1])
        self.assertEqual(second.amount_inr, Decimal("124000000000.00"))
        self.assertIsNotNone(second.metadata["highway_delays"])
        self.assertEqual(second.metadata["highway_delays"]["delayed_projects_count"], 38)

        json_items = parse_parliament_qa_json_items(SAMPLE_RS_JSON, house_hint="RAJYA_SABHA", fetch_pdfs=False)
        self.assertEqual(len(json_items), 1)
        rs = enrich_and_scrub_signal(json_items[0])
        self.assertEqual(rs.metadata["house"], "RAJYA_SABHA")
        self.assertEqual(rs.metadata["question_no"], "812")
        self.assertEqual(rs.amount_inr, Decimal("64200000000.00"))
        self.assertEqual(rs.metadata["scheme_dues"]["scheme_name"], "MGNREGA")
        self.assertAlmostEqual(rs.metadata["scheme_dues"]["utilization_pct"], 84.5, places=1)
        self.assertIn("Patna", rs.metadata["districts"])

    def test_cga_monthly_accounts_html_parser_and_metrics(self) -> None:
        items = parse_cga_html_items(SAMPLE_CGA_HTML, "https://cga.nic.in", fetch_pdfs=False)
        self.assertEqual(len(items), 1)
        sig = items[0]
        self.assertEqual(sig.signal_type, "CGA_MONTHLY_ACTUAL")
        self.assertEqual(sig.severity_or_tag, "FISCAL_ACTUAL")
        self.assertEqual(sig.metadata["data_provenance"], PROVENANCE_OFFICIAL)
        self.assertEqual(sig.metadata["fiscal_year"], "FY2026-27")
        self.assertEqual(sig.metadata["month_label"], "November")
        self.assertEqual(sig.metadata["period_code"], "YTD_NOV")

        m = sig.metadata["cga_metrics"]
        self.assertAlmostEqual(m["total_receipts"]["actual_cr"], 2210400.0)
        self.assertAlmostEqual(m["capital_expenditure"]["actual_cr"], 684400.0)
        self.assertAlmostEqual(m["capital_expenditure"]["pct_of_be"], 56.01, places=2)
        self.assertAlmostEqual(m["fiscal_deficit"]["actual_cr"], 882100.0)
        self.assertAlmostEqual(m["fiscal_deficit"]["pct_of_be"], 52.02, places=2)
        self.assertAlmostEqual(m["tax_devolution_to_states"]["actual_cr"], 925000.0)

    def test_cga_text_fallback_extraction(self) -> None:
        text = (
            "Monthly Accounts of Union Government for FY2026-27 up to October 2026\n"
            "Total Receipts 3651547 1950000 53.40\n"
            "Capital Expenditure 1221821 610000 49.93\n"
            "Fiscal Deficit 1695768 795000 46.88\n"
        )
        parsed = extract_cga_monthly_metrics(text)
        self.assertEqual(parsed["period_code"], "YTD_OCT")
        self.assertIn("capital_expenditure", parsed["metrics"])
        self.assertAlmostEqual(parsed["metrics"]["fiscal_deficit"]["pct_of_be"], 46.88, places=2)

    def test_dynamic_provenance_upgrade_from_estimate_to_official(self) -> None:
        # Curated Wave 5 / Wave 6 rows default to ESTIMATE
        self.assertEqual(classify_fiscal_flow_provenance(estimate_type="BUDGET_ESTIMATE", notes="Curated BE"), PROVENANCE_ESTIMATE)
        self.assertEqual(classify_workforce_row_provenance(notes="DoE PRU baseline"), PROVENANCE_ESTIMATE)

        # CGA Monthly Actuals flip FiscalFlow to OFFICIAL
        self.assertEqual(classify_fiscal_flow_provenance(estimate_type="CGA_MONTHLY_ACTUAL", notes=""), PROVENANCE_OFFICIAL)
        self.assertEqual(
            classify_fiscal_flow_provenance(estimate_type="BUDGET_ESTIMATE", notes=f"BE {OFFICIAL_CGA_TAG}: Nov FY2026-27]"),
            PROVENANCE_OFFICIAL,
        )
        self.assertEqual(
            classify_fiscal_collection_provenance([{"estimate_type": "BUDGET_ESTIMATE", "notes": "BE"}], has_cga_actuals=True),
            PROVENANCE_OFFICIAL,
        )

        # Parliamentary Q&A flips WorkforceStrength to OFFICIAL
        self.assertEqual(
            classify_workforce_row_provenance(notes=f"Baseline {OFFICIAL_PARLIAMENT_QA_TAG}: Lok Sabha Q.1428]"),
            PROVENANCE_OFFICIAL,
        )
        self.assertEqual(
            classify_workforce_collection_provenance([{"notes": "Baseline"}, {"notes": f"{OFFICIAL_PARLIAMENT_QA_TAG}: Q.1]"}]),
            PROVENANCE_OFFICIAL,
        )

    def test_fallbacks_are_strictly_tagged_sample_with_no_timestamp(self) -> None:
        for gen in (_fallback_parliament_qa_items, _fallback_cga_accounts_items):
            items = gen()
            self.assertGreater(len(items), 0)
            for it in items:
                self.assertIsNone(it.published_at)
                self.assertEqual(classify_signal_provenance(it.metadata, external_id=it.external_id), PROVENANCE_SAMPLE)

    def test_rag_qa_synthesizes_parliament_qa_and_cga_citations(self) -> None:
        hits = [
            {
                "entity_type": "SCRAPED_SIGNAL",
                "entity_id": "00000000-0000-0000-0000-000000000001",
                "title": "[PARLIAMENT_DISCLOSURE] [Lok Sabha Unstarred Q.1428] Indian Railways Vacancies",
                "hybrid_score": 0.85,
                "metadata": {
                    "signal_type": "PARLIAMENT_QA",
                    "question_no": "1428",
                    "state": "Uttar Pradesh",
                    "data_provenance": "OFFICIAL",
                },
            },
            {
                "entity_type": "SCRAPED_SIGNAL",
                "entity_id": "00000000-0000-0000-0000-000000000002",
                "title": "[FISCAL_ACTUAL] CGA Monthly Accounts FY2026-27 up to November",
                "hybrid_score": 0.78,
                "metadata": {
                    "signal_type": "CGA_MONTHLY_ACTUAL",
                    "state": "India",
                    "value_inr": "6844000000000.00",
                    "data_provenance": "OFFICIAL",
                },
            },
        ]
        res = synthesize_grounded_answer("What are Railways vacancies and Union Capex actuals?", hits)
        self.assertTrue(res["grounded"])
        self.assertIn("Parliamentary Q&A disclosure", res["answer"])
        self.assertIn("CGA monthly actual", res["answer"])
        self.assertIn("[1]", res["answer"])
        self.assertIn("[2]", res["answer"])
        self.assertEqual(len(res["citations"]), 2)
        self.assertEqual(res["citations"][0]["ref_no"], "1428")


    def test_cga_serial_numbered_html_table_extracts_metrics(self) -> None:
        html = """<html><body>
          <h2>UNION GOVERNMENT ACCOUNTS AT A GLANCE AS AT THE END OF AUGUST 2026 (2026-2027)</h2>
          <table>
            <tr><td>2.</td><td>Tax Revenue (Net) (Details)</td><td>2837409</td><td>810407</td><td>28.6%</td></tr>
            <tr><td>7.</td><td>Total Receipts (1+4)</td><td>3496409</td><td>1282709</td><td>36.7%</td></tr>
            <tr><td>12.</td><td>Total Expenditure (8+10)</td><td>5065345</td><td>1880862</td><td>37.1%</td></tr>
            <tr><td>13.</td><td>Fiscal Deficit (12-7)</td><td>1568936</td><td>598153</td><td>38.1%</td></tr>
          </table>
        </body></html>""".encode("utf-8")
        items = parse_cga_html_items(html, "https://cga.nic.in", page_url="https://cga.nic.in/MonthlyReport/Published/8/2026-2027.aspx", fetch_pdfs=False)
        self.assertGreaterEqual(len(items), 1)
        metrics = items[0].metadata["cga_metrics"]
        self.assertEqual(metrics["net_tax_revenue"]["actual_cr"], 810407.0)
        self.assertEqual(metrics["total_receipts"]["actual_cr"], 1282709.0)
        self.assertEqual(metrics["total_expenditure"]["actual_cr"], 1880862.0)
        self.assertEqual(metrics["fiscal_deficit"]["actual_cr"], 598153.0)

    def test_cga_detect_month_ignores_sidebar_links_and_detects_provisional(self) -> None:
        html = """<html><body>
          <nav>April,2026-2027 May,2026-2027 June,2026-2027 July,2026-2027 August,2026-2027 September,2026-2027 October,2026-2027</nav>
          <h2>UNION GOVERNMENT ACCOUNTS AT A GLANCE AS AT THE END OF AUGUST 2026 (2026-2027)</h2>
          <table>
            <tr><td>7</td><td>Total Receipts (1+4)</td><td></td><td>3651547</td><td>1367709</td><td>37.5%</td></tr>
            <tr><td>10</td><td>Capital Expenditure</td><td></td><td>1221821</td><td>509949</td><td>41.7%</td></tr>
            <tr><td>13</td><td>Fiscal Deficit (12-7)</td><td></td><td>1695768</td><td>710249</td><td>41.9%</td></tr>
          </table>
        </body></html>""".encode("utf-8")
        items = parse_cga_html_items(html, "https://cga.nic.in", page_url="https://cga.nic.in/MonthlyReport/Published/8/2026-2027.aspx", fetch_pdfs=False)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].metadata["month_label"], "August")
        self.assertEqual(items[0].metadata["period_code"], "YTD_AUG")
        self.assertEqual(items[0].metadata["cga_metrics"]["capital_expenditure"]["actual_cr"], 509949.0)

    def test_parliament_qa_extracts_vacancy_only_disclosure(self) -> None:
        facts = extract_parliament_qa_facts(
            "Lok Sabha Unstarred Question No. 3102. Ministry of Railways. FY2026-27. "
            "A total of 2,48,000 posts are vacant across Zonal Railways.",
            ministry_hint="Ministry of Railways",
        )
        self.assertIsNotNone(facts["workforce_disclosure"])
        self.assertEqual(facts["workforce_disclosure"]["vacant_strength"], 248000)
        self.assertEqual(facts["workforce_disclosure"]["ministry_or_state"], "Ministry of Railways")

    def test_cga_follows_writereaddata_iframe_for_live_tables(self) -> None:
        outer_html = b"""<html><body><iframe src="/writereaddata/MonthAccount/82026/DATA2627.htm?rand=123"></iframe></body></html>"""
        inner_html = """<html><body>
          <h2>UNION GOVERNMENT ACCOUNTS AT A GLANCE AS AT THE END OF AUGUST 2026 (2026-2027)</h2>
          <table>
            <tr><td>7</td><td>Total Receipts (1+4)</td><td></td><td>3651547</td><td>1367709</td><td>37.5%</td></tr>
            <tr><td>10</td><td>Capital Expenditure</td><td></td><td>1221821</td><td>509949</td><td>41.7%</td></tr>
            <tr><td>13</td><td>Fiscal Deficit (12-7)</td><td></td><td>1695768</td><td>710249</td><td>41.9%</td></tr>
          </table>
        </body></html>""".encode("utf-8")

        class _FakeResp:
            ok = True
            body = inner_html
            url = "https://cga.nic.in/writereaddata/MonthAccount/82026/DATA2627.htm?rand=123"

        class _FakeClient:
            def fetch(self, url: str, check_robots: bool = True):
                return _FakeResp()

        items = parse_cga_html_items(
            outer_html,
            "https://cga.nic.in",
            page_url="https://cga.nic.in/MonthlyReport/Published/8/2026-2027.aspx",
            client=_FakeClient(),  # type: ignore[arg-type]
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].metadata["feed"], "iframe_html")
        self.assertEqual(items[0].metadata["month_label"], "August")
        self.assertEqual(items[0].metadata["cga_metrics"]["fiscal_deficit"]["actual_cr"], 710249.0)

    def test_parliament_qa_ministry_normalization_and_multirow_header_table(self) -> None:
        tables = [
            [
                ["Sl. No.", "Name of University", "Professor", "", ""],
                ["", "", "Sanctioned", "Existing", "Vacant"],
                ["1", "Central University of South Bihar", "42", "28", "14"],
                ["2", "Mahatma Gandhi Central University", "36", "22", "14"],
            ]
        ]
        facts = extract_parliament_qa_facts(
            "Sanctioned and Vacant Posts of Professors in Central Universities in Bihar",
            tables,
            ministry_hint="EDUCATION",
        )
        self.assertEqual(facts["ministry"], "Ministry of Education")
        wf = facts["workforce_disclosure"]
        self.assertIsNotNone(wf)
        self.assertEqual(wf["sanctioned_strength"], 78)
        self.assertEqual(wf["filled_strength"], 50)
        self.assertEqual(wf["vacant_strength"], 28)

if __name__ == "__main__":
    unittest.main()
