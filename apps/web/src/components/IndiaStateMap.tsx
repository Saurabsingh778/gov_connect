"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArrowRight, BarChart3, Globe2, Layers, MapPin } from "lucide-react";
import type { GeoSummaryItem } from "@/lib/types";
import { formatInrCompact, toNumber } from "@/lib/format";

interface StateTile {
  code: string;
  name: string;
  col: number;
  row: number;
}

// Geographic tile grid covering all 36 LGD Indian States & UTs (9 cols x 10 rows)
const INDIA_STATE_TILES: StateTile[] = [
  { code: "LA", name: "Ladakh", col: 3, row: 0 },
  { code: "JK", name: "Jammu and Kashmir", col: 2, row: 1 },
  { code: "HP", name: "Himachal Pradesh", col: 3, row: 1 },
  { code: "PB", name: "Punjab", col: 2, row: 2 },
  { code: "CH", name: "Chandigarh", col: 3, row: 2 },
  { code: "UK", name: "Uttarakhand", col: 4, row: 2 },
  { code: "HR", name: "Haryana", col: 2, row: 3 },
  { code: "DL", name: "Delhi", col: 3, row: 3 },
  { code: "UP", name: "Uttar Pradesh", col: 4, row: 3 },
  { code: "SK", name: "Sikkim", col: 6, row: 3 },
  { code: "AR", name: "Arunachal Pradesh", col: 8, row: 3 },
  { code: "RJ", name: "Rajasthan", col: 1, row: 4 },
  { code: "MP", name: "Madhya Pradesh", col: 2, row: 4 },
  { code: "BR", name: "Bihar", col: 5, row: 4 },
  { code: "AS", name: "Assam", col: 7, row: 4 },
  { code: "NL", name: "Nagaland", col: 8, row: 4 },
  { code: "GJ", name: "Gujarat", col: 0, row: 5 },
  { code: "DD", name: "Dadra and Nagar Haveli and Daman and Diu", col: 1, row: 5 },
  { code: "CG", name: "Chhattisgarh", col: 3, row: 5 },
  { code: "JH", name: "Jharkhand", col: 4, row: 5 },
  { code: "WB", name: "West Bengal", col: 5, row: 5 },
  { code: "ML", name: "Meghalaya", col: 6, row: 5 },
  { code: "TR", name: "Tripura", col: 7, row: 5 },
  { code: "MN", name: "Manipur", col: 8, row: 5 },
  { code: "MH", name: "Maharashtra", col: 1, row: 6 },
  { code: "TS", name: "Telangana", col: 3, row: 6 },
  { code: "OD", name: "Odisha", col: 4, row: 6 },
  { code: "MZ", name: "Mizoram", col: 8, row: 6 },
  { code: "GA", name: "Goa", col: 1, row: 7 },
  { code: "KA", name: "Karnataka", col: 2, row: 7 },
  { code: "AP", name: "Andhra Pradesh", col: 3, row: 7 },
  { code: "KL", name: "Kerala", col: 2, row: 8 },
  { code: "TN", name: "Tamil Nadu", col: 3, row: 8 },
  { code: "PY", name: "Puducherry", col: 4, row: 8 },
  { code: "LD", name: "Lakshadweep", col: 0, row: 9 },
  { code: "AN", name: "Andaman and Nicobar Islands", col: 7, row: 9 },
];

type MetricKey = "combined" | "projects_budget" | "tenders" | "projects";

interface IndiaStateMapProps {
  regions: GeoSummaryItem[];
  cached: boolean;
  onOpenStateIntelligence?: (stateName: string) => void;
}

function normalizeName(name: string): string {
  return name.trim().toLowerCase().replace(/\s+/g, " ");
}

export function IndiaStateMap({
  regions,
  cached,
  onOpenStateIntelligence,
}: IndiaStateMapProps) {
  const [metric, setMetric] = useState<MetricKey>("combined");
  const [selectedState, setSelectedState] = useState<string | null>(null);
  const [hoveredState, setHoveredState] = useState<string | null>(null);

  const regionMap = useMemo(() => {
    const map = new Map<string, GeoSummaryItem>();
    for (const r of regions) {
      map.set(normalizeName(r.region), r);
    }
    return map;
  }, [regions]);

  const panIndiaItem = regionMap.get("india") || null;

  const getMetricValue = (item: GeoSummaryItem | undefined): number => {
    if (!item) return 0;
    if (metric === "projects_budget") return toNumber(item.project_total_budget_inr);
    if (metric === "tenders") return item.tender_count;
    if (metric === "projects") return item.project_count;
    return item.tender_count + item.project_count;
  };

  const maxVal = useMemo(() => {
    let m = 0;
    for (const tile of INDIA_STATE_TILES) {
      const val = getMetricValue(regionMap.get(normalizeName(tile.name)));
      if (val > m) m = val;
    }
    return m;
  }, [regionMap, metric]);

  // Top active states sorted by current metric (excluding Pan-India "India")
  const topStates = useMemo(() => {
    return INDIA_STATE_TILES.map((tile) => {
      const data = regionMap.get(normalizeName(tile.name));
      return {
        tile,
        data,
        val: getMetricValue(data),
      };
    })
      .filter((entry) => entry.val > 0 && entry.data !== undefined)
      .sort((a, b) => b.val - a.val)
      .slice(0, 8);
  }, [regionMap, metric]);

  const activeName = hoveredState || selectedState;
  const activeItem = activeName ? regionMap.get(normalizeName(activeName)) : null;

  // Logarithmic choropleth scaling so high-volume outliers (e.g. Assam 103) don't flatten 1–4 state values
  const getLogRatio = (val: number): number => {
    if (val <= 0 || maxVal <= 0) return 0;
    return Math.log1p(val) / Math.log1p(maxVal);
  };

  const getTileColor = (val: number, isSelected: boolean): string => {
    if (isSelected) return "bg-indigo-700 text-white border-indigo-800 ring-2 ring-indigo-300";
    if (val <= 0 || maxVal <= 0) {
      return "bg-slate-100 text-slate-500 border-slate-200 hover:border-indigo-300 hover:bg-slate-200/70";
    }
    const ratio = getLogRatio(val);
    if (ratio >= 0.78) return "bg-indigo-600 text-white border-indigo-700 hover:bg-indigo-700";
    if (ratio >= 0.5) return "bg-indigo-400 text-white border-indigo-500 hover:bg-indigo-500";
    if (ratio >= 0.28) return "bg-indigo-200 text-indigo-950 border-indigo-300 hover:bg-indigo-300";
    return "bg-indigo-100 text-indigo-900 border-indigo-200 hover:bg-indigo-200";
  };

  const activeStateCount = INDIA_STATE_TILES.filter(
    (t) => getMetricValue(regionMap.get(normalizeName(t.name))) > 0
  ).length;

  const handleStateClick = (stateName: string) => {
    setSelectedState(stateName);
    if (onOpenStateIntelligence) {
      onOpenStateIntelligence(stateName);
    }
  };

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-5">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-base font-semibold text-slate-900">
              India Geospatial Activity Map
            </h2>
            <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700">
              {activeStateCount} States Active
            </span>
            {cached && (
              <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700">
                Redis Cached
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            Log-scaled choropleth across all 36 LGD States/UTs. Click any state to open its Unified State Intelligence (FC Devolution, Workforce Vacancies, Projects/Tenders &amp; Live Signals).
          </p>
        </div>

        <div className="inline-flex rounded-lg bg-slate-100 p-1 text-xs font-medium self-start">
          {(
            [
              ["combined", "All Records"],
              ["projects_budget", "Project Budget"],
              ["projects", "Projects"],
              ["tenders", "Tenders"],
            ] as [MetricKey, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setMetric(key)}
              className={`px-2.5 py-1 rounded-md transition-colors ${
                metric === key
                  ? "bg-white text-indigo-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Interactive 36-State Geographic Grid */}
        <div className="lg:col-span-7 overflow-x-auto">
          <div
            className="grid gap-1.5 min-w-[440px] max-w-[580px] mx-auto"
            style={{ gridTemplateColumns: "repeat(9, minmax(0, 1fr))" }}
          >
            {Array.from({ length: 10 }).map((_, rIdx) =>
              Array.from({ length: 9 }).map((__, cIdx) => {
                const tile = INDIA_STATE_TILES.find((t) => t.row === rIdx && t.col === cIdx);
                if (!tile) {
                  return <div key={`${rIdx}-${cIdx}`} className="aspect-square" />;
                }
                const data = regionMap.get(normalizeName(tile.name));
                const val = getMetricValue(data);
                const isSelected = selectedState === tile.name;
                return (
                  <button
                    key={tile.code}
                    type="button"
                    title={`${tile.name}: ${data ? `${data.tender_count} tenders, ${data.project_count} projects (${formatInrCompact(data.project_total_budget_inr)})` : "Click for Unified State Intelligence"}`}
                    onMouseEnter={() => setHoveredState(tile.name)}
                    onMouseLeave={() => setHoveredState(null)}
                    onClick={() => handleStateClick(tile.name)}
                    className={`aspect-square rounded-lg border text-center flex flex-col items-center justify-center p-1 transition-all cursor-pointer ${getTileColor(
                      val,
                      isSelected
                    )}`}
                  >
                    <span className="text-xs font-bold leading-none">{tile.code}</span>
                    {data && val > 0 && (
                      <span className="text-[10px] opacity-90 mt-0.5 leading-none">
                        {metric === "projects_budget"
                          ? formatInrCompact(data.project_total_budget_inr).replace("₹", "")
                          : metric === "tenders"
                            ? data.tender_count
                            : metric === "projects"
                              ? data.project_count
                              : data.tender_count + data.project_count}
                      </span>
                    )}
                  </button>
                );
              })
            )}
          </div>

          {/* Log Color Legend */}
          <div className="flex items-center justify-center gap-2 mt-4 text-[11px] text-slate-500">
            <span>None</span>
            <span className="w-4 h-3 rounded bg-slate-100 border border-slate-200" />
            <span className="w-4 h-3 rounded bg-indigo-100 border border-indigo-200" />
            <span className="w-4 h-3 rounded bg-indigo-200 border border-indigo-300" />
            <span className="w-4 h-3 rounded bg-indigo-400 border border-indigo-500" />
            <span className="w-4 h-3 rounded bg-indigo-600 border border-indigo-700" />
            <span>High (Log Scale)</span>
          </div>
        </div>

        {/* Right Side: Selected State + Pan-India + Top States Leaderboard */}
        <div className="lg:col-span-5 space-y-4">
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <MapPin className="h-4 w-4 text-indigo-600" />
                <h3 className="text-sm font-semibold text-slate-900">
                  {activeName || "Select a State or UT"}
                </h3>
              </div>
              {selectedState && (
                <button
                  type="button"
                  onClick={() => setSelectedState(null)}
                  className="text-xs text-slate-500 hover:text-slate-800"
                >
                  Clear
                </button>
              )}
            </div>

            {activeName ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="bg-white rounded-lg border border-slate-200 p-3">
                    <p className="text-[11px] text-slate-500 uppercase tracking-wide">
                      Tenders
                    </p>
                    <p className="text-lg font-bold text-slate-900 mt-0.5">
                      {activeItem?.tender_count ?? 0}
                    </p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {formatInrCompact(activeItem?.tender_total_value_inr ?? 0)}
                    </p>
                  </div>
                  <div className="bg-white rounded-lg border border-slate-200 p-3">
                    <p className="text-[11px] text-slate-500 uppercase tracking-wide">
                      Projects
                    </p>
                    <p className="text-lg font-bold text-slate-900 mt-0.5">
                      {activeItem?.project_count ?? 0}
                    </p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {formatInrCompact(activeItem?.project_total_budget_inr ?? 0)}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  {onOpenStateIntelligence ? (
                    <button
                      type="button"
                      onClick={() => onOpenStateIntelligence(activeName)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 transition-colors shadow-sm"
                    >
                      <Layers className="h-3.5 w-3.5" />
                      Unified State Intelligence
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  ) : (
                    <Link
                      href={`/states/${encodeURIComponent(activeName)}`}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 transition-colors shadow-sm"
                    >
                      <Layers className="h-3.5 w-3.5" />
                      Unified State Intelligence
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  )}
                  <Link
                    href={`/states/${encodeURIComponent(activeName)}`}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-white border border-indigo-200 text-indigo-700 text-xs font-medium hover:bg-indigo-50 transition-colors"
                  >
                    Full Page
                  </Link>
                  <Link
                    href={`/tenders?state=${encodeURIComponent(activeName)}`}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-300 text-slate-700 text-xs font-medium hover:bg-slate-50 transition-colors"
                  >
                    Tenders
                  </Link>
                  <Link
                    href={`/projects?state=${encodeURIComponent(activeName)}`}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-300 text-slate-700 text-xs font-medium hover:bg-slate-50 transition-colors"
                  >
                    Projects
                  </Link>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500 leading-relaxed">
                Click any tile on the 36-state map or pick a state below to launch its Unified
                State Intelligence view (FC Devolution, Workforce Vacancies, Projects/Tenders &amp;
                Live Signals).
              </p>
            )}
          </div>

          {panIndiaItem && (
            <div className="rounded-xl border border-indigo-100 bg-indigo-50/60 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Globe2 className="h-4 w-4 text-indigo-600" />
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-indigo-900">
                    National / Multi-State Programs (India)
                  </h4>
                </div>
                <Link
                  href="/projects?state=India"
                  className="text-xs font-medium text-indigo-700 hover:underline inline-flex items-center gap-1"
                >
                  View
                  <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
              <div className="grid grid-cols-2 gap-3 mt-2.5 text-xs">
                <div>
                  <span className="text-slate-600 block">Projects</span>
                  <span className="font-bold text-slate-900 text-sm">
                    {panIndiaItem.project_count}
                  </span>
                </div>
                <div>
                  <span className="text-slate-600 block">Sanctioned Budget</span>
                  <span className="font-bold text-slate-900 text-sm">
                    {formatInrCompact(panIndiaItem.project_total_budget_inr)}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* Top Active States Leaderboard */}
          {topStates.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
              <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <BarChart3 className="h-3.5 w-3.5 text-indigo-600" />
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                    Top Active States
                  </h4>
                </div>
                <span className="text-[11px] text-slate-500">
                  {metric === "projects_budget"
                    ? "By Budget"
                    : metric === "tenders"
                      ? "By Tenders"
                      : metric === "projects"
                        ? "By Projects"
                        : "By Records"}
                </span>
              </div>
              <div className="divide-y divide-slate-100">
                {topStates.map(({ tile, data, val }) => {
                  const pct = Math.max(8, Math.round(getLogRatio(val) * 100));
                  const isSel = selectedState === tile.name;
                  return (
                    <button
                      key={tile.code}
                      type="button"
                      onMouseEnter={() => setHoveredState(tile.name)}
                      onMouseLeave={() => setHoveredState(null)}
                      onClick={() => handleStateClick(tile.name)}
                      className={`w-full text-left px-4 py-2.5 transition-colors ${
                        isSel ? "bg-indigo-50" : "hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium text-slate-900 flex items-center gap-2">
                          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                            {tile.code}
                          </span>
                          {tile.name}
                        </span>
                        <span className="font-semibold text-slate-700 tabular-nums">
                          {metric === "projects_budget"
                            ? formatInrCompact(data?.project_total_budget_inr ?? 0)
                            : `${data?.tender_count ?? 0}T · ${data?.project_count ?? 0}P`}
                        </span>
                      </div>
                      <div className="mt-1.5 h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-indigo-500 transition-all"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
