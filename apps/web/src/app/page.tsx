"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Building2,
  Database,
  FileText,
  FolderKanban,
  IndianRupee,
  Network,
  RefreshCw,
} from "lucide-react";
import { fetchGeoSummary, fetchProjects, fetchSystemSources, fetchTenders } from "@/lib/api";
import type {
  GeoSummaryResponse,
  ProjectOut,
  SystemSourcesResponse,
  TenderOut,
} from "@/lib/types";
import { formatInrCompact, statusBadgeClasses, toNumber } from "@/lib/format";
import { IndiaStateMap } from "@/components/IndiaStateMap";
import { LiveCivicPulse } from "@/components/LiveCivicPulse";
import { StateIntelligenceDrawer } from "@/components/StateIntelligenceDrawer";
import { SignalDetailDrawer } from "@/components/SignalDetailDrawer";
import { TenderDetailDrawer } from "@/components/TenderDetailDrawer";
import { ProjectDetailDrawer } from "@/components/ProjectDetailDrawer";

export default function DashboardPage() {
  const [sysData, setSysData] = useState<SystemSourcesResponse | null>(null);
  const [geoData, setGeoData] = useState<GeoSummaryResponse | null>(null);
  const [topProjects, setTopProjects] = useState<ProjectOut[]>([]);
  const [recentTenders, setRecentTenders] = useState<TenderOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeStateName, setActiveStateName] = useState<string | null>(null);
  const [activeSignalId, setActiveSignalId] = useState<string | null>(null);
  const [activeTenderId, setActiveTenderId] = useState<string | null>(null);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);

  const loadDashboard = async () => {
    setLoading(true);
    setError(null);
    try {
      const [sys, geo, projs, tends] = await Promise.all([
        fetchSystemSources(),
        fetchGeoSummary("state"),
        fetchProjects({ page: 1, page_size: 5 }),
        fetchTenders({ page: 1, page_size: 5, sort: "newest" }),
      ]);
      setSysData(sys);
      setGeoData(geo);
      setTopProjects(projs.items);
      setRecentTenders(tends.items);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to reach GovConnect FastAPI backend. Ensure `make api` is running on port 8000."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadDashboard();
  }, []);

  const totalProjectBudget = useMemo(() => {
    if (!geoData) return 0;
    return geoData.regions.reduce((sum, r) => sum + toNumber(r.project_total_budget_inr), 0);
  }, [geoData]);

  const counts = sysData?.table_counts ?? {};

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            Public-Data Intelligence Dashboard
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Live geospatial rollup of Indian public tenders, capital projects, entity graph links, and real-time civic signals.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadDashboard()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 self-start"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Live Data
        </button>
      </div>

      {/* Live Civic Pulse Breaking-Signals Strip */}
      <LiveCivicPulse onSelectSignal={setActiveSignalId} />

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 flex items-start gap-3 text-sm text-rose-800">
          <AlertCircle className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Backend API Unreachable</p>
            <p className="text-xs mt-0.5">{error}</p>
            <p className="text-xs mt-1 text-rose-700">
              Start the FastAPI backend with <code className="bg-rose-100 px-1.5 py-0.5 rounded">make api</code> and refresh.
            </p>
          </div>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Sanctioned Capex</span>
            <IndianRupee className="h-4 w-4 text-indigo-600" />
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2">
            {loading ? "—" : formatInrCompact(totalProjectBudget)}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">Tracked projects</p>
        </div>

        <Link
          href="/tenders"
          className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm hover:border-indigo-300 transition-colors"
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Tenders</span>
            <FileText className="h-4 w-4 text-blue-600" />
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2">
            {loading ? "—" : (counts.tenders ?? 0).toLocaleString("en-IN")}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {counts.document_versions ?? 0} doc versions
          </p>
        </Link>

        <Link
          href="/projects"
          className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm hover:border-indigo-300 transition-colors"
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Projects</span>
            <FolderKanban className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2">
            {loading ? "—" : (counts.projects ?? 0).toLocaleString("en-IN")}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">World Bank &amp; capex</p>
        </Link>

        <Link
          href="/directory"
          className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm hover:border-indigo-300 transition-colors"
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Departments</span>
            <Building2 className="h-4 w-4 text-amber-600" />
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2">
            {loading ? "—" : (counts.departments ?? 0).toLocaleString("en-IN")}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {counts.official_directory ?? 0} officials
          </p>
        </Link>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Entity Links</span>
            <Network className="h-4 w-4 text-purple-600" />
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2">
            {loading ? "—" : (counts.entity_links ?? 0).toLocaleString("en-IN")}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">Cross-linked graph</p>
        </div>

        <Link
          href="/system"
          className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm hover:border-indigo-300 transition-colors"
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Data Portals</span>
            <Database className="h-4 w-4 text-teal-600" />
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2">
            {loading ? "—" : sysData?.sources.length ?? 0}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {sysData?.sources.filter((s) => s.health_status === "ACTIVE").length ?? 0} active
          </p>
        </Link>
      </div>

      {/* Interactive India Choropleth Map */}
      {geoData && (
        <IndiaStateMap
          regions={geoData.regions}
          cached={geoData.cached}
          onOpenStateIntelligence={setActiveStateName}
        />
      )}

      {/* Bottom Split: Top Projects & Recent Tenders */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* High-Value Projects */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Top Public Investment Projects
              </h2>
              <p className="text-xs text-slate-500">Sorted by sanctioned INR budget</p>
            </div>
            <Link
              href="/projects"
              className="text-xs font-medium text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1"
            >
              View All
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="divide-y divide-slate-100">
            {topProjects.map((p) => (
              <button
                key={p.project_id}
                type="button"
                onClick={() => setActiveProjectId(p.project_id)}
                className="w-full text-left px-5 py-3.5 hover:bg-slate-50 transition-colors flex items-start justify-between gap-3"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-slate-900 truncate">{p.name}</p>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {p.state || "India"} • {p.sector}
                  </p>
                </div>
                <div className="text-right shrink-0">
                  <p className="text-sm font-bold text-slate-900">
                    {formatInrCompact(p.sanctioned_budget_inr)}
                  </p>
                  <span
                    className={`inline-block mt-1 text-[10px] font-semibold px-2 py-0.5 rounded-full ${statusBadgeClasses(
                      p.status
                    )}`}
                  >
                    {p.status}
                  </span>
                </div>
              </button>
            ))}
            {!loading && topProjects.length === 0 && (
              <p className="px-5 py-6 text-xs text-slate-500">No projects ingested yet.</p>
            )}
          </div>
        </div>

        {/* Recent Tenders */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recent Tenders</h2>
              <p className="text-xs text-slate-500">Click any tender to view provenance &amp; diffs</p>
            </div>
            <Link
              href="/tenders"
              className="text-xs font-medium text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1"
            >
              View All
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="divide-y divide-slate-100">
            {recentTenders.map((t) => (
              <button
                key={t.tender_id}
                type="button"
                onClick={() => setActiveTenderId(t.tender_id)}
                className="w-full text-left px-5 py-3.5 hover:bg-slate-50 transition-colors flex items-start justify-between gap-3"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-slate-900 truncate">{t.title}</p>
                  <p className="text-xs text-slate-500 mt-0.5 truncate">
                    <span className="font-mono text-[11px]">{t.official_ref_no}</span> •{" "}
                    {[t.district, t.state].filter(Boolean).join(", ") || "India"}
                  </p>
                </div>
                <div className="text-right shrink-0">
                  <p className="text-sm font-bold text-slate-900">
                    {formatInrCompact(t.estimated_value_inr)}
                  </p>
                  <span
                    className={`inline-block mt-1 text-[10px] font-semibold px-2 py-0.5 rounded-full ${statusBadgeClasses(
                      t.status
                    )}`}
                  >
                    {t.status}
                  </span>
                </div>
              </button>
            ))}
            {!loading && recentTenders.length === 0 && (
              <p className="px-5 py-6 text-xs text-slate-500">No tenders ingested yet.</p>
            )}
          </div>
        </div>
      </div>

      {/* Unified State Intelligence Slide-over Drawer */}
      <StateIntelligenceDrawer
        stateName={activeStateName}
        onClose={() => setActiveStateName(null)}
        onSelectTender={setActiveTenderId}
        onSelectProject={setActiveProjectId}
        onSelectSignal={setActiveSignalId}
      />

      {/* Entity Detail Slide-over Drawers (render above StateIntelligenceDrawer) */}
      <SignalDetailDrawer
        signalId={activeSignalId}
        onClose={() => setActiveSignalId(null)}
      />
      <TenderDetailDrawer
        tenderId={activeTenderId}
        onClose={() => setActiveTenderId(null)}
      />
      <ProjectDetailDrawer
        projectId={activeProjectId}
        onClose={() => setActiveProjectId(null)}
      />
    </div>
  );
}
