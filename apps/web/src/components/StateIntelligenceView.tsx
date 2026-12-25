"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  ExternalLink,
  FileText,
  FolderKanban,
  IndianRupee,
  Landmark,
  MapPin,
  Radar,
  TrendingUp,
  Users,
} from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";
import { StateDistrictDrilldown } from "@/components/StateDistrictDrilldown";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface StateDevolutionHistoryPoint {
  fiscal_year: string;
  fc_cycle: string;
  devolution_share_pct: number;
  tax_devolution_inr: string;
  fc_grants_inr: string;
  capex_loan_inr: string;
  total_transfer_inr: string;
}

interface StateDevolutionSummary {
  fiscal_year: string;
  compare_fy: string | null;
  fc_cycle: string;
  devolution_share_pct: number;
  compare_devolution_share_pct: number | null;
  share_shift_pp: number | null;
  tax_devolution_inr: string;
  fc_grants_inr: string;
  capex_loan_inr: string;
  total_transfer_inr: string;
  compare_total_transfer_inr: string | null;
  pct_change: number | null;
  history: StateDevolutionHistoryPoint[];
}

interface StateWorkforceGroup {
  service_group: string;
  sanctioned_strength: number;
  filled_strength: number;
  vacant_strength: number;
  vacancy_rate_pct: number;
}

interface StateWorkforceSummary {
  fiscal_year: string;
  entity_level: string;
  ministry_or_state: string;
  total_sanctioned: number;
  total_filled: number;
  total_vacant: number;
  vacancy_rate_pct: number;
  pay_and_allowances_inr: string | null;
  groups: StateWorkforceGroup[];
}

interface StateTenderItem {
  tender_id: string;
  official_ref_no: string;
  title: string;
  department_name: string | null;
  estimated_value_inr: string | null;
  status: string;
  district: string | null;
  data_provenance?: DataProvenance;
}

interface StateProjectItem {
  project_id: string;
  official_project_code: string | null;
  name: string;
  sector: string;
  sanctioned_budget_inr: string | null;
  status: string;
  district: string | null;
}

interface StateSignalItem {
  signal_id: string;
  scraper_code: string;
  signal_type: string;
  title: string;
  title_en: string | null;
  title_hi: string | null;
  summary: string | null;
  ministry_or_agency: string | null;
  amount_inr: string | null;
  severity_or_tag: string;
  published_at: string | null;
  scraped_at: string;
  source_url: string;
  data_provenance?: DataProvenance;
}

interface StateBorrowingAuctionItem {
  auction_ref_no: string;
  security_name: string;
  auction_date: string | null;
  tenor_years: number | null;
  accepted_amount_inr: string | null;
  cut_off_yield_pct: number | null;
  spread_over_gsec_bps: number | null;
  bid_cover_ratio: number | null;
  source_url: string | null;
  data_provenance?: DataProvenance;
}

interface StateBorrowingYieldSummary {
  auction_count: number;
  total_sdl_raised_inr: string;
  latest_cut_off_yield_pct: number | null;
  avg_cut_off_yield_pct: number | null;
  benchmark_10y_gsec_yield_pct: number | null;
  latest_spread_bps: number | null;
  avg_spread_bps: number | null;
  latest_auction_date: string | null;
  data_provenance?: DataProvenance;
  recent_auctions: StateBorrowingAuctionItem[];
}

export interface StateIntelligenceData {
  state: string;
  fiscal_year: string;
  fc_devolution: StateDevolutionSummary | null;
  workforce: StateWorkforceSummary | null;
  tender_count: number;
  tender_total_value_inr: string;
  tenders: StateTenderItem[];
  project_count: number;
  project_total_budget_inr: string;
  projects: StateProjectItem[];
  signals_count: number;
  signals: StateSignalItem[];
  devolution_provenance?: DataProvenance;
  workforce_provenance?: DataProvenance;
  borrowing_yields?: StateBorrowingYieldSummary | null;
}

interface StateIntelligenceViewProps {
  stateName: string;
  onSelectTender?: (tenderId: string) => void;
  onSelectProject?: (projectId: string) => void;
  onSelectSignal?: (signalId: string) => void;
}

function fmtInr(valStr: string | number | null | undefined): string {
  if (valStr == null || valStr === "") return "—";
  const val = Number(valStr);
  if (!Number.isFinite(val) || val <= 0) return "₹0";
  const cr = val / 1e7;
  if (cr >= 100000) return `₹${(cr / 100000).toFixed(2)} Lakh Cr`;
  if (cr >= 1) return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: 1 })} Cr`;
  return `₹${(val / 1e5).toFixed(1)} Lakh`;
}

function severityClasses(tag: string): string {
  switch (tag) {
    case "AUDIT_RED_FLAG":
      return "bg-rose-50 text-rose-700 ring-rose-200";
    case "SOVEREIGN_DEBT":
      return "bg-amber-50 text-amber-800 ring-amber-200";
    case "CABINET_DECISION":
      return "bg-indigo-50 text-indigo-700 ring-indigo-200";
    case "TENDER_NOTICE":
      return "bg-cyan-50 text-cyan-800 ring-cyan-200";
    case "LEGISLATIVE_BILL":
      return "bg-violet-50 text-violet-700 ring-violet-200";
    case "PARLIAMENT_DISCLOSURE":
      return "bg-teal-50 text-teal-800 ring-teal-200";
    case "FISCAL_ACTUAL":
      return "bg-blue-50 text-blue-800 ring-blue-200";
    default:
      return "bg-slate-100 text-slate-600 ring-slate-200";
  }
}

export function StateIntelligenceView({
  stateName,
  onSelectTender,
  onSelectProject,
  onSelectSignal,
}: StateIntelligenceViewProps) {
  const { locale } = useLanguage();
  const [data, setData] = useState<StateIntelligenceData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"projects" | "tenders">("projects");

  useEffect(() => {
    if (!stateName) return;
    let active = true;
    setLoading(true);
    setError(null);
    fetch(`${API_BASE}/geo/states/${encodeURIComponent(stateName)}/intelligence?fy=FY2026-27`)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((json: StateIntelligenceData) => {
        if (active) setData(json);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load state intelligence");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [stateName]);

  if (loading) {
    return (
      <div className="space-y-4 py-6">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-24 rounded-xl bg-slate-200/70 animate-pulse" />
          ))}
        </div>
        <div className="h-44 rounded-xl bg-slate-200/70 animate-pulse" />
        <div className="h-44 rounded-xl bg-slate-200/70 animate-pulse" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error || `Unable to load state intelligence for ${stateName}.`}
      </div>
    );
  }

  const fc = data.fc_devolution;
  const wf = data.workforce;
  const maxHistoryVal = fc?.history.reduce((m, h) => Math.max(m, Number(h.total_transfer_inr) || 0), 0) || 1;

  return (
    <div className="space-y-5">
      {/* 4-Pillar Executive Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-sm">
          <div className="flex items-center justify-between text-[11px] text-slate-500">
            <span className="inline-flex items-center gap-1.5">FC Devolution ({fc?.fiscal_year || "FY26-27"}) <ProvenanceBadge provenance={data.devolution_provenance || "ESTIMATE"} /></span>
            <Landmark className="h-3.5 w-3.5 text-emerald-600" />
          </div>
          <p className="text-lg font-bold text-slate-900 mt-1.5">
            {fc ? fmtInr(fc.total_transfer_inr) : "UT / N/A"}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {fc ? `${fc.devolution_share_pct.toFixed(2)}% share (${fc.fc_cycle.replace("_", " ")})` : "Central UT budget"}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-sm">
          <div className="flex items-center justify-between text-[11px] text-slate-500">
            <span>State Vacancies</span>
            <Users className="h-3.5 w-3.5 text-amber-600" />
          </div>
          <p className="text-lg font-bold text-slate-900 mt-1.5">
            {wf ? wf.total_vacant.toLocaleString("en-IN") : "—"}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {wf ? `${wf.vacancy_rate_pct.toFixed(1)}% of ${wf.total_sanctioned.toLocaleString("en-IN")}` : "No state cadre row"}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-sm">
          <div className="flex items-center justify-between text-[11px] text-slate-500">
            <span>Projects &amp; Tenders</span>
            <FolderKanban className="h-3.5 w-3.5 text-indigo-600" />
          </div>
          <p className="text-lg font-bold text-slate-900 mt-1.5">
            {data.project_count}P · {data.tender_count}T
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {fmtInr(data.project_total_budget_inr)} capex
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-sm">
          <div className="flex items-center justify-between text-[11px] text-slate-500">
            <span>Live Civic Signals</span>
            <Radar className="h-3.5 w-3.5 text-rose-600" />
          </div>
          <p className="text-lg font-bold text-slate-900 mt-1.5">{data.signals_count}</p>
          <p className="text-[11px] text-slate-500 mt-0.5">Phase 9.2 real-time feed</p>
        </div>
      </div>

      {/* PILLAR 1: Phase 7.2 Finance Commission Devolution */}
      <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-emerald-600" />
            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-800">
              Phase 7.2 · Finance Commission Devolution &amp; Transfers
            </h3>
          </div>
          <Link
            href="/money-flow"
            className="text-[11px] font-semibold text-indigo-600 hover:underline inline-flex items-center gap-1"
          >
            Full Money Flow
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        {!fc ? (
          <p className="p-4 text-xs text-slate-500">
            Union Territory or non-devolution jurisdiction — funded directly under Union Demand for Grants.
          </p>
        ) : (
          <div className="p-4 space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-lg bg-emerald-50/70 border border-emerald-200 p-3">
                <p className="text-[10px] font-semibold uppercase text-emerald-700">Tax Devolution</p>
                <p className="text-sm font-bold text-slate-900 mt-0.5">{fmtInr(fc.tax_devolution_inr)}</p>
              </div>
              <div className="rounded-lg bg-sky-50/70 border border-sky-200 p-3">
                <p className="text-[10px] font-semibold uppercase text-sky-700">FC Grants</p>
                <p className="text-sm font-bold text-slate-900 mt-0.5">{fmtInr(fc.fc_grants_inr)}</p>
              </div>
              <div className="rounded-lg bg-indigo-50/70 border border-indigo-200 p-3">
                <p className="text-[10px] font-semibold uppercase text-indigo-700">50-Yr Capex Loan</p>
                <p className="text-sm font-bold text-slate-900 mt-0.5">{fmtInr(fc.capex_loan_inr)}</p>
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
                <p className="text-[10px] font-semibold uppercase text-slate-600">YoY Change</p>
                <p className="text-sm font-bold text-slate-900 mt-0.5">
                  {fc.pct_change != null ? `${fc.pct_change >= 0 ? "+" : ""}${fc.pct_change.toFixed(1)}%` : "—"}
                </p>
                {fc.share_shift_pp != null && (
                  <p className="text-[10px] text-slate-500">
                    Share {fc.share_shift_pp >= 0 ? "+" : ""}
                    {fc.share_shift_pp.toFixed(2)} pp
                  </p>
                )}
              </div>
            </div>

            {fc.history.length > 1 && (
              <div>
                <p className="text-[11px] font-medium text-slate-500 mb-2">
                  10-Year Total Central Transfer Trajectory ({fc.history[0].fiscal_year} →{" "}
                  {fc.history[fc.history.length - 1].fiscal_year})
                </p>
                <div className="flex items-end gap-1.5 h-20 pt-2">
                  {fc.history.map((pt) => {
                    const hPct = Math.max(12, Math.round(((Number(pt.total_transfer_inr) || 0) / maxHistoryVal) * 100));
                    return (
                      <div key={pt.fiscal_year} className="flex-1 flex flex-col items-center gap-1 group">
                        <div
                          title={`${pt.fiscal_year}: ${fmtInr(pt.total_transfer_inr)} (${pt.devolution_share_pct}% share)`}
                          className="w-full rounded-t bg-emerald-500/80 group-hover:bg-emerald-600 transition-colors"
                          style={{ height: `${hPct}%` }}
                        />
                        <span className="text-[9px] font-mono text-slate-500">
                          {pt.fiscal_year.replace("FY20", "")}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}
      </section>

      {/* PILLAR 2: Phase 8 State Workforce Vacancies */}
      <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Users className="h-4 w-4 text-amber-600" />
            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-800">
              Phase 8 · State Workforce Strength &amp; Vacancies <ProvenanceBadge provenance={data.workforce_provenance || "ESTIMATE"} className="ml-1.5" />
            </h3>
          </div>
          <Link
            href="/workforce"
            className="text-[11px] font-semibold text-indigo-600 hover:underline inline-flex items-center gap-1"
          >
            Workforce Explorer
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        {!wf ? (
          <p className="p-4 text-xs text-slate-500">
            State-level cadre vacancy breakdown is not yet ingested for {data.state}.
          </p>
        ) : (
          <div className="p-4 space-y-3">
            <div className="grid grid-cols-3 gap-2.5 text-center">
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                <p className="text-[10px] uppercase text-slate-500">Sanctioned</p>
                <p className="text-sm font-bold text-slate-900 mt-0.5">
                  {wf.total_sanctioned.toLocaleString("en-IN")}
                </p>
              </div>
              <div className="rounded-lg bg-emerald-50/70 border border-emerald-200 p-2.5">
                <p className="text-[10px] uppercase text-emerald-700">Filled</p>
                <p className="text-sm font-bold text-emerald-800 mt-0.5">
                  {wf.total_filled.toLocaleString("en-IN")}
                </p>
              </div>
              <div className="rounded-lg bg-rose-50/70 border border-rose-200 p-2.5">
                <p className="text-[10px] uppercase text-rose-700">Vacant ({wf.vacancy_rate_pct.toFixed(1)}%)</p>
                <p className="text-sm font-bold text-rose-800 mt-0.5">
                  {wf.total_vacant.toLocaleString("en-IN")}
                </p>
              </div>
            </div>

            {wf.groups.length > 0 && (
              <div className="space-y-2 pt-1">
                {wf.groups.map((g) => (
                  <div key={g.service_group} className="text-xs">
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-semibold text-slate-700">{g.service_group.replace("_", " ")}</span>
                      <span className="text-[11px] text-slate-500">
                        {g.vacant_strength.toLocaleString("en-IN")} vacant /{" "}
                        {g.sanctioned_strength.toLocaleString("en-IN")} ({g.vacancy_rate_pct.toFixed(1)}%)
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-rose-100 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-emerald-500"
                        style={{ width: `${Math.min(100, Math.max(4, 100 - g.vacancy_rate_pct))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* PILLAR 3: Projects & Tenders */}
      <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex rounded-lg bg-slate-200/70 p-0.5 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setActiveTab("projects")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md transition-colors ${
                activeTab === "projects" ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600"
              }`}
            >
              <FolderKanban className="h-3.5 w-3.5" />
              Projects ({data.project_count})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("tenders")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md transition-colors ${
                activeTab === "tenders" ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600"
              }`}
            >
              <FileText className="h-3.5 w-3.5" />
              Tenders ({data.tender_count})
            </button>
          </div>

          <Link
            href={
              activeTab === "projects"
                ? `/projects?state=${encodeURIComponent(data.state)}`
                : `/tenders?state=${encodeURIComponent(data.state)}`
            }
            className="text-[11px] font-semibold text-indigo-600 hover:underline inline-flex items-center gap-1"
          >
            View All in {data.state}
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        {activeTab === "projects" ? (
          <div className="divide-y divide-slate-100">
            {data.projects.length === 0 ? (
              <p className="p-4 text-xs text-slate-500">No tracked projects for {data.state} yet.</p>
            ) : (
              data.projects.map((p) => (
                <button
                  key={p.project_id}
                  type="button"
                  onClick={() => onSelectProject?.(p.project_id)}
                  className="w-full text-left px-4 py-3 hover:bg-slate-50 transition-colors flex items-start justify-between gap-3"
                >
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-slate-900 line-clamp-1">{p.name}</p>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {p.sector}
                      {p.district ? ` · ${p.district}` : ""}
                    </p>
                  </div>
                  <div className="text-right shrink-0">
                    <p className="text-xs font-bold text-slate-900">{fmtInr(p.sanctioned_budget_inr)}</p>
                    <span className="text-[10px] font-semibold text-emerald-700">{p.status}</span>
                  </div>
                </button>
              ))
            )}
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {data.tenders.length === 0 ? (
              <p className="p-4 text-xs text-slate-500">No tracked tenders for {data.state} yet.</p>
            ) : (
              data.tenders.map((t) => (
                <button
                  key={t.tender_id}
                  type="button"
                  onClick={() => onSelectTender?.(t.tender_id)}
                  className="w-full text-left px-4 py-3 hover:bg-slate-50 transition-colors flex items-start justify-between gap-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <p className="text-xs font-semibold text-slate-900 line-clamp-1">{t.title}</p>
                      <ProvenanceBadge provenance={t.data_provenance} />
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      <span className="font-mono">{t.official_ref_no}</span>
                      {t.district ? ` · ${t.district}` : ""}
                    </p>
                  </div>
                  <div className="text-right shrink-0">
                    <p className="text-xs font-bold text-slate-900">{fmtInr(t.estimated_value_inr)}</p>
                    <span className="text-[10px] font-semibold text-blue-700">{t.status}</span>
                  </div>
                </button>
              ))
            )}
          </div>
        )}
      </section>

      {/* PILLAR 4: Phase 9.2 Live Scraped Signals */}
      <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Radar className="h-4 w-4 text-rose-600" />
            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-800">
              Phase 9.2 · Live Scraped Signals ({data.signals_count})
            </h3>
          </div>
          <Link
            href="/scrapers"
            className="text-[11px] font-semibold text-indigo-600 hover:underline inline-flex items-center gap-1"
          >
            All Live Signals
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        {data.signals.length === 0 ? (
          <p className="p-4 text-xs text-slate-500">
            No live scraped signals tagged to {data.state} yet. Run <code className="bg-slate-100 px-1 rounded">make wave7</code> or trigger scrapers on Mission Control.
          </p>
        ) : (
          <div className="divide-y divide-slate-100">
            {data.signals.map((sig) => {
              const title = locale === "hi" ? sig.title_hi || sig.title : sig.title_en || sig.title;
              return (
                <div
                  key={sig.signal_id}
                  onClick={() => onSelectSignal?.(sig.signal_id)}
                  className="px-4 py-3 hover:bg-slate-50 transition-colors flex items-start justify-between gap-3 cursor-pointer"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ring-1 ring-inset ${severityClasses(
                          sig.severity_or_tag
                        )}`}
                      >
                        {sig.severity_or_tag.replace(/_/g, " ")}
                      </span>
                      <ProvenanceBadge provenance={sig.data_provenance} />
                      <span className="text-[10px] font-mono text-slate-500">{sig.scraper_code}</span>
                      {sig.amount_inr && Number(sig.amount_inr) > 0 && (
                        <span className="inline-flex items-center gap-0.5 text-[10px] font-bold text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded">
                          <IndianRupee className="h-2.5 w-2.5" />
                          {fmtInr(sig.amount_inr).replace("₹", "")}
                        </span>
                      )}
                    </div>
                    <p className="text-xs font-semibold text-slate-900 leading-snug">{title}</p>
                    {sig.ministry_or_agency && (
                      <p className="text-[11px] text-slate-500 flex items-center gap-1">
                        <MapPin className="h-3 w-3 text-slate-400" />
                        {sig.ministry_or_agency}
                      </p>
                    )}
                  </div>
                  <a
                    href={sig.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={(e) => e.stopPropagation()}
                    className="p-1.5 rounded-lg border border-slate-200 text-slate-500 hover:text-indigo-700 hover:border-indigo-300 shrink-0"
                    title="Official source"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Phase 10.4 · Live RBI Weekly SDL Borrowing Cost & Spread */}
      {data.borrowing_yields && data.borrowing_yields.auction_count > 0 && (
        <section className="bg-white rounded-xl border border-indigo-200 shadow-sm overflow-hidden">
          <div className="px-4 py-3 bg-indigo-50/70 border-b border-indigo-100 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-indigo-700" />
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-900">
                Phase 10.4 · RBI Weekly SDL Borrowing Yields ({data.borrowing_yields.auction_count} auctions)
              </h3>
              <ProvenanceBadge provenance={data.borrowing_yields.data_provenance || "OFFICIAL"} />
            </div>
            <Link
              href="/money-flow"
              className="text-[11px] font-semibold text-indigo-700 hover:underline inline-flex items-center gap-1"
            >
              All State Yields
              <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="p-4 space-y-3">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                <p className="text-[10px] font-semibold uppercase text-slate-500">Latest Cut-Off Yield</p>
                <p className="text-base font-bold font-mono text-slate-900 mt-0.5">
                  {data.borrowing_yields.latest_cut_off_yield_pct != null
                    ? `${data.borrowing_yields.latest_cut_off_yield_pct.toFixed(2)}%`
                    : "—"}
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                <p className="text-[10px] font-semibold uppercase text-slate-500">Spread vs 10Y G-Sec</p>
                <p className="text-base font-bold font-mono text-amber-700 mt-0.5">
                  {data.borrowing_yields.latest_spread_bps != null
                    ? `${data.borrowing_yields.latest_spread_bps >= 0 ? "+" : ""}${data.borrowing_yields.latest_spread_bps.toFixed(1)} bps`
                    : "—"}
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                <p className="text-[10px] font-semibold uppercase text-slate-500">10Y G-Sec Benchmark</p>
                <p className="text-base font-bold font-mono text-indigo-700 mt-0.5">
                  {data.borrowing_yields.benchmark_10y_gsec_yield_pct != null
                    ? `${data.borrowing_yields.benchmark_10y_gsec_yield_pct.toFixed(2)}%`
                    : "—"}
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                <p className="text-[10px] font-semibold uppercase text-slate-500">SDL Raised</p>
                <p className="text-base font-bold font-mono text-emerald-700 mt-0.5">
                  {fmtInr(data.borrowing_yields.total_sdl_raised_inr)}
                </p>
              </div>
            </div>
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-100">
              {data.borrowing_yields.recent_auctions.map((auc) => (
                <div key={auc.auction_ref_no} className="px-3 py-2 flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-900 truncate">{auc.security_name}</p>
                    <p className="text-[11px] text-slate-500">
                      {auc.auction_date || "Recent"}
                      {auc.tenor_years ? ` · ${auc.tenor_years}Y tenor` : ""}
                      {auc.bid_cover_ratio != null ? ` · Bid-cover ${auc.bid_cover_ratio.toFixed(2)}x` : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    <div className="text-right">
                      <p className="font-mono font-bold text-slate-900">
                        {auc.cut_off_yield_pct != null ? `${auc.cut_off_yield_pct.toFixed(2)}%` : "—"}
                      </p>
                      <p className="text-[10px] font-mono text-amber-700">
                        {auc.spread_over_gsec_bps != null
                          ? `${auc.spread_over_gsec_bps >= 0 ? "+" : ""}${auc.spread_over_gsec_bps.toFixed(0)} bps`
                          : fmtInr(auc.accepted_amount_inr)}
                      </p>
                    </div>
                    {auc.source_url && (
                      <a
                        href={auc.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="p-1 rounded border border-slate-200 text-slate-500 hover:text-indigo-700"
                        title="Official RBI auction result"
                      >
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      <StateDistrictDrilldown stateName={stateName} />
    </div>
  );
}
