"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Building2,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  IndianRupee,
  Link2,
  Search,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

type TabKey = "leaderboard" | "debarments" | "concentration";

interface ContractorItem {
  contractor_id: string;
  canonical_name: string;
  normalized_name: string;
  registration_id: string | null;
  entity_type: string;
  headquarters_state: string | null;
  primary_sector: string | null;
  total_awards_count: number;
  total_award_value_inr: string;
  active_debarments_count: number;
  historical_debarments_count: number;
  risk_score: number;
  risk_level: string;
  is_debarred: boolean;
  risk_flags: string[];
  single_bidder_awards: number;
  cag_audit_links: number;
  awarded_while_debarred: boolean;
  data_provenance: DataProvenance;
  updated_at: string;
}

interface ContractAwardItem {
  award_id: string;
  award_ref_no: string;
  tender_ref_no: string | null;
  tender_id: string | null;
  contractor_id: string;
  contractor_name: string | null;
  ministry_or_agency: string | null;
  title: string;
  sector: string | null;
  state: string | null;
  award_value_inr: string | null;
  bidder_count: number | null;
  award_date: string | null;
  completion_status: string;
  portal_source: string;
  source_url: string | null;
  data_provenance: DataProvenance;
}

interface DebarmentOrderItem {
  debarment_id: string;
  order_ref_no: string;
  contractor_id: string;
  contractor_name: string | null;
  issuing_authority: string;
  reason_category: string;
  reason_summary: string;
  order_date: string | null;
  debarment_start_date: string | null;
  debarment_end_date: string | null;
  is_active: boolean;
  severity: string;
  state: string | null;
  portal_source: string;
  source_url: string | null;
  data_provenance: DataProvenance;
}

interface AgencyConcentrationItem {
  ministry_or_agency: string;
  total_awards: number;
  unique_contractors: number;
  repeat_winners_count: number;
  total_value_inr: string;
  top_contractor_id: string;
  top_contractor_name: string;
  top_contractor_share_pct: number;
  hhi_score: number;
  single_bidder_awards: number;
  debarred_contractor_awards: number;
  concentration_risk: string;
}

interface ContractorsOverview {
  total_contractors: number;
  total_awards: number;
  total_award_value_inr: string;
  active_debarments_count: number;
  debarred_contractors_count: number;
  high_or_critical_risk_count: number;
  single_bidder_awards_count: number;
  awarded_while_debarred_count: number;
  data_provenance: DataProvenance;
  top_concentration_agencies: AgencyConcentrationItem[];
  recent_debarments: DebarmentOrderItem[];
}

interface ContractorDetail {
  contractor: ContractorItem;
  awards: ContractAwardItem[];
  debarments: DebarmentOrderItem[];
  entity_links: {
    link_id: string;
    target_type: string;
    target_id: string;
    target_label: string;
    relation_type: string;
    confidence_score: number;
  }[];
}

function fmtInrCr(raw: string | null | undefined): string {
  if (!raw) return "—";
  const val = Number(raw);
  if (!Number.isFinite(val) || val <= 0) return "₹0";
  const cr = val / 1e7;
  if (cr >= 100000) return `₹${(cr / 100000).toFixed(2)} Lakh Cr`;
  if (cr >= 1) return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: 2 })} Cr`;
  return `₹${(val / 1e5).toFixed(1)} L`;
}

function riskBadgeClasses(level: string): string {
  switch (level.toUpperCase()) {
    case "CRITICAL":
      return "bg-rose-100 text-rose-800 ring-rose-300";
    case "HIGH":
      return "bg-orange-100 text-orange-800 ring-orange-300";
    case "MEDIUM":
      return "bg-amber-100 text-amber-800 ring-amber-300";
    default:
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  }
}

export default function ContractorsPage() {
  const [activeTab, setActiveTab] = useState<TabKey>("leaderboard");
  const [overview, setOverview] = useState<ContractorsOverview | null>(null);
  const [contractors, setContractors] = useState<ContractorItem[]>([]);
  const [contractorsTotal, setContractorsTotal] = useState(0);
  const [debarments, setDebarments] = useState<DebarmentOrderItem[]>([]);
  const [debarmentsTotal, setDebarmentsTotal] = useState(0);
  const [concentration, setConcentration] = useState<AgencyConcentrationItem[]>([]);

  const [q, setQ] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [debarredOnly, setDebarredOnly] = useState(false);
  const [sort, setSort] = useState<"risk_desc" | "value_desc" | "awards_desc" | "name_asc">("risk_desc");
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ContractorDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadOverview = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/contractors/overview`);
      if (res.ok) {
        setOverview(await res.json());
      }
    } catch {
      // Ignore transient overview errors
    }
  }, []);

  const loadTabData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (activeTab === "leaderboard") {
        const params = new URLSearchParams({
          page: String(page),
          page_size: String(pageSize),
          sort,
        });
        if (q.trim()) params.set("q", q.trim());
        if (stateFilter.trim()) params.set("state", stateFilter.trim());
        if (riskFilter) params.set("risk_level", riskFilter);
        if (debarredOnly) params.set("debarred_only", "true");
        const res = await fetch(`${API_BASE}/contractors?${params.toString()}`);
        if (!res.ok) throw new Error(`Failed to load contractors (${res.status})`);
        const data = await res.json();
        setContractors(data.items || []);
        setContractorsTotal(Number(data.total || 0));
      } else if (activeTab === "debarments") {
        const params = new URLSearchParams({
          page: String(page),
          page_size: String(pageSize),
        });
        if (q.trim()) params.set("q", q.trim());
        if (debarredOnly) params.set("active_only", "true");
        const res = await fetch(`${API_BASE}/contractors/debarments?${params.toString()}`);
        if (!res.ok) throw new Error(`Failed to load debarment orders (${res.status})`);
        const data = await res.json();
        setDebarments(data.items || []);
        setDebarmentsTotal(Number(data.total || 0));
      } else {
        const params = new URLSearchParams({ min_awards: "1" });
        if (stateFilter.trim()) params.set("state", stateFilter.trim());
        const res = await fetch(`${API_BASE}/contractors/concentration?${params.toString()}`);
        if (!res.ok) throw new Error(`Failed to load concentration analytics (${res.status})`);
        setConcentration(await res.json());
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load contractor intelligence");
    } finally {
      setLoading(false);
    }
  }, [activeTab, page, sort, q, stateFilter, riskFilter, debarredOnly]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void loadTabData();
    }, 180);
    return () => clearTimeout(timer);
  }, [loadTabData]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let active = true;
    setDetailLoading(true);
    fetch(`${API_BASE}/contractors/${selectedId}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (active) setDetail(d);
      })
      .finally(() => {
        if (active) setDetailLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const totalItems = activeTab === "leaderboard" ? contractorsTotal : debarmentsTotal;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
              Contractor Award &amp; Debarment Intelligence
            </h1>
            {overview && <ProvenanceBadge provenance={overview.data_provenance} size="sm" />}
          </div>
          <p className="text-sm text-slate-600 mt-1">
            Follow public procurement awards (CPPP / GeM AOC), track active NHAI / Railways / GeM debarment orders,
            detect single-bidder patterns, and inspect agency repeat-winner concentration (HHI).
          </p>
        </div>

        <div className="flex items-center gap-2">
          <a
            href={`${API_BASE}/exports/contractors?format=csv`}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white text-slate-700 border border-slate-300 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </a>
          <a
            href={`${API_BASE}/exports/contractors?format=json`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-indigo-600 text-white hover:bg-indigo-700"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            JSON Feed
          </a>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500 flex items-center gap-1.5">
            <Building2 className="h-3.5 w-3.5 text-indigo-600" />
            Tracked Contractors
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-1">
            {(overview?.total_contractors ?? 0).toLocaleString("en-IN")}
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">
            {(overview?.total_awards ?? 0).toLocaleString("en-IN")} contract awards
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500 flex items-center gap-1.5">
            <IndianRupee className="h-3.5 w-3.5 text-emerald-600" />
            Total Award Value
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-1">
            {fmtInrCr(overview?.total_award_value_inr)}
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">CPPP &amp; GeM AOC ledger</div>
        </div>

        <div className="bg-white rounded-xl border border-rose-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-rose-700 flex items-center gap-1.5">
            <ShieldAlert className="h-3.5 w-3.5 text-rose-600" />
            Active Debarments
          </div>
          <div className="text-2xl font-bold text-rose-700 mt-1">
            {(overview?.active_debarments_count ?? 0).toLocaleString("en-IN")}
          </div>
          <div className="text-[11px] text-rose-600 mt-0.5">
            {(overview?.debarred_contractors_count ?? 0).toLocaleString("en-IN")} firms currently banned
          </div>
        </div>

        <div className="bg-white rounded-xl border border-orange-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-orange-700 flex items-center gap-1.5">
            <AlertTriangle className="h-3.5 w-3.5 text-orange-600" />
            High / Critical Risk
          </div>
          <div className="text-2xl font-bold text-orange-700 mt-1">
            {(overview?.high_or_critical_risk_count ?? 0).toLocaleString("en-IN")}
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">Composite score &ge; 45</div>
        </div>

        <div className="bg-white rounded-xl border border-amber-200 p-4 shadow-sm">
          <div className="text-xs font-medium text-amber-800">Single-Bidder Awards</div>
          <div className="text-2xl font-bold text-amber-800 mt-1">
            {(overview?.single_bidder_awards_count ?? 0).toLocaleString("en-IN")}
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">Only 1 bidder participated</div>
        </div>

        <div className="bg-white rounded-xl border border-rose-300 bg-rose-50/40 p-4 shadow-sm">
          <div className="text-xs font-medium text-rose-800">Awarded While Debarred</div>
          <div className="text-2xl font-bold text-rose-800 mt-1">
            {(overview?.awarded_while_debarred_count ?? 0).toLocaleString("en-IN")}
          </div>
          <div className="text-[11px] text-rose-700 mt-0.5">Critical red-flag overlap</div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-2">
        {(
          [
            ["leaderboard", "Contractor Leaderboard & Risk"],
            ["debarments", "Debarment & Banning Watchlist"],
            ["concentration", "Agency Concentration (HHI)"],
          ] as [TabKey, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => {
              setActiveTab(key);
              setPage(1);
            }}
            className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-colors ${
              activeTab === key
                ? "bg-indigo-600 text-white shadow-sm"
                : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Filter Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center gap-3">
        {activeTab !== "concentration" && (
          <div className="relative flex-1 min-w-[220px]">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder={
                activeTab === "leaderboard"
                  ? "Search contractor name or CIN / GSTIN / GeM ID..."
                  : "Search firm, order ref no, or debarment reason..."
              }
              className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
        )}

        {activeTab !== "debarments" && (
          <input
            type="text"
            value={stateFilter}
            onChange={(e) => {
              setStateFilter(e.target.value);
              setPage(1);
            }}
            placeholder="State (e.g. Uttar Pradesh)"
            className="px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        )}

        {activeTab === "leaderboard" && (
          <>
            <select
              value={riskFilter}
              onChange={(e) => {
                setRiskFilter(e.target.value);
                setPage(1);
              }}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="">All Risk Levels</option>
              <option value="CRITICAL">Critical</option>
              <option value="HIGH">High</option>
              <option value="MEDIUM">Medium</option>
              <option value="LOW">Low</option>
            </select>

            <select
              value={sort}
              onChange={(e) => {
                setSort(e.target.value as "risk_desc" | "value_desc" | "awards_desc" | "name_asc");
                setPage(1);
              }}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="risk_desc">Sort: Highest Risk</option>
              <option value="value_desc">Sort: Highest Award Value</option>
              <option value="awards_desc">Sort: Most Awards</option>
              <option value="name_asc">Sort: Name (A–Z)</option>
            </select>
          </>
        )}

        {activeTab !== "concentration" && (
          <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={debarredOnly}
              onChange={(e) => {
                setDebarredOnly(e.target.checked);
                setPage(1);
              }}
              className="rounded border-slate-300 text-rose-600 focus:ring-rose-500"
            />
            {activeTab === "leaderboard" ? "Actively Debarred Only" : "Active Orders Only"}
          </label>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>
      )}

      {/* Tab Content */}
      {loading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          Loading contractor intelligence...
        </div>
      ) : activeTab === "leaderboard" ? (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-slate-600 text-xs uppercase border-b border-slate-200">
              <tr>
                <th className="px-4 py-3">Contractor</th>
                <th className="px-4 py-3">State / Sector</th>
                <th className="px-4 py-3 text-right">Awards</th>
                <th className="px-4 py-3 text-right">Total Value</th>
                <th className="px-4 py-3 text-center">Debarments</th>
                <th className="px-4 py-3">Risk Score &amp; Flags</th>
                <th className="px-4 py-3">Provenance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {contractors.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                    No contractor records match the current filters. Run{" "}
                    <code className="px-1.5 py-0.5 rounded bg-slate-100 text-xs">make phase10-2</code> to ingest CPPP
                    AOC &amp; debarment watchlists.
                  </td>
                </tr>
              ) : (
                contractors.map((c) => (
                  <tr
                    key={c.contractor_id}
                    onClick={() => setSelectedId(c.contractor_id)}
                    className="hover:bg-indigo-50/40 cursor-pointer transition-colors"
                  >
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{c.canonical_name}</div>
                      <div className="text-xs text-slate-500">
                        {c.entity_type}
                        {c.registration_id ? ` · ${c.registration_id}` : ""}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      <div>{c.headquarters_state || "India"}</div>
                      <div className="text-xs text-slate-500">{c.primary_sector || "Public Works"}</div>
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-slate-900">
                      {c.total_awards_count}
                      {c.single_bidder_awards > 0 && (
                        <div className="text-[11px] text-amber-700">{c.single_bidder_awards} single-bid</div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-900">
                      {fmtInrCr(c.total_award_value_inr)}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {c.is_debarred ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-rose-100 text-rose-800 ring-1 ring-inset ring-rose-300">
                          <ShieldAlert className="h-3 w-3" />
                          {c.active_debarments_count} Active
                        </span>
                      ) : c.historical_debarments_count > 0 ? (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-amber-50 text-amber-800 ring-1 ring-inset ring-amber-200">
                          {c.historical_debarments_count} Past
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200">
                          <ShieldCheck className="h-3 w-3" />
                          Clear
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <span
                          className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold ring-1 ring-inset ${riskBadgeClasses(c.risk_level)}`}
                        >
                          {c.risk_level} ({c.risk_score.toFixed(0)})
                        </span>
                      </div>
                      {c.risk_flags.length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-1">
                          {c.risk_flags.slice(0, 2).map((flag) => (
                            <span
                              key={flag}
                              className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px] font-medium"
                            >
                              {flag.replace(/_/g, " ")}
                            </span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <ProvenanceBadge provenance={c.data_provenance} />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : activeTab === "debarments" ? (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-slate-600 text-xs uppercase border-b border-slate-200">
              <tr>
                <th className="px-4 py-3">Order Ref &amp; Firm</th>
                <th className="px-4 py-3">Issuing Authority</th>
                <th className="px-4 py-3">Reason &amp; Summary</th>
                <th className="px-4 py-3">Ban Window</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {debarments.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    No debarment orders found.
                  </td>
                </tr>
              ) : (
                debarments.map((d) => (
                  <tr
                    key={d.debarment_id}
                    onClick={() => setSelectedId(d.contractor_id)}
                    className="hover:bg-rose-50/30 cursor-pointer"
                  >
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{d.contractor_name || "Contractor"}</div>
                      <div className="text-xs text-slate-500 font-mono">{d.order_ref_no}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      <div>{d.issuing_authority}</div>
                      {d.state && <div className="text-xs text-slate-500">{d.state}</div>}
                    </td>
                    <td className="px-4 py-3 max-w-md">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-bold ring-1 ring-inset mb-1 ${riskBadgeClasses(d.severity)}`}
                      >
                        {d.reason_category.replace(/_/g, " ")}
                      </span>
                      <p className="text-xs text-slate-600 line-clamp-2">{d.reason_summary}</p>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">
                      <div>Start: {d.debarment_start_date || d.order_date || "—"}</div>
                      <div>End: {d.debarment_end_date || "Indefinite"}</div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full text-xs font-semibold ring-1 ring-inset ${
                          d.is_active
                            ? "bg-rose-100 text-rose-800 ring-rose-300"
                            : "bg-slate-100 text-slate-600 ring-slate-200"
                        }`}
                      >
                        {d.is_active ? "Active Ban" : "Expired"}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <ProvenanceBadge provenance={d.data_provenance} />
                        {d.source_url && (
                          <a
                            href={d.source_url}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="text-indigo-600 hover:text-indigo-800"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-slate-600 text-xs uppercase border-b border-slate-200">
              <tr>
                <th className="px-4 py-3">Procuring Ministry / Agency</th>
                <th className="px-4 py-3 text-right">Awards / Firms</th>
                <th className="px-4 py-3 text-right">Total Value</th>
                <th className="px-4 py-3">Top Repeat Winner</th>
                <th className="px-4 py-3 text-right">HHI (0–10,000)</th>
                <th className="px-4 py-3 text-center">Red Flags</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {concentration.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    No agency concentration records yet.
                  </td>
                </tr>
              ) : (
                concentration.map((row) => (
                  <tr key={row.ministry_or_agency} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-medium text-slate-900">{row.ministry_or_agency}</td>
                    <td className="px-4 py-3 text-right text-slate-700">
                      {row.total_awards} awards · {row.unique_contractors} firms
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-900">
                      {fmtInrCr(row.total_value_inr)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{row.top_contractor_name}</div>
                      <div className="text-xs text-slate-500">
                        {row.top_contractor_share_pct.toFixed(1)}% value share
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full text-xs font-bold ring-1 ring-inset ${riskBadgeClasses(row.concentration_risk)}`}
                      >
                        {row.hhi_score.toLocaleString("en-IN")} ({row.concentration_risk})
                      </span>
                    </td>
                    <td className="px-4 py-3 text-center text-xs text-slate-700">
                      <div>{row.single_bidder_awards} single-bid</div>
                      {row.debarred_contractor_awards > 0 && (
                        <div className="text-rose-700 font-semibold">
                          {row.debarred_contractor_awards} debarred
                        </div>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {activeTab !== "concentration" && totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-slate-600">
          <span>
            Page {page} of {totalPages} ({totalItems.toLocaleString("en-IN")} total)
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Contractor Dossier Slide-Over Drawer */}
      {selectedId && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
          <div className="w-full max-w-2xl bg-white h-full shadow-2xl border-l border-slate-200 overflow-y-auto p-6 space-y-6">
            <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4">
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  {detail?.contractor.canonical_name || "Contractor Dossier"}
                </h2>
                {detail && (
                  <div className="flex items-center gap-2 flex-wrap mt-1">
                    <span
                      className={`inline-flex px-2 py-0.5 rounded-full text-xs font-bold ring-1 ring-inset ${riskBadgeClasses(detail.contractor.risk_level)}`}
                    >
                      {detail.contractor.risk_level} RISK ({detail.contractor.risk_score.toFixed(0)}/100)
                    </span>
                    <ProvenanceBadge provenance={detail.contractor.data_provenance} />
                    {detail.contractor.registration_id && (
                      <span className="text-xs font-mono text-slate-500">
                        {detail.contractor.registration_id}
                      </span>
                    )}
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {detailLoading || !detail ? (
              <div className="py-12 text-center text-sm text-slate-500">Loading contractor dossier...</div>
            ) : (
              <>
                {detail.contractor.risk_flags.length > 0 && (
                  <div className="rounded-xl border border-rose-200 bg-rose-50/60 p-3.5">
                    <div className="text-xs font-semibold text-rose-800 uppercase tracking-wide mb-2">
                      Triggered Risk Indicators
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {detail.contractor.risk_flags.map((f) => (
                        <span
                          key={f}
                          className="px-2 py-0.5 rounded-full bg-white text-rose-800 border border-rose-200 text-xs font-semibold"
                        >
                          {f.replace(/_/g, " ")}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div>
                  <h3 className="text-sm font-bold text-slate-900 mb-2">
                    Debarment &amp; Banning Orders ({detail.debarments.length})
                  </h3>
                  {detail.debarments.length === 0 ? (
                    <p className="text-xs text-slate-500">No debarment or suspension orders recorded.</p>
                  ) : (
                    <div className="space-y-2">
                      {detail.debarments.map((d) => (
                        <div
                          key={d.debarment_id}
                          className="rounded-lg border border-rose-200 bg-rose-50/40 p-3 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-rose-900">
                              {d.issuing_authority} · {d.order_ref_no}
                            </span>
                            <span className="font-bold text-rose-700">
                              {d.is_active ? "ACTIVE" : "EXPIRED"}
                            </span>
                          </div>
                          <p className="text-slate-700">{d.reason_summary}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="text-sm font-bold text-slate-900 mb-2">
                    Contract Awards History ({detail.awards.length})
                  </h3>
                  {detail.awards.length === 0 ? (
                    <p className="text-xs text-slate-500">No contract awards linked yet.</p>
                  ) : (
                    <div className="space-y-2">
                      {detail.awards.map((a) => (
                        <div key={a.award_id} className="rounded-lg border border-slate-200 p-3 text-xs space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-900">{a.title}</span>
                            <span className="font-bold text-indigo-700 whitespace-nowrap">
                              {fmtInrCr(a.award_value_inr)}
                            </span>
                          </div>
                          <div className="text-slate-500 flex flex-wrap gap-2">
                            <span>{a.ministry_or_agency || "CPPP"}</span>
                            {a.state && <span>· {a.state}</span>}
                            {a.award_date && <span>· {a.award_date}</span>}
                            {a.bidder_count !== null && (
                              <span className={a.bidder_count === 1 ? "text-amber-700 font-semibold" : ""}>
                                · {a.bidder_count} bidder{a.bidder_count === 1 ? "" : "s"}
                              </span>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="text-sm font-bold text-slate-900 mb-2 flex items-center gap-1.5">
                    <Link2 className="h-4 w-4 text-indigo-600" />
                    Cross-Wired Entity Graph ({detail.entity_links.length})
                  </h3>
                  {detail.entity_links.length === 0 ? (
                    <p className="text-xs text-slate-500">No cross-entity graph links recorded yet.</p>
                  ) : (
                    <div className="space-y-1.5">
                      {detail.entity_links.map((lk) => (
                        <div
                          key={lk.link_id}
                          className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 border border-slate-200 px-3 py-2 text-xs"
                        >
                          <div className="min-w-0">
                            <span className="font-mono text-[10px] text-indigo-700 mr-2">{lk.relation_type}</span>
                            <span className="text-slate-800">{lk.target_label}</span>
                          </div>
                          <span className="text-[10px] text-slate-500 shrink-0">{lk.target_type}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
