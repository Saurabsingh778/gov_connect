"use client";

import Link from "next/link";
import React, { useEffect, useMemo, useState } from "react";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface FiscalFlowItem {
  flow_id: string;
  fiscal_year: string;
  period: string;
  estimate_type: string;
  flow_stage: string;
  flow_code: string | null;
  parent_flow_code: string | null;
  depth_level: number;
  demand_no: string | null;
  major_head_code: string | null;
  ministry_name: string | null;
  account_type: string | null;
  category: string;
  sub_category: string | null;
  method: string;
  state: string | null;
  amount_inr: string;
  share_pct: number | null;
  notes: string | null;
}

interface CgaMonthlyActualItem {
  flow_code: string | null;
  flow_stage: string;
  category: string;
  sub_category: string | null;
  period: string;
  budget_estimate_inr: string | null;
  actual_inr: string;
  pct_of_be: number | null;
  notes: string | null;
  data_provenance?: DataProvenance;
  cga_actuals?: CgaMonthlyActualsData | null;
}

interface CgaMonthlyActualsData {
  fiscal_year: string;
  latest_period: string | null;
  source_url: string | null;
  data_provenance?: DataProvenance;
  items: CgaMonthlyActualItem[];
}

interface OverviewData {
  fiscal_year: string;
  estimate_type: string;
  available_fiscal_years: string[];
  total_earnings_inr: string;
  total_borrowings_inr: string;
  total_expenditure_inr: string;
  capital_expenditure_inr: string;
  interest_payments_inr: string;
  transfers_to_states_inr: string;
  debt_to_gdp_pct: number;
  fiscal_deficit_gdp_pct: number;
  earnings_breakdown: FiscalFlowItem[];
  borrowing_breakdown: FiscalFlowItem[];
  expenditure_breakdown: FiscalFlowItem[];
  data_provenance?: DataProvenance;
  cga_actuals?: CgaMonthlyActualsData | null;
}

interface DrilldownNode {
  flow_code: string;
  parent_flow_code: string | null;
  depth_level: number;
  flow_stage: string;
  category: string;
  sub_category: string | null;
  ministry_name: string | null;
  demand_no: string | null;
  major_head_code: string | null;
  account_type: string | null;
  method: string;
  amount_inr: string;
  budget_estimate_inr: string | null;
  revised_estimate_inr: string | null;
  actual_inr: string | null;
  be_vs_re_pct: number | null;
  share_pct: number | null;
  notes: string | null;
  child_count: number;
  children: DrilldownNode[];
}

interface DrilldownData {
  fiscal_year: string;
  estimate_type: string;
  total_nodes: number;
  ministries: string[];
  roots: DrilldownNode[];
}

interface HistoryPoint {
  fiscal_year: string;
  estimate_type: string;
  total_expenditure_inr: string;
  revenue_expenditure_inr: string;
  capital_expenditure_inr: string;
  total_earnings_inr: string;
  total_borrowings_inr: string;
  interest_payments_inr: string;
  transfers_to_states_inr: string;
  fiscal_deficit_gdp_pct: number;
  debt_to_gdp_pct: number;
  capex_share_pct: number;
  interest_to_exp_pct: number;
}

interface HistoryData {
  years_count: number;
  start_fy: string;
  end_fy: string;
  series: HistoryPoint[];
}

interface ComparisonItem {
  flow_code: string;
  parent_flow_code: string | null;
  depth_level: number;
  flow_stage: string;
  category: string;
  sub_category: string | null;
  ministry_name: string | null;
  demand_no: string | null;
  major_head_code: string | null;
  account_type: string | null;
  method: string;
  base_amount_inr: string;
  compare_amount_inr: string;
  delta_inr: string;
  pct_change: number | null;
  cagr_pct: number | null;
  base_share_pct: number | null;
  compare_share_pct: number | null;
  share_shift_pp: number | null;
  budget_estimate_inr: string | null;
  revised_estimate_inr: string | null;
  actual_inr: string | null;
  be_to_re_slippage_pct: number | null;
}

interface ComparisonData {
  base_fy: string;
  compare_fy: string;
  years_apart: number;
  depth_level: number;
  base_total_expenditure_inr: string;
  compare_total_expenditure_inr: string;
  total_expenditure_delta_inr: string;
  total_expenditure_pct_change: number | null;
  base_capex_inr: string;
  compare_capex_inr: string;
  capex_pct_change: number | null;
  base_deficit_gdp_pct: number;
  compare_deficit_gdp_pct: number;
  items: ComparisonItem[];
}

interface StateTransferItem {
  state: string;
  fc_cycle: string;
  devolution_share_pct: number;
  compare_devolution_share_pct: number | null;
  share_shift_pp: number | null;
  tax_devolution_inr: string;
  fc_grants_inr: string;
  capex_loan_inr: string;
  total_transfer_inr: string;
  compare_total_transfer_inr: string | null;
  delta_inr: string | null;
  pct_change: number | null;
}

interface StateTransfersData {
  fiscal_year: string;
  compare_fy: string | null;
  fc_cycle: string;
  total_devolution_inr: string;
  total_grants_inr: string;
  total_capex_loans_inr: string;
  grand_total_inr: string;
  states: StateTransferItem[];
}

interface TimelinePoint {
  period: string;
  earnings_inr: string;
  borrowings_inr: string;
  expenditure_inr: string;
  capex_inr: string;
}

interface DebtInstrument {
  instrument_id: string;
  fiscal_year: string;
  instrument_code: string;
  lender_or_market: string;
  instrument_type: string;
  principal_inr: string;
  interest_rate_pct: number | null;
  maturity_year: number | null;
  purpose: string | null;
}

interface TrancheItem {
  tranche_id: string;
  fiscal_year: string;
  scheme_or_program: string;
  disbursement_method: string;
  state: string | null;
  release_quarter: string;
  sanctioned_inr: string;
  released_inr: string;
  utilized_inr: string;
  utilization_pct: number;
  beneficiary_or_scope: string | null;
}

interface SovereignYieldAuctionItem {
  auction_id: string;
  auction_ref_no: string;
  instrument_category: string;
  security_name: string;
  state: string | null;
  fiscal_year: string;
  auction_date: string | null;
  maturity_year: number | null;
  tenor_years: number | null;
  is_reissue: boolean;
  notified_amount_inr: string | null;
  accepted_amount_inr: string | null;
  cut_off_yield_pct: number | null;
  weighted_avg_yield_pct: number | null;
  cut_off_price_inr: number | null;
  benchmark_gsec_10y_yield_pct: number | null;
  spread_over_gsec_bps: number | null;
  bid_cover_ratio: number | null;
  source_url: string | null;
  data_provenance?: DataProvenance;
}

interface StateYieldSummaryItem {
  state: string;
  latest_auction_date: string | null;
  auction_count: number;
  total_accepted_inr: string;
  latest_cut_off_yield_pct: number | null;
  avg_cut_off_yield_pct: number | null;
  latest_spread_bps: number | null;
  avg_spread_bps: number | null;
  avg_tenor_years: number | null;
  data_provenance?: DataProvenance;
}

interface BorrowingYieldsData {
  fiscal_year: string | null;
  benchmark_10y_gsec_yield_pct: number | null;
  latest_auction_date: string | null;
  total_auctions: number;
  total_sdl_accepted_inr: string;
  total_gsec_accepted_inr: string;
  avg_sdl_yield_pct: number | null;
  avg_sdl_spread_bps: number | null;
  source_url: string;
  data_provenance?: DataProvenance;
  state_rankings: StateYieldSummaryItem[];
  recent_auctions: SovereignYieldAuctionItem[];
}

const CRORE = 1e7;
const LAKH_CRORE = 1e12;

function toNum(v: string | number | null | undefined): number {
  if (v === null || v === undefined || v === "") return 0;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : 0;
}

function fmtLakhCr(v: string | number | null | undefined): string {
  const n = toNum(v);
  const abs = Math.abs(n);
  const sign = n < 0 ? "-" : "";
  if (abs >= LAKH_CRORE) return `${sign}₹${(abs / LAKH_CRORE).toFixed(2)}L Cr`;
  return `${sign}₹${Math.round(abs / CRORE).toLocaleString("en-IN")} Cr`;
}

function fmtCr(v: string | number | null | undefined): string {
  const n = toNum(v);
  const sign = n < 0 ? "-" : "";
  return `${sign}₹${Math.round(Math.abs(n) / CRORE).toLocaleString("en-IN")} Cr`;
}

function acctBadge(acct: string | null): string {
  if (acct === "CAPITAL") return "bg-indigo-100 text-indigo-800 border-indigo-200";
  if (acct === "LOANS_AND_ADVANCES") return "bg-amber-100 text-amber-800 border-amber-200";
  if (acct === "DEBT_RECEIPT") return "bg-rose-100 text-rose-800 border-rose-200";
  return "bg-slate-100 text-slate-700 border-slate-200";
}

type ActiveTab = "drilldown" | "history" | "compare" | "states" | "yields";

export default function MoneyFlowPage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("drilldown");
  const [fy, setFy] = useState<string>("FY2026-27");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Core data states
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [drilldown, setDrilldown] = useState<DrilldownData | null>(null);
  const [timeline, setTimeline] = useState<TimelinePoint[]>([]);
  const [loans, setLoans] = useState<DebtInstrument[]>([]);
  const [tranches, setTranches] = useState<TrancheItem[]>([]);
  const [history, setHistory] = useState<HistoryData | null>(null);
  const [statesData, setStatesData] = useState<StateTransfersData | null>(null);
  const [yieldsData, setYieldsData] = useState<BorrowingYieldsData | null>(null);
  const [yieldCategoryFilter, setYieldCategoryFilter] = useState<"ALL" | "SDL" | "GSEC">("ALL");

  // Drilldown interactive state
  const [expandedCodes, setExpandedCodes] = useState<Record<string, boolean>>({
    "OUTFLOW.CENTRAL_SCHEMES": true,
    "OUTFLOW.DEFENCE": true,
    "DEMAND.DEFENCE": true,
    "DEMAND.MORTH": true,
  });
  const [selectedPoolCode, setSelectedPoolCode] = useState<string | null>(null);
  const [drillSearch, setDrillSearch] = useState<string>("");
  const [acctFilter, setAcctFilter] = useState<string>("ALL");

  // Comparison interactive state
  const [baseFy, setBaseFy] = useState<string>("FY2017-18");
  const [compareFy, setCompareFy] = useState<string>("FY2026-27");
  const [compareLevel, setCompareLevel] = useState<number>(2);
  const [compareSort, setCompareSort] = useState<"compare" | "delta" | "pct">("compare");
  const [compareSearch, setCompareSearch] = useState<string>("");
  const [comparison, setComparison] = useState<ComparisonData | null>(null);

  // States comparison state
  const [stateCompareFy, setStateCompareFy] = useState<string>("FY2025-26");
  const [stateSearch, setStateSearch] = useState<string>("");

  // History interactive metric
  const [historyMetric, setHistoryMetric] = useState<
    "total_expenditure_inr" | "capital_expenditure_inr" | "total_borrowings_inr" | "interest_payments_inr" | "transfers_to_states_inr"
  >("total_expenditure_inr");

  // Load FY-scoped overview + drilldown + timeline + loans + tranches
  useEffect(() => {
    let cancelled = false;
    async function loadPrimary() {
      setLoading(true);
      setError(null);
      try {
        const [ovRes, drRes, tlRes, lnRes, mtRes, yldRes] = await Promise.all([
          fetch(`${API_BASE}/finance/overview?fy=${encodeURIComponent(fy)}`),
          fetch(`${API_BASE}/finance/drilldown?fy=${encodeURIComponent(fy)}`),
          fetch(`${API_BASE}/finance/timeline?fy=${encodeURIComponent(fy)}`),
          fetch(`${API_BASE}/finance/loans?fy=${encodeURIComponent(fy)}`),
          fetch(`${API_BASE}/finance/methods?fy=${encodeURIComponent(fy)}`),
          fetch(`${API_BASE}/finance/borrowing-yields`),
        ]);
        if (!ovRes.ok) throw new Error(`Overview API failed (${ovRes.status})`);
        const [ovJson, drJson, tlJson, lnJson, mtJson, yldJson] = await Promise.all([
          ovRes.json(),
          drRes.ok ? drRes.json() : null,
          tlRes.ok ? tlRes.json() : { points: [] },
          lnRes.ok ? lnRes.json() : [],
          mtRes.ok ? mtRes.json() : { tranches: [] },
          yldRes.ok ? yldRes.json() : null,
        ]);
        if (!cancelled) {
          setOverview(ovJson);
          setDrilldown(drJson);
          setTimeline(tlJson.points || []);
          setLoans(lnJson || []);
          setTranches(mtJson.tranches || []);
          setYieldsData(yldJson);
        }
      } catch (e: unknown) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "Failed to load money flow data");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    loadPrimary();
    return () => {
      cancelled = true;
    };
  }, [fy]);

  // Load 10-year history once
  useEffect(() => {
    fetch(`${API_BASE}/finance/history`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setHistory(d))
      .catch(() => {});
  }, []);

  // Load comparison whenever baseFy / compareFy / compareLevel changes
  useEffect(() => {
    fetch(
      `${API_BASE}/finance/compare?base_fy=${encodeURIComponent(baseFy)}&compare_fy=${encodeURIComponent(compareFy)}&depth_level=${compareLevel}`
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setComparison(d))
      .catch(() => {});
  }, [baseFy, compareFy, compareLevel]);

  // Load 28-state transfers whenever fy or stateCompareFy changes
  useEffect(() => {
    fetch(
      `${API_BASE}/finance/states?fy=${encodeURIComponent(fy)}&compare_fy=${encodeURIComponent(stateCompareFy)}`
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setStatesData(d))
      .catch(() => {});
  }, [fy, stateCompareFy]);

  const availableYears = overview?.available_fiscal_years?.length
    ? overview.available_fiscal_years
    : [
        "FY2026-27",
        "FY2025-26",
        "FY2024-25",
        "FY2023-24",
        "FY2022-23",
        "FY2021-22",
        "FY2020-21",
        "FY2019-20",
        "FY2018-19",
        "FY2017-18",
      ];

  const toggleExpand = (code: string) => {
    setExpandedCodes((prev) => ({ ...prev, [code]: !prev[code] }));
  };

  // Filtered low-level drilldown roots (outflows with children first)
  const filteredRoots = useMemo(() => {
    if (!drilldown?.roots) return [];
    const q = drillSearch.trim().toLowerCase();

    const matchesNode = (n: DrilldownNode): boolean => {
      const textOk =
        !q ||
        n.category.toLowerCase().includes(q) ||
        (n.ministry_name || "").toLowerCase().includes(q) ||
        (n.demand_no || "").toLowerCase().includes(q) ||
        (n.major_head_code || "").toLowerCase().includes(q) ||
        (n.notes || "").toLowerCase().includes(q);
      const acctOk = acctFilter === "ALL" || (n.account_type || "").toUpperCase() === acctFilter;
      if (textOk && acctOk) return true;
      return n.children.some(matchesNode);
    };

    return drilldown.roots
      .filter((r) => r.flow_stage === "EXPENDITURE")
      .filter((r) => !selectedPoolCode || r.flow_code === selectedPoolCode)
      .filter(matchesNode);
  }, [drilldown, drillSearch, acctFilter, selectedPoolCode]);

  // Sorted & filtered comparison items
  const sortedCompareItems = useMemo(() => {
    if (!comparison?.items) return [];
    const q = compareSearch.trim().toLowerCase();
    const list = comparison.items.filter(
      (i) =>
        !q ||
        i.category.toLowerCase().includes(q) ||
        (i.ministry_name || "").toLowerCase().includes(q) ||
        (i.major_head_code || "").toLowerCase().includes(q) ||
        (i.demand_no || "").toLowerCase().includes(q)
    );
    return [...list].sort((a, b) => {
      if (compareSort === "delta") return toNum(b.delta_inr) - toNum(a.delta_inr);
      if (compareSort === "pct") return (b.pct_change ?? -999) - (a.pct_change ?? -999);
      return toNum(b.compare_amount_inr) - toNum(a.compare_amount_inr);
    });
  }, [comparison, compareSearch, compareSort]);

  const filteredStates = useMemo(() => {
    if (!statesData?.states) return [];
    const q = stateSearch.trim().toLowerCase();
    return statesData.states.filter((s) => !q || s.state.toLowerCase().includes(q));
  }, [statesData, stateSearch]);

  // SVG Sankey Ribbon Coordinates (Left Inflows -> Center CFI -> Right Outflows)
  const sankeyData = useMemo(() => {
    if (!overview) return null;
    const leftNodes = [...overview.earnings_breakdown, ...overview.borrowing_breakdown].slice(0, 8);
    const rightNodes = overview.expenditure_breakdown.slice(0, 9);
    const maxL = Math.max(1, ...leftNodes.map((n) => toNum(n.amount_inr)));
    const maxR = Math.max(1, ...rightNodes.map((n) => toNum(n.amount_inr)));
    return { leftNodes, rightNodes, maxL, maxR };
  }, [overview]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8">
        {/* Header */}
        <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-800">
                <span>Phase 7.2 Deep Fiscal Ledger</span>
                <span>•</span>
                <span>10-Year Series (FY2017-18 – FY2026-27)</span>
              </div>
              <ProvenanceBadge provenance={overview?.data_provenance || "ESTIMATE"} size="sm" />
            </div>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Follow the Rupee — Deep Public Money Flow Explorer
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Drill from Union Receipts &amp; Sovereign Loans down to{" "}
              <span className="font-semibold text-slate-800">
                Demands for Grants, Major Head Accounting Codes (MH 4076, 5054, 5002, 2505…)
              </span>
              , BE-vs-RE slippage, 28-State 16th FC Devolution, and interactive 10-year flow comparisons.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Active Year
            </label>
            <select
              value={fy}
              onChange={(e) => setFy(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-800 shadow-sm focus:border-indigo-500 focus:outline-none"
            >
              {availableYears.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
            <a
              href={`${API_BASE}/exports/finance?format=csv`}
              className="rounded-lg bg-slate-900 px-3.5 py-2 text-sm font-semibold text-white shadow-sm hover:bg-slate-800"
            >
              Export 10-Yr CSV
            </a>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="mb-6 flex flex-wrap gap-2 border-b border-slate-200 pb-3">
          {[
            { id: "drilldown", label: "1. Interactive Flow & Low-Level Drill-Down" },
            { id: "history", label: "2. 10-Year Trends (FY17–FY27)" },
            { id: "compare", label: "3. Compare Any Two Years" },
            { id: "states", label: "4. 28 States (14th→16th FC) & Debt" },
            { id: "yields", label: "5. RBI Borrowing Yields (SDL & G-Sec)" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as ActiveTab)}
              className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
                activeTab === tab.id
                  ? "bg-indigo-600 text-white shadow-sm"
                  : "bg-white text-slate-700 border border-slate-200 hover:bg-slate-100"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Phase 10.1 Live CGA Monthly Accounts Actuals Strip (cga.nic.in) */}
        {overview?.cga_actuals && overview.cga_actuals.items.length > 0 && (
          <div className="mb-6 rounded-2xl border border-emerald-200 bg-gradient-to-r from-emerald-50/90 via-white to-sky-50/70 p-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-emerald-800">
                  Live CGA Monthly Accounts Actuals ({overview.cga_actuals.latest_period || "YTD"})
                </span>
                <ProvenanceBadge provenance={overview.cga_actuals.data_provenance || "OFFICIAL"} size="sm" />
              </div>
              {overview.cga_actuals.source_url && (
                <a
                  href={overview.cga_actuals.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs font-semibold text-emerald-700 hover:underline"
                >
                  Source: cga.nic.in ↗
                </a>
              )}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {overview.cga_actuals.items.slice(0, 4).map((item, idx) => (
                <div
                  key={`${item.flow_code || item.category}-${idx}`}
                  className="rounded-xl border border-slate-200/80 bg-white px-3.5 py-2.5 shadow-xs"
                >
                  <div className="text-[11px] font-semibold text-slate-500 truncate" title={item.category}>
                    {item.category.replace(" (CGA YTD Actual)", "")}
                  </div>
                  <div className="mt-1 flex items-baseline justify-between gap-2">
                    <span className="text-base font-bold text-slate-900">{fmtLakhCr(item.actual_inr)}</span>
                    {item.pct_of_be !== null && (
                      <span className="text-xs font-semibold text-emerald-700">
                        {item.pct_of_be.toFixed(1)}% BE
                      </span>
                    )}
                  </div>
                  {item.pct_of_be !== null && (
                    <div className="mt-1.5 h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-emerald-500"
                        style={{ width: `${Math.min(100, Math.max(0, item.pct_of_be))}%` }}
                      />
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}


        {error && (
          <div className="mb-6 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            {error} — Ensure the FastAPI server is running and{" "}
            <code className="font-mono">make migrate &amp;&amp; make wave5</code> has been executed.
          </div>
        )}

        {/* Headline KPI Strip */}
        {overview && (
          <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Total Expenditure ({overview.fiscal_year})</div>
              <div className="mt-1 text-xl font-bold text-slate-900">{fmtLakhCr(overview.total_expenditure_inr)}</div>
              <div className="mt-0.5 text-[11px] font-medium text-slate-500">{overview.estimate_type.replace("_", " ")}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Capital Expenditure</div>
              <div className="mt-1 text-xl font-bold text-indigo-700">{fmtLakhCr(overview.capital_expenditure_inr)}</div>
              <div className="mt-0.5 text-[11px] font-medium text-indigo-600">
                {((toNum(overview.capital_expenditure_inr) / Math.max(1, toNum(overview.total_expenditure_inr))) * 100).toFixed(1)}% of Budget
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Borrowings (Fiscal Deficit)</div>
              <div className="mt-1 text-xl font-bold text-amber-700">{fmtLakhCr(overview.total_borrowings_inr)}</div>
              <div className="mt-0.5 text-[11px] font-medium text-amber-600">{overview.fiscal_deficit_gdp_pct}% of GDP</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Interest Payments</div>
              <div className="mt-1 text-xl font-bold text-rose-700">{fmtLakhCr(overview.interest_payments_inr)}</div>
              <div className="mt-0.5 text-[11px] font-medium text-rose-600">
                {((toNum(overview.interest_payments_inr) / Math.max(1, toNum(overview.total_expenditure_inr))) * 100).toFixed(1)}% of Spend
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Transfers to States</div>
              <div className="mt-1 text-xl font-bold text-teal-700">{fmtLakhCr(overview.transfers_to_states_inr)}</div>
              <div className="mt-0.5 text-[11px] font-medium text-teal-600">Tax Devolution + Grants + Loans</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Union Debt-to-GDP</div>
              <div className="mt-1 text-xl font-bold text-slate-900">{overview.debt_to_gdp_pct}%</div>
              <div className="mt-0.5 text-[11px] font-medium text-slate-500">Target: 50% by FY31</div>
            </div>
          </div>
        )}

        {/* TAB 1: INTERACTIVE SANKEY FLOW + LOW-LEVEL 3-TIER DRILLDOWN */}
        {activeTab === "drilldown" && (
          <div className="space-y-6">
            {/* Interactive Proportional Flow SVG */}
            {sankeyData && (
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-bold text-slate-900">
                      Interactive Proportional Flow Graph ({fy})
                    </h2>
                    <p className="text-xs text-slate-500">
                      Click any right-hand Outflow Pool to filter &amp; drill down into its Ministries, Demands for Grants, and Major Head codes below.
                    </p>
                  </div>
                  {selectedPoolCode && (
                    <button
                      onClick={() => setSelectedPoolCode(null)}
                      className="rounded-md bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                    >
                      Clear Pool Filter ({selectedPoolCode}) ×
                    </button>
                  )}
                </div>

                <div className="overflow-x-auto">
                  <svg viewBox="0 0 1120 390" className="w-full min-w-[760px]">
                    {/* Center Hub: Consolidated Fund of India */}
                    <rect x="465" y="36" width="190" height="318" rx="14" fill="#0f172a" />
                    <text x="560" y="176" textAnchor="middle" fill="#f8fafc" fontSize="14" fontWeight="700">
                      Consolidated Fund
                    </text>
                    <text x="560" y="196" textAnchor="middle" fill="#94a3b8" fontSize="12">
                      of India ({fy})
                    </text>
                    <text x="560" y="220" textAnchor="middle" fill="#38bdf8" fontSize="13" fontWeight="700">
                      {fmtLakhCr(overview?.total_expenditure_inr)}
                    </text>

                    {/* Left Inflows (Earnings + Borrowings) */}
                    {sankeyData.leftNodes.map((n, idx) => {
                      const y = 26 + idx * 44;
                      const strokeW = Math.max(3, (toNum(n.amount_inr) / sankeyData.maxL) * 20);
                      const isBorrow = n.flow_stage === "BORROWING";
                      const strokeColor = isBorrow ? "#f59e0b" : "#10b981";
                      const targetY = 60 + idx * 38;
                      return (
                        <g key={n.flow_id}>
                          <path
                            d={`M 270 ${y + 14} C 365 ${y + 14}, 375 ${targetY}, 465 ${targetY}`}
                            fill="none"
                            stroke={strokeColor}
                            strokeWidth={strokeW}
                            strokeOpacity={0.35}
                          />
                          <rect
                            x="10"
                            y={y}
                            width="260"
                            height="32"
                            rx="7"
                            fill={isBorrow ? "#fffbeb" : "#ecfdf5"}
                            stroke={strokeColor}
                            strokeWidth="1"
                          />
                          <text x="20" y={y + 14} fill="#0f172a" fontSize="11" fontWeight="600">
                            {n.category.slice(0, 26)}
                          </text>
                          <text x="20" y={y + 26} fill="#475569" fontSize="10">
                            {fmtLakhCr(n.amount_inr)} ({n.share_pct ?? 0}p)
                          </text>
                        </g>
                      );
                    })}

                    {/* Right Outflows (Clickable to drill down) */}
                    {sankeyData.rightNodes.map((n, idx) => {
                      const y = 18 + idx * 40;
                      const strokeW = Math.max(3, (toNum(n.amount_inr) / sankeyData.maxR) * 20);
                      const active = selectedPoolCode === n.flow_code;
                      const srcY = 55 + idx * 34;
                      const strokeColor = active ? "#4f46e5" : "#6366f1";
                      return (
                        <g
                          key={n.flow_id}
                          onClick={() => {
                            const code = n.flow_code || null;
                            setSelectedPoolCode((prev) => (prev === code ? null : code));
                            if (code) setExpandedCodes((prev) => ({ ...prev, [code]: true }));
                          }}
                          style={{ cursor: "pointer" }}
                        >
                          <path
                            d={`M 655 ${srcY} C 745 ${srcY}, 755 ${y + 14}, 840 ${y + 14}`}
                            fill="none"
                            stroke={strokeColor}
                            strokeWidth={strokeW}
                            strokeOpacity={active ? 0.8 : 0.35}
                          />
                          <rect
                            x="840"
                            y={y}
                            width="270"
                            height="32"
                            rx="7"
                            fill={active ? "#eef2ff" : "#ffffff"}
                            stroke={active ? "#4f46e5" : "#cbd5e1"}
                            strokeWidth={active ? "2" : "1"}
                          />
                          <text x="850" y={y + 14} fill="#0f172a" fontSize="11" fontWeight="600">
                            {n.category.slice(0, 28)}
                          </text>
                          <text x="850" y={y + 26} fill="#475569" fontSize="10">
                            {fmtLakhCr(n.amount_inr)} ({n.share_pct ?? 0}p) • Click to drill →
                          </text>
                        </g>
                      );
                    })}
                  </svg>
                </div>
              </div>
            )}

            {/* Low-Level 3-Tier Accounting Ledger */}
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    Low-Level Accounting Ledger: Pool → Ministry / Demand for Grant → Major Head Code
                  </h2>
                  <p className="text-xs text-slate-500">
                    {drilldown?.total_nodes ?? 0} hierarchical nodes loaded for {fy}. Click any row to expand or collapse sub-heads.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={drillSearch}
                    onChange={(e) => setDrillSearch(e.target.value)}
                    placeholder="Search Ministry, Demand No, MH 4076, scheme..."
                    className="w-64 rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
                  />
                  {["ALL", "CAPITAL", "REVENUE", "LOANS_AND_ADVANCES"].map((at) => (
                    <button
                      key={at}
                      onClick={() => setAcctFilter(at)}
                      className={`rounded-md px-2.5 py-1.5 text-xs font-semibold ${
                        acctFilter === at
                          ? "bg-slate-900 text-white"
                          : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                      }`}
                    >
                      {at === "LOANS_AND_ADVANCES" ? "LOANS" : at}
                    </button>
                  ))}
                </div>
              </div>

              {loading ? (
                <div className="py-12 text-center text-sm text-slate-500">Loading low-level accounting ledger…</div>
              ) : (
                <div className="space-y-3">
                  {filteredRoots.map((pool) => {
                    const isOpen = !!expandedCodes[pool.flow_code] || !!drillSearch || !!selectedPoolCode;
                    return (
                      <div key={pool.flow_code} className="overflow-hidden rounded-xl border border-slate-200">
                        {/* Level 1 Pool Row */}
                        <button
                          onClick={() => toggleExpand(pool.flow_code)}
                          className="flex w-full items-center justify-between bg-slate-50 px-4 py-3 text-left hover:bg-slate-100"
                        >
                          <div className="flex items-center gap-3">
                            <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-indigo-100 text-xs font-bold text-indigo-800">
                              {isOpen ? "−" : "+"}
                            </span>
                            <div>
                              <div className="text-sm font-bold text-slate-900">{pool.category}</div>
                              <div className="text-xs text-slate-500">
                                {pool.sub_category} • {pool.child_count} Ministries / Demands
                              </div>
                            </div>
                          </div>
                          <div className="text-right">
                            <div className="text-sm font-bold text-slate-900">{fmtLakhCr(pool.amount_inr)}</div>
                            <div className="text-[11px] text-slate-500">
                              {pool.share_pct ?? 0}p of Rupee • {pool.method}
                            </div>
                          </div>
                        </button>

                        {/* Level 2 Ministries / Demands */}
                        {isOpen && pool.children.length > 0 && (
                          <div className="divide-y divide-slate-100 bg-white">
                            {pool.children.map((ministry) => {
                              const minOpen = !!expandedCodes[ministry.flow_code] || !!drillSearch;
                              return (
                                <div key={ministry.flow_code}>
                                  <button
                                    onClick={() => toggleExpand(ministry.flow_code)}
                                    className="flex w-full items-center justify-between px-6 py-2.5 text-left hover:bg-indigo-50/40"
                                  >
                                    <div className="flex items-center gap-2.5">
                                      <span className="text-xs font-bold text-indigo-600">
                                        {ministry.children.length > 0 ? (minOpen ? "▾" : "▸") : "•"}
                                      </span>
                                      <div>
                                        <div className="flex flex-wrap items-center gap-2">
                                          <span className="text-sm font-semibold text-slate-800">
                                            {ministry.category}
                                          </span>
                                          {ministry.demand_no && (
                                            <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-600">
                                              {ministry.demand_no}
                                            </span>
                                          )}
                                          {ministry.account_type && (
                                            <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${acctBadge(ministry.account_type)}`}>
                                              {ministry.account_type}
                                            </span>
                                          )}
                                        </div>
                                        <div className="text-xs text-slate-500">{ministry.notes}</div>
                                      </div>
                                    </div>
                                    <div className="text-right">
                                      <div className="text-sm font-bold text-slate-900">{fmtCr(ministry.amount_inr)}</div>
                                      <div className="text-[11px] text-slate-500">
                                        {ministry.share_pct ?? 0}% of Budget
                                        {ministry.be_vs_re_pct !== null && (
                                          <span
                                            className={`ml-2 font-semibold ${
                                              ministry.be_vs_re_pct < -5
                                                ? "text-rose-600"
                                                : ministry.be_vs_re_pct > 2
                                                ? "text-amber-600"
                                                : "text-emerald-600"
                                            }`}
                                          >
                                            BE→RE: {ministry.be_vs_re_pct > 0 ? "+" : ""}
                                            {ministry.be_vs_re_pct}%
                                          </span>
                                        )}
                                      </div>
                                    </div>
                                  </button>

                                  {/* Level 3 Major Heads / Sub-Schemes */}
                                  {minOpen && ministry.children.length > 0 && (
                                    <div className="border-t border-slate-100 bg-slate-50/70 px-8 py-2">
                                      <table className="w-full text-left text-xs">
                                        <thead>
                                          <tr className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                                            <th className="py-1.5 pr-3">Major Head &amp; Line Item</th>
                                            <th className="py-1.5 pr-3">Account / Channel</th>
                                            <th className="py-1.5 pr-3 text-right">Allocation</th>
                                            <th className="py-1.5 pr-3 text-right">BE / RE Variance</th>
                                            <th className="py-1.5 text-right">% Budget</th>
                                          </tr>
                                        </thead>
                                        <tbody className="divide-y divide-slate-200/70">
                                          {ministry.children
                                            .filter(
                                              (c) =>
                                                acctFilter === "ALL" ||
                                                (c.account_type || "").toUpperCase() === acctFilter
                                            )
                                            .map((leaf) => (
                                              <tr key={leaf.flow_code} className="hover:bg-white">
                                                <td className="py-2 pr-3">
                                                  <div className="flex items-center gap-2">
                                                    <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-bold text-indigo-700">
                                                      MH {leaf.major_head_code}
                                                    </span>
                                                    <span className="font-semibold text-slate-800">{leaf.category}</span>
                                                  </div>
                                                  <div className="mt-0.5 text-[11px] text-slate-500">{leaf.notes}</div>
                                                </td>
                                                <td className="py-2 pr-3">
                                                  <div className="flex flex-wrap gap-1">
                                                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${acctBadge(leaf.account_type)}`}>
                                                      {leaf.account_type}
                                                    </span>
                                                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                                                      {leaf.method}
                                                    </span>
                                                  </div>
                                                </td>
                                                <td className="py-2 pr-3 text-right font-mono font-bold text-slate-900">
                                                  {fmtCr(leaf.amount_inr)}
                                                </td>
                                                <td className="py-2 pr-3 text-right font-mono">
                                                  {leaf.be_vs_re_pct !== null ? (
                                                    <span
                                                      className={`font-semibold ${
                                                        leaf.be_vs_re_pct < -5
                                                          ? "text-rose-600"
                                                          : leaf.be_vs_re_pct > 2
                                                          ? "text-amber-600"
                                                          : "text-emerald-600"
                                                      }`}
                                                    >
                                                      {leaf.be_vs_re_pct > 0 ? "+" : ""}
                                                      {leaf.be_vs_re_pct}%
                                                    </span>
                                                  ) : (
                                                    <span className="text-slate-400">BE</span>
                                                  )}
                                                </td>
                                                <td className="py-2 text-right font-mono text-slate-700">
                                                  {leaf.share_pct ?? 0}%
                                                </td>
                                              </tr>
                                            ))}
                                        </tbody>
                                      </table>
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Quarterly Timing ("When") */}
            {timeline.length > 0 && (
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="mb-3 text-base font-bold text-slate-900">
                  Quarterly Cashflow &amp; Burn Timing — &ldquo;When&rdquo; Money Moves ({fy})
                </h2>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                  {timeline.map((pt) => (
                    <div key={pt.period} className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                      <div className="text-xs font-bold text-indigo-700">{pt.period}</div>
                      <div className="mt-2 space-y-1 text-xs">
                        <div className="flex justify-between">
                          <span className="text-slate-500">Receipts</span>
                          <span className="font-mono font-semibold text-emerald-700">{fmtLakhCr(pt.earnings_inr)}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-slate-500">Borrowing</span>
                          <span className="font-mono font-semibold text-amber-700">{fmtLakhCr(pt.borrowings_inr)}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-slate-500">Total Spend</span>
                          <span className="font-mono font-semibold text-slate-900">{fmtLakhCr(pt.expenditure_inr)}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-slate-500">Capex</span>
                          <span className="font-mono font-semibold text-indigo-700">{fmtLakhCr(pt.capex_inr)}</span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: 10-YEAR HISTORICAL TRENDS (FY2017-18 to FY2026-27) */}
        {activeTab === "history" && history && (
          <div className="space-y-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    10-Year Union Budget Trajectory ({history.start_fy} → {history.end_fy})
                  </h2>
                  <p className="text-xs text-slate-500">
                    Switch metrics below or click any year bar to jump straight to that year&apos;s low-level ledger.
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {[
                    { key: "total_expenditure_inr", label: "Total Spend" },
                    { key: "capital_expenditure_inr", label: "Capex" },
                    { key: "total_borrowings_inr", label: "Borrowings" },
                    { key: "interest_payments_inr", label: "Interest" },
                    { key: "transfers_to_states_inr", label: "State Transfers" },
                  ].map((m) => (
                    <button
                      key={m.key}
                      onClick={() => setHistoryMetric(m.key as typeof historyMetric)}
                      className={`rounded-md px-2.5 py-1.5 text-xs font-semibold ${
                        historyMetric === m.key
                          ? "bg-indigo-600 text-white"
                          : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* 10-Year Interactive Bar Chart */}
              {(() => {
                const maxVal = Math.max(1, ...history.series.map((s) => toNum(s[historyMetric])));
                return (
                  <div className="grid grid-cols-5 gap-2 pt-4 sm:grid-cols-10">
                    {history.series.map((pt) => {
                      const val = toNum(pt[historyMetric]);
                      const pctH = Math.max(8, Math.round((val / maxVal) * 180));
                      const isActive = pt.fiscal_year === fy;
                      return (
                        <button
                          key={pt.fiscal_year}
                          onClick={() => {
                            setFy(pt.fiscal_year);
                            setActiveTab("drilldown");
                          }}
                          className="group flex flex-col items-center"
                          title={`Click to inspect ${pt.fiscal_year} low-level ledger`}
                        >
                          <div className="mb-1 text-[10px] font-bold text-slate-700">
                            {fmtLakhCr(val).replace("₹", "")}
                          </div>
                          <div className="flex h-[190px] w-full items-end justify-center rounded-lg bg-slate-50 p-1">
                            <div
                              style={{ height: `${pctH}px` }}
                              className={`w-full rounded-md transition-all ${
                                isActive
                                  ? "bg-indigo-600"
                                  : pt.fiscal_year === "FY2020-21"
                                  ? "bg-amber-500 group-hover:bg-amber-600"
                                  : "bg-slate-800 group-hover:bg-indigo-500"
                              }`}
                            />
                          </div>
                          <div className="mt-1.5 text-[11px] font-semibold text-slate-800">
                            {pt.fiscal_year.replace("FY", "")}
                          </div>
                          <div className="text-[10px] text-slate-500">FD {pt.fiscal_deficit_gdp_pct}%</div>
                        </button>
                      );
                    })}
                  </div>
                );
              })()}
            </div>

            {/* 10-Year Complete Comparative Matrix */}
            <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="mb-3 text-sm font-bold text-slate-900">10-Year Macro Ledger (All Figures in ₹ Crore / % GDP)</h3>
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                    <th className="py-2 pr-3">Fiscal Year</th>
                    <th className="py-2 pr-3">Stage</th>
                    <th className="py-2 pr-3 text-right">Total Spend</th>
                    <th className="py-2 pr-3 text-right">Capex</th>
                    <th className="py-2 pr-3 text-right">Capex %</th>
                    <th className="py-2 pr-3 text-right">Borrowings</th>
                    <th className="py-2 pr-3 text-right">Deficit % GDP</th>
                    <th className="py-2 pr-3 text-right">Interest</th>
                    <th className="py-2 text-right">Debt % GDP</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {[...history.series].reverse().map((pt) => (
                    <tr key={pt.fiscal_year} className="hover:bg-slate-50">
                      <td className="py-2 pr-3 font-bold text-indigo-700">
                        <button
                          onClick={() => {
                            setFy(pt.fiscal_year);
                            setActiveTab("drilldown");
                          }}
                          className="hover:underline"
                        >
                          {pt.fiscal_year}
                        </button>
                      </td>
                      <td className="py-2 pr-3 text-[11px] text-slate-500">{pt.estimate_type}</td>
                      <td className="py-2 pr-3 text-right font-mono font-semibold">{fmtCr(pt.total_expenditure_inr)}</td>
                      <td className="py-2 pr-3 text-right font-mono font-semibold text-indigo-700">{fmtCr(pt.capital_expenditure_inr)}</td>
                      <td className="py-2 pr-3 text-right font-mono">{pt.capex_share_pct}%</td>
                      <td className="py-2 pr-3 text-right font-mono text-amber-700">{fmtCr(pt.total_borrowings_inr)}</td>
                      <td className="py-2 pr-3 text-right font-mono font-semibold">{pt.fiscal_deficit_gdp_pct}%</td>
                      <td className="py-2 pr-3 text-right font-mono text-rose-700">{fmtCr(pt.interest_payments_inr)}</td>
                      <td className="py-2 text-right font-mono">{pt.debt_to_gdp_pct}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 3: INTERACTIVE FLOW COMPARISON BETWEEN ANY TWO YEARS */}
        {activeTab === "compare" && (
          <div className="space-y-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
                <div className="flex flex-wrap items-center gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-500">Base Year (A)</label>
                    <select
                      value={baseFy}
                      onChange={(e) => setBaseFy(e.target.value)}
                      className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold"
                    >
                      {availableYears.map((y) => (
                        <option key={y} value={y}>{y}</option>
                      ))}
                    </select>
                  </div>
                  <span className="mt-5 text-sm font-bold text-slate-400">vs</span>
                  <div>
                    <label className="block text-[11px] font-semibold uppercase text-slate-500">Compare Year (B)</label>
                    <select
                      value={compareFy}
                      onChange={(e) => setCompareFy(e.target.value)}
                      className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold"
                    >
                      {availableYears.map((y) => (
                        <option key={y} value={y}>{y}</option>
                      ))}
                    </select>
                  </div>

                  {/* Quick Presets */}
                  <div className="mt-5 flex flex-wrap gap-1.5">
                    <button
                      onClick={() => { setBaseFy("FY2017-18"); setCompareFy("FY2026-27"); }}
                      className="rounded-md bg-slate-100 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-200"
                    >
                      10-Yr Decade
                    </button>
                    <button
                      onClick={() => { setBaseFy("FY2020-21"); setCompareFy("FY2026-27"); }}
                      className="rounded-md bg-amber-50 px-2.5 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                    >
                      COVID Peak vs Now
                    </button>
                    <button
                      onClick={() => { setBaseFy("FY2025-26"); setCompareFy("FY2026-27"); }}
                      className="rounded-md bg-indigo-50 px-2.5 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                    >
                      YoY (RE → BE)
                    </button>
                  </div>
                </div>

                {/* Granularity Level Switcher */}
                <div className="flex flex-wrap items-center gap-1.5">
                  {[
                    { lvl: 1, label: "L1: Macro Pools" },
                    { lvl: 2, label: "L2: Ministries / Demands" },
                    { lvl: 3, label: "L3: Major Heads & Schemes" },
                  ].map((item) => (
                    <button
                      key={item.lvl}
                      onClick={() => setCompareLevel(item.lvl)}
                      className={`rounded-lg px-3 py-2 text-xs font-semibold ${
                        compareLevel === item.lvl
                          ? "bg-indigo-600 text-white"
                          : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Comparison Summary KPIs */}
              {comparison && (
                <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-4">
                  <div className="rounded-xl bg-slate-50 p-3.5">
                    <div className="text-xs text-slate-500">Total Spend Shift</div>
                    <div className="mt-1 text-lg font-bold text-slate-900">
                      {fmtLakhCr(comparison.total_expenditure_delta_inr)}
                    </div>
                    <div className="text-xs font-semibold text-emerald-700">
                      {comparison.total_expenditure_pct_change !== null
                        ? `${comparison.total_expenditure_pct_change > 0 ? "+" : ""}${comparison.total_expenditure_pct_change}%`
                        : "—"}
                    </div>
                  </div>
                  <div className="rounded-xl bg-indigo-50/70 p-3.5">
                    <div className="text-xs text-indigo-700">Capital Expenditure Growth</div>
                    <div className="mt-1 text-lg font-bold text-indigo-900">
                      {comparison.capex_pct_change !== null
                        ? `${comparison.capex_pct_change > 0 ? "+" : ""}${comparison.capex_pct_change}%`
                        : "—"}
                    </div>
                    <div className="text-xs text-indigo-700">
                      {fmtLakhCr(comparison.base_capex_inr)} → {fmtLakhCr(comparison.compare_capex_inr)}
                    </div>
                  </div>
                  <div className="rounded-xl bg-amber-50/70 p-3.5">
                    <div className="text-xs text-amber-800">Fiscal Deficit (% GDP)</div>
                    <div className="mt-1 text-lg font-bold text-amber-900">
                      {comparison.base_deficit_gdp_pct}% → {comparison.compare_deficit_gdp_pct}%
                    </div>
                    <div className="text-xs text-amber-800">
                      {(comparison.compare_deficit_gdp_pct - comparison.base_deficit_gdp_pct).toFixed(1)} pp shift
                    </div>
                  </div>
                  <div className="rounded-xl bg-slate-50 p-3.5">
                    <div className="text-xs text-slate-500">Comparison Span</div>
                    <div className="mt-1 text-lg font-bold text-slate-900">{comparison.years_apart} Years</div>
                    <div className="text-xs text-slate-500">{sortedCompareItems.length} matched line items</div>
                  </div>
                </div>
              )}

              {/* Search & Sort Controls */}
              <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
                <input
                  type="text"
                  value={compareSearch}
                  onChange={(e) => setCompareSearch(e.target.value)}
                  placeholder="Filter flows by name, Ministry, Demand or Major Head..."
                  className="w-72 rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
                />
                <div className="flex items-center gap-1.5 text-xs">
                  <span className="text-slate-500">Sort by:</span>
                  {[
                    { k: "compare", l: `${compareFy} Spend` },
                    { k: "delta", l: "₹ Delta" },
                    { k: "pct", l: "% Growth" },
                  ].map((s) => (
                    <button
                      key={s.k}
                      onClick={() => setCompareSort(s.k as typeof compareSort)}
                      className={`rounded-md px-2.5 py-1 font-semibold ${
                        compareSort === s.k ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {s.l}
                    </button>
                  ))}
                </div>
              </div>

              {/* Dual-Bar Interactive Comparison List */}
              {(() => {
                const maxAmt = Math.max(
                  1,
                  ...sortedCompareItems.map((i) => Math.max(toNum(i.base_amount_inr), toNum(i.compare_amount_inr)))
                );
                return (
                  <div className="mt-4 space-y-2.5">
                    {sortedCompareItems.map((item) => {
                      const baseW = Math.max(2, (toNum(item.base_amount_inr) / maxAmt) * 100);
                      const cmpW = Math.max(2, (toNum(item.compare_amount_inr) / maxAmt) * 100);
                      const positive = toNum(item.delta_inr) >= 0;
                      return (
                        <div key={item.flow_code} className="rounded-xl border border-slate-200 p-3.5 hover:bg-slate-50/70">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <div className="flex flex-wrap items-center gap-2">
                                {item.major_head_code && (
                                  <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-bold text-indigo-700">
                                    MH {item.major_head_code}
                                  </span>
                                )}
                                <span className="text-sm font-bold text-slate-900">{item.category}</span>
                                {item.demand_no && (
                                  <span className="text-[11px] text-slate-500">({item.demand_no})</span>
                                )}
                              </div>
                            </div>
                            <div className="flex items-center gap-3 text-xs font-mono">
                              <span className={`font-bold ${positive ? "text-emerald-700" : "text-rose-700"}`}>
                                {positive ? "+" : ""}
                                {fmtCr(item.delta_inr)}
                              </span>
                              {item.pct_change !== null && (
                                <span
                                  className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                                    positive ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"
                                  }`}
                                >
                                  {item.pct_change > 0 ? "+" : ""}
                                  {item.pct_change}%
                                </span>
                              )}
                              {item.cagr_pct !== null && (
                                <span className="text-[11px] text-slate-500">CAGR {item.cagr_pct}%</span>
                              )}
                              {item.share_shift_pp !== null && (
                                <span className="text-[11px] text-slate-600">
                                  Share: {item.share_shift_pp > 0 ? "+" : ""}
                                  {item.share_shift_pp}pp
                                </span>
                              )}
                            </div>
                          </div>

                          {/* Dual Proportional Comparison Bars */}
                          <div className="mt-2.5 space-y-1.5">
                            <div className="flex items-center gap-2 text-[11px]">
                              <span className="w-20 font-semibold text-slate-500">{baseFy}</span>
                              <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                                <div style={{ width: `${baseW}%` }} className="h-full rounded-full bg-slate-400" />
                              </div>
                              <span className="w-28 text-right font-mono text-slate-600">{fmtCr(item.base_amount_inr)}</span>
                            </div>
                            <div className="flex items-center gap-2 text-[11px]">
                              <span className="w-20 font-semibold text-indigo-700">{compareFy}</span>
                              <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                                <div style={{ width: `${cmpW}%` }} className="h-full rounded-full bg-indigo-600" />
                              </div>
                              <span className="w-28 text-right font-mono font-bold text-slate-900">
                                {fmtCr(item.compare_amount_inr)}
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                );
              })()}
            </div>
          </div>
        )}

        {/* TAB 4: 28 STATES DEVOLUTION (14th -> 15th -> 16th FC) + DEBT + TRANCHES */}
        {activeTab === "states" && (
          <div className="space-y-6">
            {statesData && (
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <h2 className="text-base font-bold text-slate-900">
                      28-State Central Tax Devolution, FC Grants &amp; 50-Yr Capex Loans ({statesData.fiscal_year} • {statesData.fc_cycle})
                    </h2>
                    <p className="text-xs text-slate-500">
                      Grand Total to States: <strong className="text-slate-900">{fmtLakhCr(statesData.grand_total_inr)}</strong>{" "}
                      (Devolution {fmtLakhCr(statesData.total_devolution_inr)} + Grants {fmtLakhCr(statesData.total_grants_inr)} + 50-Yr Loans {fmtLakhCr(statesData.total_capex_loans_inr)})
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={stateSearch}
                      onChange={(e) => setStateSearch(e.target.value)}
                      placeholder="Filter state..."
                      className="w-44 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <span className="text-xs text-slate-500">Compare vs:</span>
                    <select
                      value={stateCompareFy}
                      onChange={(e) => setStateCompareFy(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold"
                    >
                      {availableYears.map((y) => (
                        <option key={y} value={y}>{y}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                        <th className="py-2 pr-3">State</th>
                        <th className="py-2 pr-3 text-right">FC Share %</th>
                        <th className="py-2 pr-3 text-right">Share Shift (pp)</th>
                        <th className="py-2 pr-3 text-right">Tax Devolution</th>
                        <th className="py-2 pr-3 text-right">FC Grants</th>
                        <th className="py-2 pr-3 text-right">50-Yr Capex Loan</th>
                        <th className="py-2 pr-3 text-right">Total Transfer</th>
                        <th className="py-2 text-right">vs {stateCompareFy}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredStates.map((s) => (
                        <tr key={s.state} className="hover:bg-slate-50">
                          <td className="py-2 pr-3 font-semibold text-slate-900">{s.state}</td>
                          <td className="py-2 pr-3 text-right font-mono font-semibold">{s.devolution_share_pct.toFixed(2)}%</td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {s.share_shift_pp !== null ? (
                              <span
                                className={`font-bold ${
                                  s.share_shift_pp > 0
                                    ? "text-emerald-700"
                                    : s.share_shift_pp < 0
                                    ? "text-rose-700"
                                    : "text-slate-400"
                                }`}
                              >
                                {s.share_shift_pp > 0 ? "+" : ""}
                                {s.share_shift_pp.toFixed(2)}pp
                              </span>
                            ) : (
                              "—"
                            )}
                          </td>
                          <td className="py-2 pr-3 text-right font-mono">{fmtCr(s.tax_devolution_inr)}</td>
                          <td className="py-2 pr-3 text-right font-mono text-slate-600">{fmtCr(s.fc_grants_inr)}</td>
                          <td className="py-2 pr-3 text-right font-mono text-indigo-700">{fmtCr(s.capex_loan_inr)}</td>
                          <td className="py-2 pr-3 text-right font-mono font-bold text-slate-900">{fmtCr(s.total_transfer_inr)}</td>
                          <td className="py-2 text-right font-mono">
                            {s.pct_change !== null ? (
                              <span className={s.pct_change >= 0 ? "text-emerald-700 font-semibold" : "text-rose-700 font-semibold"}>
                                {s.pct_change > 0 ? "+" : ""}
                                {s.pct_change}%
                              </span>
                            ) : (
                              "—"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Sovereign Debt Instruments */}
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="mb-3 text-base font-bold text-slate-900">
                Sovereign Borrowings &amp; Loan Instruments ({fy})
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                      <th className="py-2 pr-3">Code</th>
                      <th className="py-2 pr-3">Lender / Market</th>
                      <th className="py-2 pr-3">Type</th>
                      <th className="py-2 pr-3 text-right">Principal</th>
                      <th className="py-2 pr-3 text-right">Yield / Rate</th>
                      <th className="py-2 pr-3 text-right">Maturity</th>
                      <th className="py-2">Purpose</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {loans.map((l) => (
                      <tr key={l.instrument_id} className="hover:bg-slate-50">
                        <td className="py-2 pr-3 font-mono font-semibold text-indigo-700">{l.instrument_code}</td>
                        <td className="py-2 pr-3 font-semibold text-slate-900">{l.lender_or_market}</td>
                        <td className="py-2 pr-3 font-mono text-[11px] text-slate-600">{l.instrument_type}</td>
                        <td className="py-2 pr-3 text-right font-mono font-bold">{fmtCr(l.principal_inr)}</td>
                        <td className="py-2 pr-3 text-right font-mono">{l.interest_rate_pct ? `${l.interest_rate_pct}%` : "—"}</td>
                        <td className="py-2 pr-3 text-right font-mono">{l.maturity_year ?? "—"}</td>
                        <td className="py-2 text-slate-600">{l.purpose}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Scheme Disbursement Tranches */}
            {tranches.length > 0 && (
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="mb-3 text-base font-bold text-slate-900">
                  PFMS / DBT Scheme Disbursement &amp; Utilization Tranches ({fy})
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                        <th className="py-2 pr-3">Scheme / Program</th>
                        <th className="py-2 pr-3">Channel</th>
                        <th className="py-2 pr-3 text-right">Sanctioned</th>
                        <th className="py-2 pr-3 text-right">Released</th>
                        <th className="py-2 pr-3 text-right">Utilized</th>
                        <th className="py-2 text-right">Utilization %</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {tranches.map((t) => (
                        <tr key={t.tranche_id} className="hover:bg-slate-50">
                          <td className="py-2 pr-3">
                            <div className="font-semibold text-slate-900">{t.scheme_or_program}</div>
                            <div className="text-[11px] text-slate-500">{t.beneficiary_or_scope}</div>
                          </td>
                          <td className="py-2 pr-3 font-mono text-[11px] text-slate-600">{t.disbursement_method}</td>
                          <td className="py-2 pr-3 text-right font-mono">{fmtCr(t.sanctioned_inr)}</td>
                          <td className="py-2 pr-3 text-right font-mono">{fmtCr(t.released_inr)}</td>
                          <td className="py-2 pr-3 text-right font-mono font-bold text-slate-900">{fmtCr(t.utilized_inr)}</td>
                          <td className="py-2 text-right">
                            <span
                              className={`rounded-full px-2 py-0.5 font-mono text-[11px] font-bold ${
                                t.utilization_pct >= 90
                                  ? "bg-emerald-100 text-emerald-800"
                                  : t.utilization_pct >= 75
                                  ? "bg-amber-100 text-amber-800"
                                  : "bg-rose-100 text-rose-800"
                              }`}
                            >
                              {t.utilization_pct}%
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 5: Phase 10.4 Live RBI Weekly SDL & G-Sec Borrowing Yields */}
        {activeTab === "yields" && (
          <div className="space-y-6">
            <div className="rounded-2xl border border-indigo-200 bg-gradient-to-r from-indigo-50/80 via-white to-amber-50/60 p-5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-bold text-slate-900">
                      Live RBI Weekly SDL &amp; G-Sec Borrowing Yields
                    </h2>
                    <ProvenanceBadge provenance={yieldsData?.data_provenance || "ESTIMATE"} size="sm" />
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    State Development Loan (SGS/SDL) cut-off yields &amp; basis-point spreads over the 10-Year Union G-Sec benchmark from official Reserve Bank of India weekly auction press releases.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={`${API_BASE}/exports/borrowing-yields?format=csv`}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Export Yields CSV
                  </a>
                  <a
                    href={yieldsData?.source_url || "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx"}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                  >
                    RBI Press Releases ↗
                  </a>
                </div>
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
                <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    10Y G-Sec Benchmark
                  </div>
                  <div className="mt-1 font-mono text-2xl font-bold text-indigo-700">
                    {yieldsData?.benchmark_10y_gsec_yield_pct != null
                      ? `${yieldsData.benchmark_10y_gsec_yield_pct.toFixed(2)}%`
                      : "—"}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    {yieldsData?.latest_auction_date ? `Latest: ${yieldsData.latest_auction_date}` : "Awaiting live auction"}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Avg State SDL Cut-Off
                  </div>
                  <div className="mt-1 font-mono text-2xl font-bold text-slate-900">
                    {yieldsData?.avg_sdl_yield_pct != null ? `${yieldsData.avg_sdl_yield_pct.toFixed(2)}%` : "—"}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    Across {yieldsData?.state_rankings.length || 0} borrowing states
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Avg SDL Spread vs 10Y
                  </div>
                  <div className="mt-1 font-mono text-2xl font-bold text-amber-700">
                    {yieldsData?.avg_sdl_spread_bps != null
                      ? `${yieldsData.avg_sdl_spread_bps >= 0 ? "+" : ""}${yieldsData.avg_sdl_spread_bps.toFixed(1)} bps`
                      : "—"}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    100 bps = 1.00% risk premium
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Live SDL Volume Raised
                  </div>
                  <div className="mt-1 font-mono text-2xl font-bold text-emerald-700">
                    {yieldsData ? fmtCr(yieldsData.total_sdl_accepted_inr) : "—"}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    {yieldsData?.total_auctions || 0} tracked auction tranches
                  </div>
                </div>
              </div>
            </div>

            {!yieldsData || yieldsData.total_auctions === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
                No RBI SDL/G-Sec auction yields ingested yet. Run{" "}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs">make phase10-4</code> or trigger{" "}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs">rbi_sdl_gsec_yields</code> on{" "}
                <Link href="/scrapers" className="font-semibold text-indigo-600 hover:underline">
                  /scrapers
                </Link>
                .
              </div>
            ) : (
              <>
                {/* State-by-State SDL Borrowing Cost Leaderboard */}
                {yieldsData.state_rankings.length > 0 && (
                  <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                    <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-base font-bold text-slate-900">
                          State-by-State SDL Borrowing Cost &amp; Spread over 10Y G-Sec
                        </h3>
                        <p className="text-xs text-slate-500">
                          Ranked by highest market spread (bps). Click any state to open its unified State Intelligence view.
                        </p>
                      </div>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-500">
                            <th className="py-2 pr-3">State</th>
                            <th className="py-2 pr-3 text-right">Latest Cut-Off</th>
                            <th className="py-2 pr-3 text-right">Spread vs 10Y G-Sec</th>
                            <th className="py-2 pr-3">Spread Bar</th>
                            <th className="py-2 pr-3 text-right">Avg Tenor</th>
                            <th className="py-2 pr-3 text-right">SDL Raised</th>
                            <th className="py-2 text-right">Tranches</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {yieldsData.state_rankings.map((st) => {
                            const spread = st.latest_spread_bps ?? 0;
                            const barWidth = Math.min(100, Math.max(6, Math.abs(spread) / 1.6));
                            return (
                              <tr key={st.state} className="hover:bg-slate-50">
                                <td className="py-2.5 pr-3">
                                  <Link
                                    href={`/states/${encodeURIComponent(st.state)}`}
                                    className="font-semibold text-indigo-700 hover:underline"
                                  >
                                    {st.state}
                                  </Link>
                                </td>
                                <td className="py-2.5 pr-3 text-right font-mono font-bold text-slate-900">
                                  {st.latest_cut_off_yield_pct != null ? `${st.latest_cut_off_yield_pct.toFixed(2)}%` : "—"}
                                </td>
                                <td className="py-2.5 pr-3 text-right font-mono">
                                  <span
                                    className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                                      spread >= 100
                                        ? "bg-rose-100 text-rose-800"
                                        : spread >= 60
                                        ? "bg-amber-100 text-amber-800"
                                        : "bg-emerald-100 text-emerald-800"
                                    }`}
                                  >
                                    {st.latest_spread_bps != null
                                      ? `${spread >= 0 ? "+" : ""}${spread.toFixed(1)} bps`
                                      : "—"}
                                  </span>
                                </td>
                                <td className="py-2.5 pr-3 w-36">
                                  <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                                    <div
                                      className={`h-full rounded-full ${
                                        spread >= 100
                                          ? "bg-rose-500"
                                          : spread >= 60
                                          ? "bg-amber-500"
                                          : "bg-emerald-500"
                                      }`}
                                      style={{ width: `${barWidth}%` }}
                                    />
                                  </div>
                                </td>
                                <td className="py-2.5 pr-3 text-right font-mono text-slate-600">
                                  {st.avg_tenor_years != null ? `${st.avg_tenor_years.toFixed(1)}Y` : "—"}
                                </td>
                                <td className="py-2.5 pr-3 text-right font-mono font-semibold text-slate-900">
                                  {fmtCr(st.total_accepted_inr)}
                                </td>
                                <td className="py-2.5 text-right font-mono text-slate-600">{st.auction_count}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Recent Weekly RBI Auction Tranches */}
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-base font-bold text-slate-900">
                      Recent RBI Weekly Auction Tranches
                    </h3>
                    <div className="flex items-center gap-1.5">
                      {(["ALL", "SDL", "GSEC"] as const).map((cat) => (
                        <button
                          key={cat}
                          onClick={() => setYieldCategoryFilter(cat)}
                          className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                            yieldCategoryFilter === cat
                              ? "bg-indigo-600 text-white"
                              : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                          }`}
                        >
                          {cat === "ALL" ? "All Auctions" : cat === "SDL" ? "State SDLs" : "Union G-Secs"}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-500">
                          <th className="py-2 pr-3">Date</th>
                          <th className="py-2 pr-3">Security</th>
                          <th className="py-2 pr-3">Issuer / State</th>
                          <th className="py-2 pr-3 text-right">Tenor</th>
                          <th className="py-2 pr-3 text-right">Cut-Off Yield</th>
                          <th className="py-2 pr-3 text-right">Spread (bps)</th>
                          <th className="py-2 pr-3 text-right">Accepted</th>
                          <th className="py-2 pr-3 text-right">Bid-Cover</th>
                          <th className="py-2 text-right">Source</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {yieldsData.recent_auctions
                          .filter((a) => yieldCategoryFilter === "ALL" || a.instrument_category === yieldCategoryFilter)
                          .map((a) => (
                            <tr key={a.auction_id} className="hover:bg-slate-50">
                              <td className="py-2 pr-3 font-mono text-[11px] text-slate-600">
                                {a.auction_date || a.fiscal_year}
                              </td>
                              <td className="py-2 pr-3">
                                <div className="font-semibold text-slate-900">{a.security_name}</div>
                                <div className="flex items-center gap-1.5 mt-0.5">
                                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-700">
                                    {a.instrument_category}
                                  </span>
                                  {a.is_reissue && (
                                    <span className="text-[10px] text-slate-500">Re-issue</span>
                                  )}
                                  <ProvenanceBadge provenance={a.data_provenance || "OFFICIAL"} size="sm" />
                                </div>
                              </td>
                              <td className="py-2 pr-3 text-slate-700">
                                {a.state ? (
                                  <Link
                                    href={`/states/${encodeURIComponent(a.state)}`}
                                    className="font-semibold text-indigo-700 hover:underline"
                                  >
                                    {a.state}
                                  </Link>
                                ) : (
                                  <span className="font-medium text-slate-600">Union of India</span>
                                )}
                              </td>
                              <td className="py-2 pr-3 text-right font-mono text-slate-600">
                                {a.tenor_years != null ? `${a.tenor_years}Y` : a.maturity_year || "—"}
                              </td>
                              <td className="py-2 pr-3 text-right font-mono font-bold text-slate-900">
                                {a.cut_off_yield_pct != null ? `${a.cut_off_yield_pct.toFixed(2)}%` : "—"}
                              </td>
                              <td className="py-2 pr-3 text-right font-mono">
                                {a.spread_over_gsec_bps != null
                                  ? `${a.spread_over_gsec_bps >= 0 ? "+" : ""}${a.spread_over_gsec_bps.toFixed(1)}`
                                  : "—"}
                              </td>
                              <td className="py-2 pr-3 text-right font-mono font-semibold text-slate-900">
                                {a.accepted_amount_inr ? fmtCr(a.accepted_amount_inr) : "—"}
                              </td>
                              <td className="py-2 pr-3 text-right font-mono text-slate-600">
                                {a.bid_cover_ratio != null ? `${a.bid_cover_ratio.toFixed(2)}x` : "—"}
                              </td>
                              <td className="py-2 text-right">
                                {a.source_url ? (
                                  <a
                                    href={a.source_url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="font-semibold text-indigo-600 hover:underline"
                                  >
                                    RBI ↗
                                  </a>
                                ) : (
                                  "—"
                                )}
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
