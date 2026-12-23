"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Download,
  ExternalLink,
  FileCheck2,
  Landmark,
  MapPin,
  Search,
  Trees,
} from "lucide-react";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface OverviewData {
  total_lgd_districts: number;
  districts_with_works: number;
  total_district_works: number;
  total_works_sanctioned_inr: string;
  avg_utilization_pct: number | null;
  total_clearances: number;
  stalled_clearances: number;
  total_land_gazettes: number;
  section_3a_count: number;
  section_3d_count: number;
  official_records: number;
  sample_records: number;
}

interface BottleneckItem {
  pipeline_key: string;
  corridor_or_label: string;
  highway_or_project_code: string | null;
  state: string;
  district: string | null;
  bottleneck_stage: string;
  severity: string;
  bottleneck_summary: string;
  clearance_count: number;
  stalled_clearance_count: number;
  land_gazette_count: number;
  has_section_3a: boolean;
  has_section_3d: boolean;
  linked_tender_count: number;
  linked_project_count: number;
  estimated_capex_inr: string | null;
}

interface ClearanceItem {
  clearance_id: string;
  proposal_no: string;
  clearance_type: string;
  project_name: string;
  proponent_name: string | null;
  highway_or_project_code: string | null;
  state: string;
  district: string | null;
  sector: string;
  stage: string;
  is_stalled: boolean;
  stall_days: number | null;
  forest_area_ha: number | null;
  project_cost_inr: string | null;
  source_url: string | null;
  data_provenance?: DataProvenance;
}

interface LandGazetteItem {
  notice_id: string;
  gazette_ref_no: string;
  section_type: string;
  highway_or_project_code: string | null;
  title: string;
  issuing_authority: string;
  state: string;
  district: string | null;
  villages_count: number | null;
  land_area_ha: number | null;
  published_date: string | null;
  source_url: string | null;
  data_provenance?: DataProvenance;
}

interface DistrictWorkItem {
  work_id: string;
  work_ref_no: string;
  scheme: string;
  state: string;
  district: string;
  block_or_constituency: string | null;
  title: string;
  sector: string;
  sanctioned_amount_inr: string | null;
  utilization_pct: number | null;
  physical_length_km: number | null;
  status: string;
  source_url: string | null;
  data_provenance?: DataProvenance;
}

function fmtInr(valStr: string | number | null | undefined): string {
  if (valStr == null || valStr === "") return "—";
  const val = Number(valStr);
  if (!Number.isFinite(val) || val <= 0) return "₹0";
  const cr = val / 1e7;
  if (cr >= 1) return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: 1 })} Cr`;
  return `₹${(val / 1e5).toFixed(1)} Lakh`;
}

function severityClasses(sev: string): string {
  switch (sev) {
    case "CRITICAL":
      return "bg-rose-50 text-rose-700 ring-rose-200";
    case "HIGH":
      return "bg-amber-50 text-amber-800 ring-amber-200";
    case "MEDIUM":
      return "bg-sky-50 text-sky-800 ring-sky-200";
    default:
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  }
}

export default function ClearancesAndDistrictsPage() {
  const [tab, setTab] = useState<"bottlenecks" | "clearances" | "land_and_works">("bottlenecks");
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [bottlenecks, setBottlenecks] = useState<BottleneckItem[]>([]);
  const [clearances, setClearances] = useState<ClearanceItem[]>([]);
  const [gazettes, setGazettes] = useState<LandGazetteItem[]>([]);
  const [works, setWorks] = useState<DistrictWorkItem[]>([]);
  const [search, setSearch] = useState("");
  const [stalledOnly, setStalledOnly] = useState(false);
  const [schemeFilter, setSchemeFilter] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([
      fetch(`${API_BASE}/districts/overview`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch(`${API_BASE}/clearances/bottlenecks`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch(`${API_BASE}/clearances?limit=100`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch(`${API_BASE}/clearances/land-gazettes?limit=100`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      fetch(`${API_BASE}/districts/works?limit=100`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
    ]).then(([ov, bn, cl, gz, wk]) => {
      if (cancelled) return;
      setOverview(ov);
      setBottlenecks(Array.isArray(bn?.items) ? bn.items : []);
      setClearances(Array.isArray(cl?.items) ? cl.items : []);
      setGazettes(Array.isArray(gz?.items) ? gz.items : []);
      setWorks(Array.isArray(wk?.items) ? wk.items : []);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const q = search.trim().toLowerCase();
  const filteredBottlenecks = bottlenecks.filter(
    (b) =>
      !q ||
      `${b.corridor_or_label} ${b.state} ${b.district || ""} ${b.bottleneck_stage}`
        .toLowerCase()
        .includes(q)
  );
  const filteredClearances = clearances.filter((c) => {
    if (stalledOnly && !c.is_stalled) return false;
    if (q && !`${c.proposal_no} ${c.project_name} ${c.state} ${c.district || ""}`.toLowerCase().includes(q)) {
      return false;
    }
    return true;
  });
  const filteredWorks = works.filter((w) => {
    if (schemeFilter && w.scheme !== schemeFilter) return false;
    if (q && !`${w.work_ref_no} ${w.title} ${w.state} ${w.district}`.toLowerCase().includes(q)) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div className="flex items-start gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-sm shrink-0">
            <Trees className="h-5 w-5" />
          </span>
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">
              District Works, PARIVESH Clearances & Land Gazettes
            </h1>
            <p className="text-xs sm:text-sm text-slate-600 mt-0.5">
              Phase 10.3 Infrastructure Bottleneck Tracker: Clearance Stage (EC/FC/CRZ) → NHAI Section 3A/3D Land Gazette → CPPP Tender → Capex Project & 780+ District Drill-Down.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <a
            href={`${API_BASE}/exports/districts?dataset=clearances&format=csv`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Clearances CSV
          </a>
          <a
            href={`${API_BASE}/exports/districts?dataset=works&format=csv`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            District Works CSV
          </a>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">LGD Districts</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{overview?.total_lgd_districts ?? "—"}</div>
          <div className="text-[11px] text-slate-500">{overview?.districts_with_works ?? 0} with works</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">District Works</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{overview?.total_district_works ?? "—"}</div>
          <div className="text-[11px] text-emerald-700 font-semibold">
            {fmtInr(overview?.total_works_sanctioned_inr)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Avg Utilization</div>
          <div className="text-2xl font-bold text-indigo-700 mt-1">
            {overview?.avg_utilization_pct != null ? `${overview.avg_utilization_pct}%` : "—"}
          </div>
          <div className="text-[11px] text-slate-500">PMGSY / MPLADS / eGram</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">PARIVESH Clearances</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{overview?.total_clearances ?? "—"}</div>
          <div className="text-[11px] text-rose-700 font-semibold">
            {overview?.stalled_clearances ?? 0} stalled
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">NHAI Land Gazettes</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{overview?.total_land_gazettes ?? "—"}</div>
          <div className="text-[11px] text-slate-500">
            3A: {overview?.section_3a_count ?? 0} · 3D: {overview?.section_3d_count ?? 0}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Provenance Split</div>
          <div className="text-2xl font-bold text-emerald-700 mt-1">{overview?.official_records ?? 0}</div>
          <div className="text-[11px] text-slate-500">
            OFFICIAL · {overview?.sample_records ?? 0} sample
          </div>
        </div>
      </div>

      {/* Tabs + Search */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-sm">
          <button
            type="button"
            onClick={() => setTab("bottlenecks")}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
              tab === "bottlenecks" ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-50"
            }`}
          >
            Bottleneck Pipeline ({bottlenecks.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("clearances")}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
              tab === "clearances" ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-50"
            }`}
          >
            PARIVESH Clearances ({clearances.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("land_and_works")}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
              tab === "land_and_works" ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-50"
            }`}
          >
            3A/3D Gazettes & District Works ({gazettes.length + works.length})
          </button>
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search corridor, proposal, district…"
            className="w-full rounded-lg border border-slate-200 bg-white pl-8 pr-3 py-1.5 text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
      </div>

      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading Phase 10.3 district & clearance intelligence…
        </div>
      ) : tab === "bottlenecks" ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredBottlenecks.map((b) => (
            <div
              key={b.pipeline_key}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{b.corridor_or_label}</h3>
                  <div className="flex items-center gap-2 mt-0.5 text-xs text-slate-500">
                    <Link
                      href={`/states/${encodeURIComponent(b.state)}`}
                      className="inline-flex items-center gap-1 text-indigo-700 hover:underline font-medium"
                    >
                      <MapPin className="h-3 w-3" />
                      {b.district ? `${b.district}, ${b.state}` : b.state}
                    </Link>
                    {b.estimated_capex_inr && (
                      <span className="font-semibold text-emerald-700">
                        · {fmtInr(b.estimated_capex_inr)}
                      </span>
                    )}
                  </div>
                </div>
                <span
                  className={`text-[10px] font-bold px-2.5 py-1 rounded-full ring-1 ${severityClasses(
                    b.severity
                  )}`}
                >
                  {b.bottleneck_stage.replace(/_/g, " ")}
                </span>
              </div>
              <p className="text-xs text-slate-700 leading-relaxed">{b.bottleneck_summary}</p>
              <div className="grid grid-cols-4 gap-2 pt-2 border-t border-slate-100 text-center">
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="text-[10px] text-slate-500">1. Clearance</div>
                  <div className="text-xs font-bold text-slate-900 mt-0.5">{b.clearance_count}</div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="text-[10px] text-slate-500">2. Land 3A/3D</div>
                  <div className="text-xs font-bold text-slate-900 mt-0.5">{b.land_gazette_count}</div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="text-[10px] text-slate-500">3. Tenders</div>
                  <div className="text-xs font-bold text-slate-900 mt-0.5">{b.linked_tender_count}</div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="text-[10px] text-slate-500">4. Capex</div>
                  <div className="text-xs font-bold text-slate-900 mt-0.5">{b.linked_project_count}</div>
                </div>
              </div>
            </div>
          ))}
          {filteredBottlenecks.length === 0 && (
            <div className="col-span-full rounded-2xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
              No bottleneck pipelines matched. Run <code className="font-mono">make phase10-3</code> to ingest clearances and land gazettes.
            </div>
          )}
        </div>
      ) : tab === "clearances" ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <FileCheck2 className="h-4 w-4 text-emerald-600" />
              MoEFCC PARIVESH Clearances
            </h2>
            <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={stalledOnly}
                onChange={(e) => setStalledOnly(e.target.checked)}
                className="rounded border-slate-300 text-rose-600"
              />
              Stalled only
            </label>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-3 py-2 text-left font-semibold">Proposal</th>
                  <th className="px-3 py-2 text-left font-semibold">Project & Corridor</th>
                  <th className="px-3 py-2 text-left font-semibold">Location</th>
                  <th className="px-3 py-2 text-left font-semibold">Stage & Stall</th>
                  <th className="px-3 py-2 text-right font-semibold">Forest / Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredClearances.map((c) => (
                  <tr key={c.clearance_id} className="hover:bg-slate-50">
                    <td className="px-3 py-2.5 align-top">
                      <div className="font-mono font-semibold text-slate-900">{c.proposal_no}</div>
                      <div className="flex items-center gap-1 mt-1">
                        <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 text-[10px] font-bold">
                          {c.clearance_type}
                        </span>
                        {c.data_provenance && <ProvenanceBadge provenance={c.data_provenance} />}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 align-top max-w-md">
                      <div className="font-semibold text-slate-900">{c.project_name}</div>
                      {c.proponent_name && <div className="text-[11px] text-slate-500">{c.proponent_name}</div>}
                    </td>
                    <td className="px-3 py-2.5 align-top text-slate-700">
                      <Link
                        href={`/states/${encodeURIComponent(c.state)}`}
                        className="text-indigo-700 hover:underline font-medium"
                      >
                        {c.state}
                      </Link>
                      {c.district && <div className="text-[11px] text-slate-500">{c.district}</div>}
                    </td>
                    <td className="px-3 py-2.5 align-top">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ring-1 ${
                          c.is_stalled
                            ? "bg-rose-50 text-rose-700 ring-rose-200"
                            : "bg-emerald-50 text-emerald-700 ring-emerald-200"
                        }`}
                      >
                        {c.is_stalled && <AlertTriangle className="h-3 w-3" />}
                        {c.stage.replace(/_/g, " ")}
                      </span>
                      {c.stall_days != null && (
                        <div className="text-[10px] text-slate-500 mt-0.5">{c.stall_days} days</div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 align-top text-right">
                      <div className="font-semibold text-slate-900">{fmtInr(c.project_cost_inr)}</div>
                      {c.forest_area_ha != null && c.forest_area_ha > 0 && (
                        <div className="text-[10px] text-emerald-700">{c.forest_area_ha} ha forest</div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <Landmark className="h-4 w-4 text-amber-600" />
              NHAI / MoRTH Section 3A & 3D Land Acquisition Gazettes ({gazettes.length})
            </h2>
            <div className="space-y-2">
              {gazettes.map((g) => (
                <div
                  key={g.notice_id}
                  className="rounded-xl border border-slate-200 p-3.5 flex items-start justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-amber-50 text-amber-800">
                        {g.section_type.replace(/_/g, " ")}
                      </span>
                      <span className="text-[11px] font-mono font-semibold text-slate-800">{g.gazette_ref_no}</span>
                      {g.highway_or_project_code && (
                        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700">
                          {g.highway_or_project_code}
                        </span>
                      )}
                      {g.data_provenance && <ProvenanceBadge provenance={g.data_provenance} />}
                    </div>
                    <p className="text-xs font-semibold text-slate-900">{g.title}</p>
                    <p className="text-[11px] text-slate-500">
                      {g.district ? `${g.district}, ` : ""}{g.state}
                      {g.land_area_ha != null ? ` · ${g.land_area_ha} ha` : ""}
                      {g.villages_count != null ? ` · ${g.villages_count} villages` : ""}
                      {g.published_date ? ` · ${g.published_date}` : ""}
                    </p>
                  </div>
                  {g.source_url && (
                    <a
                      href={g.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="p-1.5 rounded-lg border border-slate-200 text-slate-500 hover:text-indigo-700"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <h2 className="text-sm font-bold text-slate-900">
                District Public Works — PMGSY, MPLADS & eGramSwaraj ({filteredWorks.length})
              </h2>
              <select
                value={schemeFilter}
                onChange={(e) => setSchemeFilter(e.target.value)}
                className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs text-slate-700 bg-white"
              >
                <option value="">All Schemes</option>
                <option value="PMGSY">PMGSY</option>
                <option value="MPLADS">MPLADS</option>
                <option value="EGRAMSWARAJ">eGramSwaraj</option>
              </select>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2 text-left font-semibold">Scheme & Ref</th>
                    <th className="px-3 py-2 text-left font-semibold">Work Title</th>
                    <th className="px-3 py-2 text-left font-semibold">District & State</th>
                    <th className="px-3 py-2 text-right font-semibold">Sanctioned / Utilization</th>
                    <th className="px-3 py-2 text-left font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredWorks.map((w) => (
                    <tr key={w.work_id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 align-top">
                        <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-800 text-[10px] font-bold">
                          {w.scheme}
                        </span>
                        <div className="text-[10px] font-mono text-slate-500 mt-0.5">{w.work_ref_no}</div>
                      </td>
                      <td className="px-3 py-2 align-top max-w-md">
                        <div className="font-semibold text-slate-900">{w.title}</div>
                        {w.block_or_constituency && (
                          <div className="text-[11px] text-slate-500">{w.block_or_constituency}</div>
                        )}
                      </td>
                      <td className="px-3 py-2 align-top text-slate-700">
                        <div className="font-medium">{w.district}</div>
                        <Link
                          href={`/states/${encodeURIComponent(w.state)}`}
                          className="text-[11px] text-indigo-700 hover:underline"
                        >
                          {w.state}
                        </Link>
                      </td>
                      <td className="px-3 py-2 align-top text-right">
                        <div className="font-semibold text-emerald-700">{fmtInr(w.sanctioned_amount_inr)}</div>
                        {w.utilization_pct != null && (
                          <div className="text-[10px] text-slate-500">{w.utilization_pct}% utilized</div>
                        )}
                      </td>
                      <td className="px-3 py-2 align-top">
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-700">
                          {w.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
