"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Bell,
  Building2,
  Database,
  FileText,
  FolderKanban,
  IndianRupee,
  Network,
  Radar,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trees,
  Users,
} from "lucide-react";
import { fetchGeoSummary, fetchProjects, fetchSystemSources, fetchTenders } from "@/lib/api";
import type {
  GeoSummaryResponse,
  ProjectOut,
  SystemSourcesResponse,
  TenderOut,
} from "@/lib/types";
import { formatInrCompact, statusBadgeClasses, toNumber } from "@/lib/format";
import { useLanguage } from "@/components/LanguageProvider";
import { openCommandPalette } from "@/components/CommandPalette";
import { IndiaStateMap } from "@/components/IndiaStateMap";
import { LiveCivicPulse } from "@/components/LiveCivicPulse";
import { StateIntelligenceDrawer } from "@/components/StateIntelligenceDrawer";
import { SignalDetailDrawer } from "@/components/SignalDetailDrawer";
import { TenderDetailDrawer } from "@/components/TenderDetailDrawer";
import { ProjectDetailDrawer } from "@/components/ProjectDetailDrawer";

const PLATFORM_MODULES = [
  {
    href: "/money-flow",
    title: "Money Flow & Budget",
    description: "10-year Union Budget, live CGA monthly actuals, state devolution & RBI borrowing yields.",
    tag: "Finance",
    icon: IndianRupee,
    iconBg: "bg-indigo-50 text-indigo-600",
  },
  {
    href: "/tenders",
    title: "Government Tenders",
    description: "Search public tenders with corrigendum diff tracking and verified official provenance.",
    tag: "Procurement",
    icon: FileText,
    iconBg: "bg-sky-50 text-sky-600",
  },
  {
    href: "/contractors",
    title: "Contractors & Risk",
    description: "Track winning bidders, repeat-winner concentration (HHI), and live GeM debarment lists.",
    tag: "Accountability",
    icon: ShieldAlert,
    iconBg: "bg-rose-50 text-rose-600",
  },
  {
    href: "/clearances",
    title: "Clearances & Land",
    description: "MoEFCC environmental approvals, NHAI Section 3A/3D land gazettes, and district works.",
    tag: "Infrastructure",
    icon: Trees,
    iconBg: "bg-teal-50 text-teal-600",
  },
  {
    href: "/projects",
    title: "Public Projects",
    description: "Major sanctioned capital projects, timelines, and state-wise infrastructure spending.",
    tag: "Capex",
    icon: FolderKanban,
    iconBg: "bg-emerald-50 text-emerald-600",
  },
  {
    href: "/workforce",
    title: "Public Workforce",
    description: "Sanctioned vs. vacant government posts, Parliament Q&A disclosures & pay outflows.",
    tag: "Governance",
    icon: Users,
    iconBg: "bg-amber-50 text-amber-600",
  },
  {
    href: "/scrapers",
    title: "Live Signals & Proof Vault",
    description: "15 live government portals with Hindi/English translation and archived official PDFs.",
    tag: "Verified Proofs",
    icon: Radar,
    iconBg: "bg-blue-50 text-blue-600",
  },
  {
    href: "/intelligence",
    title: "Ask AI Intelligence",
    description: "Ask questions in plain language and get citation-backed answers across all 16 domains.",
    tag: "AI Q&A",
    icon: Sparkles,
    iconBg: "bg-violet-50 text-violet-600",
  },
  {
    href: "/watchlists",
    title: "Watchlists & Directory",
    description: "Set custom red-flag alerts for states or contractors, or browse official ministries.",
    tag: "Monitor",
    icon: Bell,
    iconBg: "bg-pink-50 text-pink-600",
  },
];

export default function DashboardPage() {
  const { t } = useLanguage();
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
    <div className="space-y-8">
      {/* Modern Hero Banner */}
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-900 via-indigo-950 to-slate-900 text-white p-6 sm:p-8 lg:p-10 shadow-xl shadow-indigo-950/10">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -right-24 h-72 w-72 rounded-full bg-indigo-500/20 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -left-24 h-72 w-72 rounded-full bg-sky-500/15 blur-3xl"
        />

        <div className="relative flex flex-col lg:flex-row lg:items-end justify-between gap-6">
          <div className="max-w-3xl xl:max-w-4xl space-y-4">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 ring-1 ring-inset ring-white/15 text-[11px] font-semibold text-indigo-200 backdrop-blur-sm">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              <span>{t("heroBadge")}</span>
            </div>

            <h1 className="text-2xl sm:text-3xl lg:text-4xl font-bold tracking-tight text-white leading-tight">
              {t("heroTitle")}
            </h1>

            <p className="text-sm sm:text-[15px] text-slate-300 leading-relaxed">
              {t("heroSubtitle")}
            </p>

            {/* Instant Search Bar Trigger */}
            <div className="pt-1">
              <button
                type="button"
                onClick={openCommandPalette}
                className="w-full sm:max-w-2xl flex items-center justify-between gap-3 px-4 py-3 rounded-2xl bg-white/10 hover:bg-white/15 border border-white/15 text-left transition-all backdrop-blur-md group"
              >
                <span className="flex items-center gap-2.5 text-xs sm:text-sm text-slate-200 truncate">
                  <Search className="h-4 w-4 text-indigo-300 shrink-0" />
                  <span className="truncate">{t("heroSearchPlaceholder")}</span>
                </span>
                <kbd className="hidden sm:inline-flex items-center px-2 py-0.5 rounded-lg bg-white/10 border border-white/15 font-mono text-[11px] text-indigo-200 shrink-0">
                  ⌘K
                </kbd>
              </button>
            </div>

            {/* Quick Action Pills */}
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <Link
                href="/intelligence"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white text-xs font-semibold shadow-sm transition-colors"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Ask AI
              </Link>
              <Link
                href="/money-flow"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-white text-xs font-medium ring-1 ring-inset ring-white/15 transition-colors"
              >
                <IndianRupee className="h-3.5 w-3.5 text-indigo-300" />
                Union Budget
              </Link>
              <Link
                href="/contractors"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-white text-xs font-medium ring-1 ring-inset ring-white/15 transition-colors"
              >
                <ShieldAlert className="h-3.5 w-3.5 text-rose-300" />
                Contractors
              </Link>
              <Link
                href="/scrapers"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/15 text-white text-xs font-medium ring-1 ring-inset ring-white/15 transition-colors"
              >
                <Radar className="h-3.5 w-3.5 text-sky-300" />
                Proof Vault
              </Link>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void loadDashboard()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 text-xs font-medium text-white disabled:opacity-50 self-start lg:self-end transition-colors shrink-0"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh Data
          </button>
        </div>
      </section>

      {error && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50/90 p-4 flex items-start gap-3 text-sm text-rose-800">
          <AlertCircle className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Backend API Unreachable</p>
            <p className="text-xs mt-0.5">{error}</p>
            <p className="text-xs mt-1 text-rose-700">
              Start the FastAPI backend with{" "}
              <code className="bg-rose-100 px-1.5 py-0.5 rounded font-mono">make api</code> and
              refresh.
            </p>
          </div>
        </div>
      )}

      {/* Clean Elevated KPI Strip */}
      <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5">
        <div className="card-modern p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Sanctioned Capex</span>
            <span className="p-1.5 rounded-lg bg-indigo-50 text-indigo-600">
              <IndianRupee className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2.5 tracking-tight">
            {loading ? "—" : formatInrCompact(totalProjectBudget)}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">Tracked projects</p>
        </div>

        <Link href="/tenders" className="card-modern card-modern-hover p-4 block">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Tenders</span>
            <span className="p-1.5 rounded-lg bg-sky-50 text-sky-600">
              <FileText className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2.5 tracking-tight">
            {loading ? "—" : (counts.tenders ?? 0).toLocaleString("en-IN")}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {counts.document_versions ?? 0} doc versions
          </p>
        </Link>

        <Link href="/projects" className="card-modern card-modern-hover p-4 block">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Projects</span>
            <span className="p-1.5 rounded-lg bg-emerald-50 text-emerald-600">
              <FolderKanban className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2.5 tracking-tight">
            {loading ? "—" : (counts.projects ?? 0).toLocaleString("en-IN")}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">World Bank &amp; capex</p>
        </Link>

        <Link href="/directory" className="card-modern card-modern-hover p-4 block">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Departments</span>
            <span className="p-1.5 rounded-lg bg-amber-50 text-amber-600">
              <Building2 className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2.5 tracking-tight">
            {loading ? "—" : (counts.departments ?? 0).toLocaleString("en-IN")}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {counts.official_directory ?? 0} officials
          </p>
        </Link>

        <div className="card-modern p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Entity Links</span>
            <span className="p-1.5 rounded-lg bg-violet-50 text-violet-600">
              <Network className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2.5 tracking-tight">
            {loading ? "—" : (counts.entity_links ?? 0).toLocaleString("en-IN")}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">Cross-linked graph</p>
        </div>

        <Link href="/system" className="card-modern card-modern-hover p-4 block">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Data Portals</span>
            <span className="p-1.5 rounded-lg bg-teal-50 text-teal-600">
              <Database className="h-3.5 w-3.5" />
            </span>
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2.5 tracking-tight">
            {loading ? "—" : sysData?.sources.length ?? 0}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {sysData?.sources.filter((s) => s.health_status === "ACTIVE").length ?? 0} active
          </p>
        </Link>
      </section>

      {/* Explore All Modules Bento Grid */}
      <section className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900 tracking-tight">
              {t("modulesHeading")}
            </h2>
            <p className="text-xs sm:text-sm text-slate-500 mt-0.5">{t("modulesSubtitle")}</p>
          </div>
          <Link
            href="/developer"
            className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1 self-start sm:self-auto"
          >
            Open Data &amp; API Exports
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {PLATFORM_MODULES.map((mod) => {
            const Icon = mod.icon;
            return (
              <Link
                key={mod.href}
                href={mod.href}
                className="card-modern card-modern-hover p-5 flex flex-col justify-between gap-4 group"
              >
                <div className="flex items-start justify-between gap-3">
                  <span
                    className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${mod.iconBg}`}
                  >
                    <Icon className="h-5 w-5" />
                  </span>
                  <span className="text-[10px] font-semibold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-100 text-slate-600">
                    {mod.tag}
                  </span>
                </div>

                <div>
                  <h3 className="text-sm font-bold text-slate-900 group-hover:text-indigo-700 transition-colors flex items-center justify-between gap-2">
                    <span>{mod.title}</span>
                    <ArrowRight className="h-4 w-4 text-slate-300 group-hover:text-indigo-600 group-hover:translate-x-0.5 transition-all shrink-0" />
                  </h3>
                  <p className="text-xs text-slate-500 mt-1.5 leading-relaxed">
                    {mod.description}
                  </p>
                </div>
              </Link>
            );
          })}
        </div>
      </section>

      {/* Live Civic Pulse Breaking-Signals Strip */}
      <LiveCivicPulse onSelectSignal={setActiveSignalId} />

      {/* Interactive India Choropleth Map */}
      {geoData && (
        <IndiaStateMap
          regions={geoData.regions}
          cached={geoData.cached}
          onOpenStateIntelligence={setActiveStateName}
        />
      )}

      {/* Bottom Split: Top Projects & Recent Tenders */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* High-Value Projects */}
        <div className="card-modern overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">
                Top Public Investment Projects
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">Sorted by sanctioned INR budget</p>
            </div>
            <Link
              href="/projects"
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1"
            >
              View All
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="divide-y divide-slate-100">
            {topProjects.map((p, idx) => (
              <button
                key={p.project_id}
                type="button"
                onClick={() => setActiveProjectId(p.project_id)}
                className="w-full text-left px-5 py-3.5 hover:bg-indigo-50/40 transition-colors flex items-start justify-between gap-3 group"
              >
                <div className="flex items-start gap-3 min-w-0">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-[11px] font-bold text-slate-500 mt-0.5">
                    {idx + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-900 truncate group-hover:text-indigo-700 transition-colors">
                      {p.name}
                    </p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {p.state || "India"} • {p.sector}
                    </p>
                  </div>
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
              <p className="px-5 py-8 text-xs text-slate-500 text-center">
                No projects ingested yet.
              </p>
            )}
          </div>
        </div>

        {/* Recent Tenders */}
        <div className="card-modern overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Recent Tenders</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Click any tender to inspect provenance &amp; diffs
              </p>
            </div>
            <Link
              href="/tenders"
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1"
            >
              View All
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="divide-y divide-slate-100">
            {recentTenders.map((tItem) => (
              <button
                key={tItem.tender_id}
                type="button"
                onClick={() => setActiveTenderId(tItem.tender_id)}
                className="w-full text-left px-5 py-3.5 hover:bg-indigo-50/40 transition-colors flex items-start justify-between gap-3 group"
              >
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-slate-900 truncate group-hover:text-indigo-700 transition-colors">
                    {tItem.title}
                  </p>
                  <p className="text-xs text-slate-500 mt-0.5 truncate">
                    <span className="font-mono text-[11px]">{tItem.official_ref_no}</span> •{" "}
                    {[tItem.district, tItem.state].filter(Boolean).join(", ") || "India"}
                  </p>
                </div>
                <div className="text-right shrink-0">
                  <p className="text-sm font-bold text-slate-900">
                    {formatInrCompact(tItem.estimated_value_inr)}
                  </p>
                  <span
                    className={`inline-block mt-1 text-[10px] font-semibold px-2 py-0.5 rounded-full ${statusBadgeClasses(
                      tItem.status
                    )}`}
                  >
                    {tItem.status}
                  </span>
                </div>
              </button>
            ))}
            {!loading && recentTenders.length === 0 && (
              <p className="px-5 py-8 text-xs text-slate-500 text-center">
                No tenders ingested yet.
              </p>
            )}
          </div>
        </div>
      </section>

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
