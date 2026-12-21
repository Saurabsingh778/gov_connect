"""Unit tests for GovConnect Phase 7 & 7.2: Deep Public Money Flow (10-Year + Low-Level Drill-Down + Comparisons)."""

from __future__ import annotations

import importlib.util
import unittest

from services.connectors.sdk import registry
from services.connectors.wave5.money_flow_connector import (
    FISCAL_YEAR_HEADLINES,
    STATE_FC_SHARES,
    UnionBudgetMoneyFlowConnector,
    build_official_money_flow_dataset,
)


class TestPhase7PublicMoneyFlow(unittest.TestCase):
    def test_wave5_connector_is_registered_in_sdk(self) -> None:
        entry = registry.get("wave5_union_budget_money_flow")
        self.assertIsNotNone(entry)
        manifest, cls = entry
        self.assertEqual(manifest.source_code, "wave5_union_budget_money_flow")
        self.assertIs(cls, UnionBudgetMoneyFlowConnector)

    def test_ten_year_series_and_100_paise_balance(self) -> None:
        self.assertEqual(len(FISCAL_YEAR_HEADLINES), 10)
        self.assertIn("FY2017-18", FISCAL_YEAR_HEADLINES)
        self.assertIn("FY2026-27", FISCAL_YEAR_HEADLINES)

        data = build_official_money_flow_dataset()
        flows = data["fiscal_flows"]
        for fy in FISCAL_YEAR_HEADLINES:
            l1 = [f for f in flows if f["fiscal_year"] == fy and f["period"] == "ANNUAL" and f["depth_level"] == 1]
            inflow_share = round(sum(f["share_pct"] for f in l1 if f["flow_stage"] in ("EARNING", "BORROWING")), 1)
            outflow_share = round(sum(f["share_pct"] for f in l1 if f["flow_stage"] == "EXPENDITURE"), 1)
            self.assertAlmostEqual(inflow_share, 100.0, places=1, msg=f"{fy} inflow share != 100")
            self.assertAlmostEqual(outflow_share, 100.0, places=1, msg=f"{fy} outflow share != 100")

    def test_three_level_accounting_hierarchy_integrity(self) -> None:
        data = build_official_money_flow_dataset()
        fy27 = [f for f in data["fiscal_flows"] if f["fiscal_year"] == "FY2026-27" and f["period"] == "ANNUAL"]
        by_code = {f["flow_code"]: f for f in fy27}

        l1_codes = {f["flow_code"] for f in fy27 if f["depth_level"] == 1}
        l2_rows = [f for f in fy27 if f["depth_level"] == 2]
        l3_rows = [f for f in fy27 if f["depth_level"] == 3]

        self.assertGreaterEqual(len(l2_rows), 12)
        self.assertGreaterEqual(len(l3_rows), 25)

        for row in l2_rows:
            self.assertIn(row["parent_flow_code"], l1_codes, f"Orphan L2 node: {row['flow_code']}")
            self.assertTrue(row.get("demand_no"))
            self.assertTrue(row.get("ministry_name"))

        l2_codes = {f["flow_code"] for f in l2_rows}
        for row in l3_rows:
            self.assertIn(row["parent_flow_code"], l2_codes, f"Orphan L3 node: {row['flow_code']}")
            self.assertTrue(row.get("major_head_code"))

        # Verify specific official FY26-27 accounting heads
        self.assertIn("MH.4076.DEF_CAPEX", by_code)
        self.assertIn("MH.5054.NHAI", by_code)
        self.assertIn("MH.5002.RAIL_CAPEX", by_code)
        self.assertIn("MH.2215.JJM", by_code)

    def test_state_fiscal_transfers_cover_28_states_across_10_years(self) -> None:
        data = build_official_money_flow_dataset()
        transfers = data["state_fiscal_transfers"]
        self.assertEqual(len(STATE_FC_SHARES), 28)
        self.assertEqual(len(transfers), 280)

        # Verify 15th -> 16th FC share shift for Karnataka & Uttar Pradesh
        ka_26 = next(t for t in transfers if t["fiscal_year"] == "FY2025-26" and t["state"] == "Karnataka")
        ka_27 = next(t for t in transfers if t["fiscal_year"] == "FY2026-27" and t["state"] == "Karnataka")
        self.assertEqual(ka_26["fc_cycle"], "15TH_FC")
        self.assertEqual(ka_27["fc_cycle"], "16TH_FC")
        self.assertGreater(ka_27["devolution_share_pct"], ka_26["devolution_share_pct"])

    def test_wave5_connector_passes_canary_and_includes_loans_and_tranches(self) -> None:
        connector = UnionBudgetMoneyFlowConnector()
        result = connector.run()
        self.assertEqual(result["status"], "SUCCESS")
        self.assertGreaterEqual(result["records_normalized"], 600)
        for field, rate in result["canary_fill_rates"].items():
            self.assertGreaterEqual(rate, 0.95, f"Canary failed for {field}")
        self.assertGreaterEqual(result["metadata"]["debt_instruments"], 50)
        self.assertGreaterEqual(result["metadata"]["disbursement_tranches"], 40)
        self.assertEqual(result["metadata"]["state_fiscal_transfers"], 280)

    def test_quarterly_when_series_covers_q1_to_q4(self) -> None:
        data = build_official_money_flow_dataset()
        q_rows = [
            f for f in data["fiscal_flows"]
            if f["fiscal_year"] == "FY2026-27" and f["period"] in ("Q1", "Q2", "Q3", "Q4")
        ]
        periods = {f["period"] for f in q_rows}
        self.assertEqual(periods, {"Q1", "Q2", "Q3", "Q4"})

    def test_phase7_finance_routes_mounted_when_fastapi_installed(self) -> None:
        if not importlib.util.find_spec("fastapi") or not importlib.util.find_spec("sqlalchemy"):
            self.skipTest("fastapi/sqlalchemy not installed in sandbox")
        from app.main import app

        paths = {getattr(route, "path", None) for route in app.routes} | set(app.openapi().get("paths", {}).keys())
        for expected in (
            "/api/v1/finance/overview",
            "/api/v1/finance/history",
            "/api/v1/finance/drilldown",
            "/api/v1/finance/compare",
            "/api/v1/finance/states",
            "/api/v1/finance/timeline",
            "/api/v1/finance/loans",
            "/api/v1/finance/methods",
            "/api/v1/exports/finance",
        ):
            self.assertIn(expected, paths)


if __name__ == "__main__":
    unittest.main()
