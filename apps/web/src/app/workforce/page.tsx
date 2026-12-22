"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";
import {
  ArrowLeftRight,
  ArrowRight,
  Building2,
  Download,
  ExternalLink,
  FileText,
  IndianRupee,
  Link2,
  Phone,
  Search,
  ShieldCheck,
  TrendingUp,
  Users,
} from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

type TabKey = "strength" | "pay_pension" | "postings" | "compare";

interface GroupStrengthSummary {
  service_group: string;
  sanctioned_strength: number;
  filled_strength: number;
  vacant_strength: number;
  vacancy_rate_pct: number;
  pay_and_allowances_inr: string;
}

interface WorkforceStrengthItem {
  strength_id: string;
  fiscal_year: string;
  entity_level: string;
  ministry_or_state: string;
  department_name: string;
  demand_no: string | null;
  service_group: string;
  sanctioned_strength: number;
  filled_strength: number;
  vacant_strength: number;
  vacancy_rate_pct: number;
  pay_and_allowances_inr: string | null;
  as_of_date: string | null;
  notes: string | null;
  data_provenance?: DataProvenance;
}

interface WorkforceOverview {
  fiscal_year: string;
  entity_level: string;
  available_fiscal_years: string[];
  total_sanctioned: number;
  total_filled: number;
  total_vacant: number;
  overall_vacancy_rate_pct: number;
  total_pay_and_allowances_inr: string;
  total_pensions_inr: string;
  combined_share_of_rev_exp_pct: number;
  total_posting_circulars: number;
  total_nodal_officers: number;
  group_breakdown: GroupStrengthSummary[];
  top_vacant_entities: WorkforceStrengthItem[];
  top_filled_entities: WorkforceStrengthItem[];
  official_disclosures_count?: number;
  data_provenance?: DataProvenance;
}

interface PayPensionOutflowItem {
  outflow_id: string;
  fiscal_year: string;
  component_type: string;
  ministry_or_head: string;
  major_head_code: string | null;
  linked_flow_code: string | null;
  linked_flow_category: string | null;
  linked_flow_amount_inr: string | null;
  amount_inr: string;
  revenue_expenditure_inr: string;
  share_of_rev_exp_pct: number;
  headcount_covered: number | null;
  per_capita_annual_inr: string | null;
  estimate_type: string;
  notes: string | null;
}

interface PayPensionTrendPoint {
  fiscal_year: string;
  estimate_type: string;
  pay_and_allowances_inr: string;
  civil_pension_inr: string;
  defence_pension_inr: string;
  railway_pension_inr: string;
  total_pay_pension_inr: string;
  revenue_expenditure_inr: string;
  share_of_rev_exp_pct: number;
}

interface PayPensionData {
  fiscal_year: string;
  available_fiscal_years: string[];
  total_pay_and_allowances_inr: string;
  total_pensions_inr: string;
  combined_establishment_inr: string;
  revenue_expenditure_inr: string;
  combined_share_of_rev_exp_pct: number;
  components: PayPensionOutflowItem[];
  trend: PayPensionTrendPoint[];
}

interface PostingCircularItem {
  circular_id: string;
  order_ref_no: string;
  title: string;
  circular_type: string;
  cadre_service: string;
  officer_name: string;
  batch_year: number | null;
  from_designation: string | null;
  from_department: string | null;
  to_designation: string;
  to_department: string;
  ministry_or_state: string;
  effective_date: string;
  source_url: string | null;
  entity_links_count: number;
}

interface NodalOfficerItem {
  record_id: string;
  department_id: string;
  department_name: string | null;
  ministry_or_state: string | null;
  designation: string;
  officer_name: string | null;
  cadre_service: string | null;
  batch_year: number | null;
  service_group: string | null;
  posting_type: string | null;
  office_email: string | null;
  office_landline: string | null;
  jurisdiction: string | null;
  as_of_date: string | null;
  entity_links_count: number;
}

interface ComparisonItem {
  ministry_or_state: string;
  department_name: string;
  entity_level: string;
  sanctioned_a: number;
  sanctioned_b: number;
  sanctioned_delta: number;
  filled_a: number;
  filled_b: number;
  filled_delta: number;
  vacant_a: number;
  vacant_b: number;
  vacant_delta: number;
  vacancy_rate_a_pct: number;
  vacancy_rate_b_pct: number;
  vacancy_rate_delta_pp: number;
  pay_a_inr: string;
  pay_b_inr: string;
  pay_growth_pct: number | null;
}

interface ComparisonData {
  fy_a: string;
  fy_b: string;
  entity_level: string;
  total_sanctioned_a: number;
  total_sanctioned_b: number;
  total_filled_a: number;
  total_filled_b: number;
  total_vacant_a: number;
  total_vacant_b: number;
  vacancy_rate_a_pct: number;
  vacancy_rate_b_pct: number;
  items: ComparisonItem[];
}

function fmtIndianCount(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString("en-IN");
}

function fmtLakhCount(n: number): string {
  if (n >= 100000) return `${(n / 100000).toFixed(2)} Lakh`;
  return n.toLocaleString("en-IN");
}

function fmtCrore(inrStr: string | null | undefined): string {
  if (!inrStr) return "—";
  const val = Number(inrStr);
  if (!Number.isFinite(val)) return "—";
  const cr = val / 1e7;
  if (cr >= 100000) return `₹${(cr / 100000).toFixed(2)} Lakh Cr`;
  return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: 0 })} Cr`;
}

function fmtPerCapitaLakh(inrStr: string | null | undefined): string {
  if (!inrStr) return "—";
  const val = Number(inrStr);
  if (!Number.isFinite(val)) return "—";
  return `₹${(val / 1e5).toFixed(2)} L / yr`;
}

export default function WorkforcePage() {
  const [tab, setTab] = useState<TabKey>("strength");
  const [fy, setFy] = useState("FY2026-27");
  const [entityLevel, setEntityLevel] = useState<"ALL" | "CENTRAL_MINISTRY" | "STATE_CADRE">("CENTRAL_MINISTRY");
  const [serviceGroup, setServiceGroup] = useState("ALL");
  const [sortBy, setSortBy] = useState<"sanctioned_desc" | "vacant_desc" | "vacancy_rate_desc" | "name_asc">("sanctioned_desc");
  const [q, setQ] = useState("");

  // Postings & Nodal filters
  const [cadreFilter, setCadreFilter] = useState("ALL");
  const [circularType, setCircularType] = useState("ALL");
  const [postingQuery, setPostingQuery] = useState("");

  // Compare state
  const [fyA, setFyA] = useState("FY2022-23");
  const [fyB, setFyB] = useState("FY2026-27");

  const [overview, setOverview] = useState<WorkforceOverview | null>(null);
  const [strengthRows, setStrengthRows] = useState<WorkforceStrengthItem[]>([]);
  const [strengthTotal, setStrengthTotal] = useState(0);
  const [payPension, setPayPension] = useState<PayPensionData | null>(null);
  const [circulars, setCirculars] = useState<PostingCircularItem[]>([]);
  const [nodalOfficers, setNodalOfficers] = useState<NodalOfficerItem[]>([]);
  const [comparison, setComparison] = useState<ComparisonData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOverviewAndStrength = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const ovUrl = `${API_BASE}/workforce/overview?fy=${encodeURIComponent(fy)}&entity_level=${encodeURIComponent(entityLevel)}`;
      const strParams = new URLSearchParams({
        fy,
        sort: sortBy,
        page_size: "100",
      });
      if (entityLevel !== "ALL") strParams.set("entity_level", entityLevel);
      if (serviceGroup !== "ALL") strParams.set("service_group", serviceGroup);
      if (q.trim()) strParams.set("q", q.trim());

      const [ovRes, strRes] = await Promise.all([
        fetch(ovUrl),
        fetch(`${API_BASE}/workforce/strength?${strParams.toString()}`),
      ]);
      if (!ovRes.ok) throw new Error(`Overview HTTP ${ovRes.status}`);
      if (!strRes.ok) throw new Error(`Strength HTTP ${strRes.status}`);

      const ovJson: WorkforceOverview = await ovRes.json();
      const strJson = await strRes.json();
      setOverview(ovJson);
      setStrengthRows(strJson.items || []);
      setStrengthTotal(strJson.total || 0);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load workforce data");
    } finally {
      setLoading(false);
    }
  }, [fy, entityLevel, serviceGroup, sortBy, q]);

  const loadPayPension = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/workforce/pay-pension?fy=${encodeURIComponent(fy)}`);
      if (!res.ok) throw new Error(`Pay & Pension HTTP ${res.status}`);
      setPayPension(await res.json());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load pay & pension outflows");
    } finally {
      setLoading(false);
    }
  }, [fy]);

  const loadPostings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const cParams = new URLSearchParams({ page_size: "50" });
      const nParams = new URLSearchParams({ page_size: "50" });
      if (cadreFilter !== "ALL") {
        cParams.set("cadre_service", cadreFilter);
        nParams.set("cadre_service", cadreFilter);
      }
      if (circularType !== "ALL") cParams.set("circular_type", circularType);
      if (postingQuery.trim()) {
        cParams.set("q", postingQuery.trim());
        nParams.set("q", postingQuery.trim());
      }
      const [cRes, nRes] = await Promise.all([
        fetch(`${API_BASE}/workforce/circulars?${cParams.toString()}`),
        fetch(`${API_BASE}/workforce/nodal-officers?${nParams.toString()}`),
      ]);
      if (!cRes.ok || !nRes.ok) throw new Error("Failed to load circulars or nodal officers");
      const cJson = await cRes.json();
      const nJson = await nRes.json();
      setCirculars(cJson.items || []);
      setNodalOfficers(nJson.items || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load public postings");
    } finally {
      setLoading(false);
    }
  }, [cadreFilter, circularType, postingQuery]);

  const loadCompare = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `${API_BASE}/workforce/compare?fy_a=${encodeURIComponent(fyA)}&fy_b=${encodeURIComponent(fyB)}&entity_level=${encodeURIComponent(entityLevel)}`
      );
      if (!res.ok) throw new Error(`Compare HTTP ${res.status}`);
      setComparison(await res.json());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load comparison");
    } finally {
      setLoading(false);
    }
  }, [fyA, fyB, entityLevel]);

  useEffect(() => {
    const timer = setTimeout(() => {
      if (tab === "strength") void loadOverviewAndStrength();
      else if (tab === "pay_pension") void loadPayPension();
      else if (tab === "postings") void loadPostings();
      else if (tab === "compare") void loadCompare();
    }, 150);
    return () => clearTimeout(timer);
  }, [tab, loadOverviewAndStrength, loadPayPension, loadPostings, loadCompare]);

  const availableYears = useMemo(
    () => overview?.available_fiscal_years ?? ["FY2026-27", "FY2025-26", "FY2024-25", "FY2023-24", "FY2022-23"],
    [overview]
  );

  const maxTrendTotalCr = useMemo(() => {
    if (!payPension?.trend.length) return 1;
    return Math.max(...payPension.trend.map((pt) => Number(pt.total_pay_pension_inr) / 1e7), 1);
  }, [payPension]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-indigo-600">
              <Users className="h-3.5 w-3.5" />
              Phase 8 · Public Workforce &amp; Establishment Intelligence
            </div>
            <ProvenanceBadge provenance={overview?.data_provenance || "ESTIMATE"} size="sm" />
            {overview && (overview.official_disclosures_count ?? 0) > 0 && (
              <span className="inline-flex items-center rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-semibold text-teal-800 ring-1 ring-inset ring-teal-200">
                {overview.official_disclosures_count} Parliament Q&amp;A Verified
              </span>
            )}
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">
            Public Employee Strength, Pay &amp; Postings
          </h1>
          <p className="text-sm text-slate-600 mt-1 max-w-3xl">
            Sanctioned vs. filled vs. vacant strength by Ministry, State &amp; Group (DoE Pay Research Unit &amp; Union Budget),
            direct Pay &amp; Pension outflow links into Phase 7 <code className="text-xs bg-slate-100 px-1 rounded">fiscal_flows</code>,
            and public IAS/IPS/PSU transfer circulars linked into <code className="text-xs bg-slate-100 px-1 rounded">entity_links</code>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={`${API_BASE}/exports/workforce?format=csv&dataset=${tab === "pay_pension" ? "pay_pension" : tab === "postings" ? "circulars" : "strength"}&fy=${encodeURIComponent(fy)}`}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </a>
          <Link
            href="/money-flow"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-indigo-50 border border-indigo-200 text-indigo-700 hover:bg-indigo-100"
          >
            <IndianRupee className="h-3.5 w-3.5" />
            Open Phase 7 Money Flow
          </Link>
        </div>
      </div>

      {/* DPDP Act 2023 Compliance Banner */}
      <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 px-4 py-3 flex items-start sm:items-center gap-2.5 text-xs text-emerald-900">
        <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5 sm:mt-0" />
        <span>
          <strong>Strict DPDP Act 2023 Compliance (Zero Private PII):</strong> Only aggregate departmental headcount
          (Group A/B/C), public gazette/ACC transfer orders, PSU board disclosures, and official{" "}
          <code className="bg-emerald-100 px-1 rounded">.gov.in</code> /{" "}
          <code className="bg-emerald-100 px-1 rounded">.nic.in</code> desk contacts are stored. Private mobile numbers,
          personal emails, Aadhaar, and PAN are automatically blocked pre-persistence.
        </span>
      </div>

      {/* Tab Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
        <div className="inline-flex flex-wrap rounded-xl bg-slate-200/70 p-1 text-xs font-medium gap-1">
          {(
            [
              { key: "strength", label: "Strength & Vacancies (Group A/B/C)", icon: Users },
              { key: "pay_pension", label: "Pay & Pension vs. Budget", icon: IndianRupee },
              { key: "postings", label: "Transfer Circulars & Nodal Officers", icon: FileText },
              { key: "compare", label: "Multi-Year Comparator", icon: ArrowLeftRight },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const active = tab === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => setTab(item.key)}
                className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg transition-colors ${
                  active ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>

        {(tab === "strength" || tab === "pay_pension") && (
          <div className="flex items-center gap-2">
            <select
              value={fy}
              onChange={(e) => setFy(e.target.value)}
              className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-800 focus:ring-2 focus:ring-indigo-500"
            >
              {(tab === "pay_pension" && payPension?.available_fiscal_years.length
                ? payPension.available_fiscal_years
                : availableYears
              ).map((yr) => (
                <option key={yr} value={yr}>
                  {yr}
                </option>
              ))}
            </select>

            {tab === "strength" && (
              <select
                value={entityLevel}
                onChange={(e) => setEntityLevel(e.target.value as "ALL" | "CENTRAL_MINISTRY" | "STATE_CADRE")}
                className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-800 focus:ring-2 focus:ring-indigo-500"
              >
                <option value="CENTRAL_MINISTRY">Central Ministries (PRU)</option>
                <option value="STATE_CADRE">State Cadres (12 States)</option>
                <option value="ALL">All Establishments</option>
              </select>
            )}
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">{error}</div>
      )}

      {/* TAB 1: STRENGTH & VACANCIES */}
      {tab === "strength" && (
        <div className="space-y-6">
          {overview && (
            <>
              {/* KPI Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs font-medium text-slate-500">Sanctioned Strength ({overview.fiscal_year})</p>
                  <p className="text-2xl font-bold text-slate-900 mt-1">{fmtLakhCount(overview.total_sanctioned)}</p>
                  <p className="text-[11px] text-slate-500 mt-0.5">{fmtIndianCount(overview.total_sanctioned)} posts</p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs font-medium text-slate-500">In-Position (Filled)</p>
                  <p className="text-2xl font-bold text-emerald-700 mt-1">{fmtLakhCount(overview.total_filled)}</p>
                  <p className="text-[11px] text-emerald-600 mt-0.5">
                    {(100 - overview.overall_vacancy_rate_pct).toFixed(1)}% occupancy
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs font-medium text-slate-500">Vacant Posts</p>
                  <p className="text-2xl font-bold text-rose-600 mt-1">{fmtLakhCount(overview.total_vacant)}</p>
                  <p className="text-[11px] text-rose-600 mt-0.5">{overview.overall_vacancy_rate_pct}% vacancy rate</p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs font-medium text-slate-500">Union Pay + Pension Share</p>
                  <p className="text-2xl font-bold text-indigo-700 mt-1">{overview.combined_share_of_rev_exp_pct}%</p>
                  <p className="text-[11px] text-slate-500 mt-0.5">of Union Revenue Expenditure</p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs font-medium text-slate-500">Public Circulars &amp; Nodal Officers</p>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {overview.total_posting_circulars} / {overview.total_nodal_officers}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">Linked into entity_links</p>
                </div>
              </div>

              {/* Group A / B / C Cards */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {overview.group_breakdown.map((g) => {
                  const fillPct = Math.max(0, Math.min(100, 100 - g.vacancy_rate_pct));
                  return (
                    <div key={g.service_group} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold uppercase tracking-wider text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded">
                          {g.service_group.replace("_", " ")}
                        </span>
                        <span className="text-xs font-semibold text-rose-600">{g.vacancy_rate_pct}% vacant</span>
                      </div>
                      <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                        <div>
                          <p className="text-slate-500">Sanctioned</p>
                          <p className="font-semibold text-slate-900">{fmtIndianCount(g.sanctioned_strength)}</p>
                        </div>
                        <div>
                          <p className="text-slate-500">Filled</p>
                          <p className="font-semibold text-emerald-700">{fmtIndianCount(g.filled_strength)}</p>
                        </div>
                        <div>
                          <p className="text-slate-500">Vacant</p>
                          <p className="font-semibold text-rose-600">{fmtIndianCount(g.vacant_strength)}</p>
                        </div>
                      </div>
                      <div className="mt-3 h-2 w-full rounded-full bg-rose-100 overflow-hidden">
                        <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${fillPct}%` }} />
                      </div>
                      <p className="mt-2 text-[11px] text-slate-500">
                        Est. Annual Pay Bill: <strong className="text-slate-700">{fmtCrore(g.pay_and_allowances_inr)}</strong>
                      </p>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {/* Filter & Search Bar */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-4 gap-3">
            <div className="sm:col-span-2 relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search Ministry, State, Department, or Demand No..."
                className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <select
              value={serviceGroup}
              onChange={(e) => setServiceGroup(e.target.value)}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white focus:ring-2 focus:ring-indigo-500"
            >
              <option value="ALL">All Groups (A / B / C)</option>
              <option value="GROUP_A">Group A (Gazetted Officers)</option>
              <option value="GROUP_B">Group B (Supervisory)</option>
              <option value="GROUP_C">Group C (Operations &amp; Staff)</option>
            </select>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white focus:ring-2 focus:ring-indigo-500"
            >
              <option value="sanctioned_desc">Sort: Largest Sanctioned</option>
              <option value="vacant_desc">Sort: Most Vacant Posts</option>
              <option value="vacancy_rate_desc">Sort: Highest Vacancy %</option>
              <option value="name_asc">Sort: Ministry / State A–Z</option>
            </select>
          </div>

          {/* Granular Table */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between text-xs text-slate-600">
              <span>
                Showing <strong>{strengthRows.length}</strong> of <strong>{strengthTotal}</strong> establishment rows for{" "}
                <strong>{fy}</strong>
              </span>
              <span className="text-slate-400">Source: DoE Pay Research Unit &amp; Union Budget Annexure 7</span>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  <tr>
                    <th className="px-4 py-3">Ministry / State &amp; Establishment</th>
                    <th className="px-4 py-3">Group</th>
                    <th className="px-4 py-3 text-right">Sanctioned</th>
                    <th className="px-4 py-3 text-right">Filled</th>
                    <th className="px-4 py-3 text-right">Vacant</th>
                    <th className="px-4 py-3">Fill vs. Vacancy</th>
                    <th className="px-4 py-3 text-right">Est. Annual Pay</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {loading && (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                        Loading workforce establishment data...
                      </td>
                    </tr>
                  )}
                  {!loading && strengthRows.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                        No matching workforce records found. Run <code className="bg-slate-100 px-1 rounded">make wave6</code> to ingest Phase 8 data.
                      </td>
                    </tr>
                  )}
                  {!loading &&
                    strengthRows.map((row) => {
                      const fillPct = Math.max(0, Math.min(100, 100 - row.vacancy_rate_pct));
                      return (
                        <tr key={row.strength_id} className="hover:bg-slate-50">
                          <td className="px-4 py-3">
                            <div className="flex items-center gap-2">
                              <span className="font-medium text-slate-900">{row.ministry_or_state}</span>
                              <ProvenanceBadge provenance={row.data_provenance || "ESTIMATE"} size="xs" />
                              {row.demand_no && (
                                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                                  {row.demand_no}
                                </span>
                              )}
                            </div>
                            <p className="text-xs text-slate-500">{row.department_name}</p>
                          </td>
                          <td className="px-4 py-3">
                            <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700">
                              {row.service_group.replace("_", " ")}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-slate-800">
                            {fmtIndianCount(row.sanctioned_strength)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-emerald-700">
                            {fmtIndianCount(row.filled_strength)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-rose-600 font-medium">
                            {fmtIndianCount(row.vacant_strength)}
                          </td>
                          <td className="px-4 py-3 min-w-[160px]">
                            <div className="flex items-center justify-between text-[11px] mb-1">
                              <span className="text-emerald-700 font-medium">{fillPct.toFixed(1)}% filled</span>
                              <span className="text-rose-600 font-semibold">{row.vacancy_rate_pct.toFixed(1)}% vac</span>
                            </div>
                            <div className="h-2 w-full rounded-full bg-rose-100 overflow-hidden">
                              <div className="h-full bg-emerald-500" style={{ width: `${fillPct}%` }} />
                            </div>
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-xs text-slate-700">
                            {fmtCrore(row.pay_and_allowances_inr)}
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: PAY & PENSION VS. BUDGET (PHASE 7 LINK) */}
      {tab === "pay_pension" && (
        <div className="space-y-6">
          {payPension && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs text-slate-500">Central Pay &amp; Allowances ({payPension.fiscal_year})</p>
                  <p className="text-2xl font-bold text-indigo-700 mt-1">
                    {fmtCrore(payPension.total_pay_and_allowances_inr)}
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs text-slate-500">Total Union Pensions (Civil + Defence + Rail)</p>
                  <p className="text-2xl font-bold text-amber-700 mt-1">{fmtCrore(payPension.total_pensions_inr)}</p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs text-slate-500">Combined Establishment Outflow</p>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {fmtCrore(payPension.combined_establishment_inr)}
                  </p>
                </div>
                <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
                  <p className="text-xs text-slate-500">Share of Union Revenue Expenditure</p>
                  <p className="text-2xl font-bold text-rose-600 mt-1">
                    {payPension.combined_share_of_rev_exp_pct}%
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    of {fmtCrore(payPension.revenue_expenditure_inr)} Rev. Exp
                  </p>
                </div>
              </div>

              {/* 10-Year SVG Stacked Bar Chart */}
              <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
                  <div>
                    <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                      <TrendingUp className="h-4 w-4 text-indigo-600" />
                      10-Year Union Pay &amp; Pension Outflow vs. Revenue Expenditure Share
                    </h2>
                    <p className="text-xs text-slate-500">
                      Reconciled against Phase 7 Union Revenue Expenditure (`FY2017-18` – `FY2026-27`).
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-3 text-[11px]">
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2.5 w-2.5 rounded-sm bg-indigo-600" /> Pay &amp; Allowances
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" /> Defence Pension
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" /> Civil Pension
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2.5 w-2.5 rounded-sm bg-sky-500" /> Railway Pension
                    </span>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <div className="min-w-[680px] grid grid-cols-10 gap-2 items-end h-56 pt-6 pb-2 px-2">
                    {payPension.trend.map((pt) => {
                      const payCr = Number(pt.pay_and_allowances_inr) / 1e7;
                      const defCr = Number(pt.defence_pension_inr) / 1e7;
                      const civCr = Number(pt.civil_pension_inr) / 1e7;
                      const railCr = Number(pt.railway_pension_inr) / 1e7;
                      const totCr = payCr + defCr + civCr + railCr;
                      const barHeightPct = Math.max(8, (totCr / maxTrendTotalCr) * 100);
                      const isSelected = pt.fiscal_year === payPension.fiscal_year;

                      return (
                        <button
                          key={pt.fiscal_year}
                          type="button"
                          onClick={() => setFy(pt.fiscal_year)}
                          className={`flex flex-col items-center group focus:outline-none ${
                            isSelected ? "opacity-100" : "opacity-85 hover:opacity-100"
                          }`}
                        >
                          <span className="text-[10px] font-bold text-rose-600 mb-1">
                            {pt.share_of_rev_exp_pct}%
                          </span>
                          <div className="w-full max-w-[44px] h-36 flex flex-col justify-end">
                            <div
                              className={`w-full rounded-t overflow-hidden flex flex-col justify-end transition-all ${
                                isSelected ? "ring-2 ring-indigo-600 ring-offset-1" : ""
                              }`}
                              style={{ height: `${barHeightPct}%` }}
                            >
                              <div style={{ height: `${(railCr / totCr) * 100}%` }} className="bg-sky-500 w-full" />
                              <div style={{ height: `${(civCr / totCr) * 100}%` }} className="bg-emerald-500 w-full" />
                              <div style={{ height: `${(defCr / totCr) * 100}%` }} className="bg-amber-500 w-full" />
                              <div style={{ height: `${(payCr / totCr) * 100}%` }} className="bg-indigo-600 w-full" />
                            </div>
                          </div>
                          <span className={`text-[10px] mt-1.5 font-medium ${isSelected ? "text-indigo-700 font-bold" : "text-slate-600"}`}>
                            {pt.fiscal_year.replace("FY", "")}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Linked Phase 7 Fiscal Flows Table */}
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                  <h3 className="text-sm font-bold text-slate-900">
                    Component Breakdown &amp; Phase 7 <code className="text-xs bg-slate-100 px-1 rounded">fiscal_flows</code> Links ({payPension.fiscal_year})
                  </h3>
                </div>
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      <tr>
                        <th className="px-4 py-3">Establishment / Pension Head</th>
                        <th className="px-4 py-3">Major Head &amp; Phase 7 Link</th>
                        <th className="px-4 py-3 text-right">Annual Outflow</th>
                        <th className="px-4 py-3 text-right">% of Rev. Exp</th>
                        <th className="px-4 py-3 text-right">Covered Headcount</th>
                        <th className="px-4 py-3 text-right">Per-Capita / Yr</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {payPension.components.map((c) => (
                        <tr key={c.outflow_id} className="hover:bg-slate-50">
                          <td className="px-4 py-3">
                            <p className="font-medium text-slate-900">{c.ministry_or_head}</p>
                            <p className="text-xs text-slate-500">{c.notes}</p>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap items-center gap-1.5">
                              {c.major_head_code && (
                                <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                                  MH {c.major_head_code}
                                </span>
                              )}
                              {c.linked_flow_code && (
                                <Link
                                  href="/money-flow"
                                  className="inline-flex items-center gap-1 text-[11px] font-mono px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 hover:bg-indigo-100"
                                >
                                  <Link2 className="h-3 w-3" />
                                  {c.linked_flow_code}
                                </Link>
                              )}
                            </div>
                            {c.linked_flow_category && (
                              <p className="text-[11px] text-slate-500 mt-0.5">
                                Linked Phase 7 Flow: {c.linked_flow_category} ({fmtCrore(c.linked_flow_amount_inr)})
                              </p>
                            )}
                          </td>
                          <td className="px-4 py-3 text-right font-mono font-semibold text-slate-900">
                            {fmtCrore(c.amount_inr)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-rose-600 font-semibold">
                            {c.share_of_rev_exp_pct.toFixed(2)}%
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-slate-700">
                            {fmtIndianCount(c.headcount_covered)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-xs text-slate-700">
                            {fmtPerCapitaLakh(c.per_capita_annual_inr)}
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

      {/* TAB 3: PUBLIC TRANSFER/POSTING CIRCULARS & NODAL OFFICERS */}
      {tab === "postings" && (
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-4 gap-3">
            <div className="sm:col-span-2 relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={postingQuery}
                onChange={(e) => setPostingQuery(e.target.value)}
                placeholder="Search order ref, IAS/IPS/PSU designation, ministry, or state..."
                className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <select
              value={cadreFilter}
              onChange={(e) => setCadreFilter(e.target.value)}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white"
            >
              <option value="ALL">All Cadres / Services</option>
              <option value="IAS">IAS</option>
              <option value="IPS">IPS</option>
              <option value="IFOS">IFoS</option>
              <option value="IRS">IRS</option>
              <option value="IRMS">IRMS</option>
              <option value="PSU_BOARD">PSU Board (Maharatna)</option>
            </select>
            <select
              value={circularType}
              onChange={(e) => setCircularType(e.target.value)}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white"
            >
              <option value="ALL">All Circular Types</option>
              <option value="APPOINTMENT">ACC Appointment</option>
              <option value="TRANSFER">Transfer Order</option>
              <option value="PSU_BOARD">PSU Board Disclosure</option>
              <option value="EMPANELMENT">Empanelment</option>
              <option value="NODAL_DESIGNATION">Nodal Designation</option>
            </select>
          </div>

          {/* Transfer & Posting Circulars Feed */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">
                Public Transfer / Posting Circulars &amp; Board Disclosures ({circulars.length})
              </h2>
              <span className="text-xs text-slate-500">Cross-linked into entity_links</span>
            </div>
            <div className="divide-y divide-slate-100">
              {loading && <p className="p-6 text-center text-sm text-slate-500">Loading circulars...</p>}
              {!loading && circulars.length === 0 && (
                <p className="p-6 text-center text-sm text-slate-500">No matching circulars found.</p>
              )}
              {!loading &&
                circulars.map((c) => (
                  <div key={c.circular_id} className="p-4 hover:bg-slate-50 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                          {c.order_ref_no}
                        </span>
                        <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700">
                          {c.cadre_service}
                        </span>
                        <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800">
                          {c.circular_type.replace("_", " ")}
                        </span>
                        {c.batch_year && (
                          <span className="text-[11px] text-slate-500">Batch {c.batch_year}</span>
                        )}
                        <span className="text-[11px] text-emerald-700 inline-flex items-center gap-1">
                          <Link2 className="h-3 w-3" /> {c.entity_links_count} graph links
                        </span>
                      </div>
                      <p className="font-semibold text-slate-900 text-sm">{c.title}</p>
                      <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-600">
                        <span className="bg-slate-100 px-2 py-0.5 rounded">
                          {c.from_designation || "Previous Cadre Post"}
                        </span>
                        <ArrowRight className="h-3.5 w-3.5 text-indigo-500 shrink-0" />
                        <span className="bg-indigo-50 text-indigo-800 font-medium px-2 py-0.5 rounded">
                          {c.to_designation} ({c.to_department})
                        </span>
                      </div>
                    </div>
                    <div className="flex items-center gap-3 shrink-0 text-xs text-slate-500">
                      <span>Effective: <strong className="text-slate-700">{c.effective_date}</strong></span>
                      {c.source_url && (
                        <a
                          href={c.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-indigo-600 hover:underline font-medium"
                        >
                          Source <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
            </div>
          </div>

          {/* Nodal Officer & Civil List Directory */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Building2 className="h-4 w-4 text-indigo-600" />
                Nodal Officer, Civil List &amp; PSU Board Directory ({nodalOfficers.length})
              </h2>
              <span className="text-xs text-emerald-700">Official Desk Emails &amp; Landlines Only</span>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  <tr>
                    <th className="px-4 py-3">Official Post &amp; Designation</th>
                    <th className="px-4 py-3">Cadre / Type</th>
                    <th className="px-4 py-3">Ministry / State</th>
                    <th className="px-4 py-3">Official Desk Contact</th>
                    <th className="px-4 py-3 text-right">Entity Links</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {nodalOfficers.map((o) => (
                    <tr key={o.record_id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{o.officer_name || "—"}</p>
                        <p className="text-xs text-indigo-700">{o.designation}</p>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          {o.cadre_service && (
                            <span className="text-[11px] font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                              {o.cadre_service}
                              {o.batch_year ? ` '${String(o.batch_year).slice(-2)}` : ""}
                            </span>
                          )}
                          {o.posting_type && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700">
                              {o.posting_type.replace("_", " ")}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-700">
                        <p className="font-medium">{o.ministry_or_state || "—"}</p>
                        <p className="text-slate-500">{o.department_name}</p>
                      </td>
                      <td className="px-4 py-3 text-xs font-mono text-slate-600 space-y-0.5">
                        <div>{o.office_email || "—"}</div>
                        {o.office_landline && (
                          <div className="inline-flex items-center gap-1 text-slate-500">
                            <Phone className="h-3 w-3" /> {o.office_landline}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right text-xs font-semibold text-emerald-700">
                        {o.entity_links_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: MULTI-YEAR COMPARATOR */}
      {tab === "compare" && (
        <div className="space-y-5">
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center gap-3">
            <span className="text-xs font-semibold text-slate-600">Compare Base Year:</span>
            <select
              value={fyA}
              onChange={(e) => setFyA(e.target.value)}
              className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-300 bg-white"
            >
              {availableYears.map((yr) => (
                <option key={yr} value={yr}>{yr}</option>
              ))}
            </select>
            <span className="text-xs font-semibold text-slate-600">vs. Target Year:</span>
            <select
              value={fyB}
              onChange={(e) => setFyB(e.target.value)}
              className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-300 bg-white"
            >
              {availableYears.map((yr) => (
                <option key={yr} value={yr}>{yr}</option>
              ))}
            </select>
            <select
              value={entityLevel}
              onChange={(e) => setEntityLevel(e.target.value as "ALL" | "CENTRAL_MINISTRY" | "STATE_CADRE")}
              className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-300 bg-white"
            >
              <option value="CENTRAL_MINISTRY">Central Ministries</option>
              <option value="STATE_CADRE">State Cadres</option>
              <option value="ALL">All Establishments</option>
            </select>
          </div>

          {comparison && (
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-bold text-slate-900">
                  Establishment Shift: {comparison.fy_a} → {comparison.fy_b}
                </span>
                <span className="text-slate-600">
                  Overall Vacancy Rate:{" "}
                  <strong>{comparison.vacancy_rate_a_pct}%</strong> →{" "}
                  <strong className="text-indigo-700">{comparison.vacancy_rate_b_pct}%</strong>
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    <tr>
                      <th className="px-4 py-3">Ministry / State</th>
                      <th className="px-4 py-3 text-right">Sanctioned ({comparison.fy_a})</th>
                      <th className="px-4 py-3 text-right">Sanctioned ({comparison.fy_b})</th>
                      <th className="px-4 py-3 text-right">Filled Delta</th>
                      <th className="px-4 py-3 text-right">Vacancy Rate Shift</th>
                      <th className="px-4 py-3 text-right">Pay Bill Growth</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {comparison.items.map((item) => (
                      <tr key={`${item.entity_level}-${item.ministry_or_state}`} className="hover:bg-slate-50">
                        <td className="px-4 py-3">
                          <p className="font-medium text-slate-900">{item.ministry_or_state}</p>
                          <p className="text-xs text-slate-500">{item.department_name}</p>
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-600">
                          {fmtIndianCount(item.sanctioned_a)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-900 font-medium">
                          {fmtIndianCount(item.sanctioned_b)}
                        </td>
                        <td
                          className={`px-4 py-3 text-right font-mono font-medium ${
                            item.filled_delta >= 0 ? "text-emerald-700" : "text-rose-600"
                          }`}
                        >
                          {item.filled_delta >= 0 ? "+" : ""}
                          {fmtIndianCount(item.filled_delta)}
                        </td>
                        <td
                          className={`px-4 py-3 text-right font-mono font-semibold ${
                            item.vacancy_rate_delta_pp <= 0 ? "text-emerald-700" : "text-rose-600"
                          }`}
                        >
                          {item.vacancy_rate_delta_pp > 0 ? "+" : ""}
                          {item.vacancy_rate_delta_pp.toFixed(2)} pp
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-indigo-700">
                          {item.pay_growth_pct !== null ? `+${item.pay_growth_pct.toFixed(1)}%` : "—"}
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
    </div>
  );
}
