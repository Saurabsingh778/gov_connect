"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  ExternalLink,
  Landmark,
  MapPin,
  Search,
  Trees,
} from "lucide-react";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface DistrictSummary {
  district: string;
  lgd_code: string | null;
  state: string;
  works_count: number;
  pmgsy_count: number;
  mplads_count: number;
  egramswaraj_count: number;
  sanctioned_works_inr: string;
  expenditure_works_inr: string;
  avg_utilization_pct: number | null;
  tenders_count: number;
  projects_count: number;
  clearances_count: number;
  stalled_clearances_count: number;
  land_gazettes_count: number;
}

interface StateDistrictDrilldownData {
  state: string;
  total_lgd_districts: number;
  active_districts: number;
  total_works: number;
  total_sanctioned_inr: string;
  total_clearances: number;
  stalled_clearances: number;
  total_land_gazettes: number;
  districts: DistrictSummary[];
}

interface DistrictWorkItem {
  work_id: string;
  work_ref_no: string;
  scheme: string;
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

function fmtInr(valStr: string | number | null | undefined): string {
  if (valStr == null || valStr === "") return "—";
  const val = Number(valStr);
  if (!Number.isFinite(val) || val <= 0) return "₹0";
  const cr = val / 1e7;
  if (cr >= 1) return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: 1 })} Cr`;
  return `₹${(val / 1e5).toFixed(1)} Lakh`;
}

function severityBadge(sev: string): string {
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

export function StateDistrictDrilldown({ stateName }: { stateName: string }) {
  const [data, setData] = useState<StateDistrictDrilldownData | null>(null);
  const [bottlenecks, setBottlenecks] = useState<BottleneckItem[]>([]);
  const [selectedDistrict, setSelectedDistrict] = useState<string | null>(null);
  const [districtWorks, setDistrictWorks] = useState<DistrictWorkItem[]>([]);
  const [query, setQuery] = useState("");
  const [activeOnly, setActiveOnly] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setSelectedDistrict(null);
    setDistrictWorks([]);

    Promise.all([
      fetch(`${API_BASE}/districts/by-state/${encodeURIComponent(stateName)}`)
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null),
      fetch(`${API_BASE}/clearances/bottlenecks?state=${encodeURIComponent(stateName)}`)
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null),
    ]).then(([distPayload, bnPayload]) => {
      if (cancelled) return;
      setData(distPayload);
      setBottlenecks(Array.isArray(bnPayload?.items) ? bnPayload.items : []);
      setLoading(false);
    });

    return () => {
      cancelled = true;
    };
  }, [stateName]);

  useEffect(() => {
    if (!selectedDistrict) {
      setDistrictWorks([]);
      return;
    }
    let cancelled = false;
    fetch(
      `${API_BASE}/districts/works?state=${encodeURIComponent(stateName)}&district=${encodeURIComponent(selectedDistrict)}&limit=25`
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((payload) => {
        if (!cancelled) setDistrictWorks(Array.isArray(payload?.items) ? payload.items : []);
      })
      .catch(() => {
        if (!cancelled) setDistrictWorks([]);
      });
    return () => {
      cancelled = true;
    };
  }, [stateName, selectedDistrict]);

  const filteredDistricts = (data?.districts || []).filter((d) => {
    const act =
      d.works_count +
      d.tenders_count +
      d.projects_count +
      d.clearances_count +
      d.land_gazettes_count;
    if (activeOnly && act === 0) return false;
    if (query.trim() && !d.district.toLowerCase().includes(query.trim().toLowerCase())) return false;
    return true;
  });

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-600 text-white">
            <Trees className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-base font-bold text-slate-900">
              District Drill-Down & Clearance Bottlenecks (Phase 10.3)
            </h2>
            <p className="text-xs text-slate-600">
              LGD district ledger combining PMGSY, MPLADS & eGramSwaraj works with PARIVESH clearances and NHAI 3A/3D land gazettes.
            </p>
          </div>
        </div>
        <Link
          href="/clearances"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-700 hover:underline shrink-0"
        >
          Open National Clearances Explorer
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {loading ? (
        <div className="py-6 text-center text-xs text-slate-500">Loading district intelligence…</div>
      ) : !data ? (
        <div className="py-6 text-center text-xs text-slate-500">
          District drill-down API unavailable for {stateName}.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] font-medium text-slate-500">LGD Districts</div>
              <div className="text-lg font-bold text-slate-900 mt-0.5">{data.total_lgd_districts}</div>
              <div className="text-[10px] text-slate-500">{data.active_districts} with tracked records</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] font-medium text-slate-500">District Works</div>
              <div className="text-lg font-bold text-slate-900 mt-0.5">{data.total_works}</div>
              <div className="text-[10px] text-emerald-700 font-semibold">{fmtInr(data.total_sanctioned_inr)}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] font-medium text-slate-500">PARIVESH Clearances</div>
              <div className="text-lg font-bold text-slate-900 mt-0.5">{data.total_clearances}</div>
              <div className="text-[10px] text-rose-700 font-semibold">
                {data.stalled_clearances} stalled
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] font-medium text-slate-500">NHAI 3A / 3D Gazettes</div>
              <div className="text-lg font-bold text-slate-900 mt-0.5">{data.total_land_gazettes}</div>
              <div className="text-[10px] text-slate-500">Land acquisition notices</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] font-medium text-slate-500">Corridor Pipelines</div>
              <div className="text-lg font-bold text-slate-900 mt-0.5">{bottlenecks.length}</div>
              <div className="text-[10px] text-amber-700 font-semibold">
                {bottlenecks.filter((b) => b.severity === "CRITICAL" || b.severity === "HIGH").length} flagged
              </div>
            </div>
          </div>

          {bottlenecks.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                Clearance → Land Gazette → Tender → Capex Pipeline
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {bottlenecks.slice(0, 4).map((b) => (
                  <div
                    key={b.pipeline_key}
                    className="rounded-xl border border-slate-200 p-3.5 bg-slate-50/70 space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-xs font-bold text-slate-900">{b.corridor_or_label}</p>
                        {b.district && (
                          <p className="text-[11px] text-slate-500 flex items-center gap-1">
                            <MapPin className="h-3 w-3" /> {b.district}
                          </p>
                        )}
                      </div>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ring-1 ${severityBadge(
                          b.severity
                        )}`}
                      >
                        {b.bottleneck_stage.replace(/_/g, " ")}
                      </span>
                    </div>
                    <p className="text-xs text-slate-700">{b.bottleneck_summary}</p>
                    <div className="flex flex-wrap gap-1.5 text-[10px] font-medium text-slate-600">
                      <span className="px-2 py-0.5 rounded bg-white border border-slate-200">
                        PARIVESH: {b.clearance_count}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-white border border-slate-200">
                        3A: {b.has_section_3a ? "Yes" : "No"} · 3D: {b.has_section_3d ? "Yes" : "No"}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-white border border-slate-200">
                        Tenders: {b.linked_tender_count}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-white border border-slate-200">
                        Projects: {b.linked_project_count}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div className="relative flex-1 max-w-xs">
                <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Filter districts by name…"
                  className="w-full rounded-lg border border-slate-200 pl-8 pr-3 py-1.5 text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={activeOnly}
                  onChange={(e) => setActiveOnly(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                Show only districts with tracked works / clearances
              </label>
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2 text-left font-semibold">District (LGD)</th>
                    <th className="px-3 py-2 text-right font-semibold">Works (PMGSY/MPLADS/eGram)</th>
                    <th className="px-3 py-2 text-right font-semibold">Sanctioned Spend</th>
                    <th className="px-3 py-2 text-right font-semibold">Clearances / 3A-3D</th>
                    <th className="px-3 py-2 text-right font-semibold">Tenders / Projects</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {filteredDistricts.slice(0, 25).map((d) => {
                    const isSelected = selectedDistrict === d.district;
                    return (
                      <tr
                        key={`${d.district}-${d.lgd_code || "na"}`}
                        onClick={() => setSelectedDistrict(isSelected ? null : d.district)}
                        className={`cursor-pointer transition-colors ${
                          isSelected ? "bg-indigo-50/70" : "hover:bg-slate-50"
                        }`}
                      >
                        <td className="px-3 py-2 font-semibold text-slate-900">
                          {d.district}
                          {d.lgd_code && (
                            <span className="ml-1.5 text-[10px] font-mono text-slate-400">
                              #{d.lgd_code}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2 text-right text-slate-700">
                          {d.works_count > 0 ? (
                            <span className="font-semibold">
                              {d.works_count}{" "}
                              <span className="text-[10px] text-slate-500 font-normal">
                                ({d.pmgsy_count}/{d.mplads_count}/{d.egramswaraj_count})
                              </span>
                            </span>
                          ) : (
                            <span className="text-slate-400">0</span>
                          )}
                        </td>
                        <td className="px-3 py-2 text-right font-semibold text-emerald-700">
                          {fmtInr(d.sanctioned_works_inr)}
                        </td>
                        <td className="px-3 py-2 text-right">
                          <span className="text-slate-800 font-medium">{d.clearances_count}</span>
                          {d.stalled_clearances_count > 0 && (
                            <span className="ml-1 text-[10px] font-bold text-rose-700 bg-rose-50 px-1.5 py-0.5 rounded">
                              {d.stalled_clearances_count} stalled
                            </span>
                          )}
                          <span className="text-slate-400"> / {d.land_gazettes_count}</span>
                        </td>
                        <td className="px-3 py-2 text-right text-slate-700">
                          {d.tenders_count} / {d.projects_count}
                        </td>
                      </tr>
                    );
                  })}
                  {filteredDistricts.length === 0 && (
                    <tr>
                      <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                        No matching districts found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {selectedDistrict && (
              <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-indigo-950 flex items-center gap-1.5">
                    <Landmark className="h-3.5 w-3.5 text-indigo-600" />
                    {selectedDistrict} District Works ({districtWorks.length})
                  </h4>
                  <button
                    type="button"
                    onClick={() => setSelectedDistrict(null)}
                    className="text-[11px] font-semibold text-indigo-700 hover:underline"
                  >
                    Close
                  </button>
                </div>
                {districtWorks.length === 0 ? (
                  <p className="text-xs text-slate-600">
                    No PMGSY / MPLADS / eGramSwaraj works ingested for {selectedDistrict} yet.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {districtWorks.map((w) => (
                      <div
                        key={w.work_id}
                        className="rounded-lg border border-slate-200 bg-white p-3 flex items-start justify-between gap-3"
                      >
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-indigo-50 text-indigo-800">
                              {w.scheme}
                            </span>
                            <span className="text-[10px] font-mono text-slate-500">{w.work_ref_no}</span>
                            {w.data_provenance && <ProvenanceBadge provenance={w.data_provenance} />}
                          </div>
                          <p className="text-xs font-semibold text-slate-900">{w.title}</p>
                          <p className="text-[11px] text-slate-500">
                            {w.block_or_constituency || w.district} · Sanctioned: {fmtInr(w.sanctioned_amount_inr)}
                            {w.utilization_pct != null ? ` · Utilized: ${w.utilization_pct}%` : ""}
                            {w.physical_length_km != null ? ` · ${w.physical_length_km} km` : ""}
                          </p>
                        </div>
                        {w.source_url && (
                          <a
                            href={w.source_url}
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
                )}
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}
