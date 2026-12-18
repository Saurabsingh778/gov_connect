"use client";

import { useEffect, useState } from "react";
import {
  AlertCircle,
  BarChart3,
  BookOpenCheck,
  Database,
  FileText,
  FolderKanban,
  Search,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import {
  askGovConnectQA,
  fetchAnalyticsOverview,
  fetchSemanticSearch,
} from "@/lib/api";
import type {
  AnalyticsOverviewResponse,
  QAResponse,
  SemanticSearchResponse,
} from "@/lib/types";
import { formatInrCompact, toNumber } from "@/lib/format";
import { TenderDetailDrawer } from "@/components/TenderDetailDrawer";
import { ProjectDetailDrawer } from "@/components/ProjectDetailDrawer";

const SAMPLE_QUERIES = [
  "water supply and sanitation projects",
  "Assam road and bridge tenders",
  "renewable energy and power transmission",
  "agriculture and rural irrigation",
  "healthcare and education infrastructure",
];

export default function IntelligencePage() {
  const [mode, setMode] = useState<"qa" | "search">("qa");
  const [query, setQuery] = useState("");
  const [entityType, setEntityType] = useState<string>("");
  const [stateFilter, setStateFilter] = useState<string>("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [qaResult, setQaResult] = useState<QAResponse | null>(null);
  const [searchResult, setSearchResult] = useState<SemanticSearchResponse | null>(null);

  const [analytics, setAnalytics] = useState<AnalyticsOverviewResponse | null>(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(true);

  const [selectedTenderId, setSelectedTenderId] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchAnalyticsOverview()
      .then((res) => {
        if (active) setAnalytics(res);
      })
      .catch(() => {
        /* non-fatal */
      })
      .finally(() => {
        if (active) setAnalyticsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function runQuery(rawQuery?: string, overrideMode?: "qa" | "search") {
    const q = (rawQuery ?? query).trim();
    const activeMode = overrideMode ?? mode;
    if (q.length < 2) {
      setError("Enter at least 2 characters to search or ask a question.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      if (activeMode === "qa") {
        const res = await askGovConnectQA({
          question: q,
          entity_type: entityType || null,
          state: stateFilter.trim() || null,
          top_k: 6,
        });
        setQaResult(res);
      } else {
        const res = await fetchSemanticSearch({
          q,
          entity_type: entityType || undefined,
          state: stateFilter.trim() || undefined,
          limit: 12,
        });
        setSearchResult(res);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Query failed");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    void runQuery();
  }

  function openEntity(type: string, id: string) {
    if (type === "TENDER") {
      setSelectedTenderId(id);
    } else if (type === "PROJECT") {
      setSelectedProjectId(id);
    }
  }

  const maxSectorVal = Math.max(
    ...(analytics?.top_sectors.map((b) => toNumber(b.total_value_inr)) || [1]),
    1
  );
  const maxStateVal = Math.max(
    ...(analytics?.top_states.map((b) => toNumber(b.total_value_inr)) || [1]),
    1
  );

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 text-xs font-semibold ring-1 ring-indigo-200 mb-2">
            <Sparkles className="h-3.5 w-3.5" />
            Phase 5 Intelligence Layer
          </div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            Semantic Search, Grounded Q&amp;A &amp; Analytics
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Hybrid semantic + lexical retrieval over verified Indian public tenders, capital projects, and official directories with mandatory provenance citations.
          </p>
        </div>

        {analytics && (
          <div className="flex items-center gap-3 text-xs text-slate-600 bg-white border border-slate-200 rounded-xl px-4 py-2.5 shadow-sm">
            <Database className="h-4 w-4 text-indigo-600" />
            <span>
              <strong className="text-slate-900">{analytics.total_search_chunks}</strong> indexed records
            </span>
            <span className="text-slate-300">|</span>
            <span>
              <strong className="text-slate-900">{analytics.open_issues_count}</strong> open data flags
            </span>
          </div>
        )}
      </div>

      {/* Indexing Warning if empty */}
      {analytics && analytics.total_search_chunks === 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 flex items-start gap-3 text-sm text-amber-900">
          <AlertCircle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Search index has not been populated yet.</p>
            <p className="text-xs text-amber-800 mt-0.5">
              Run <code className="px-1.5 py-0.5 rounded bg-amber-100 font-mono">make phase5</code> in your terminal to index all tenders, projects, and officials into <code className="font-mono">search_chunks</code>.
            </p>
          </div>
        </div>
      )}

      {/* Interactive Search & Grounded Q&A Box */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-xl bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => setMode("qa")}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                mode === "qa"
                  ? "bg-white text-indigo-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <BookOpenCheck className="h-3.5 w-3.5" />
              Citation-Enforced Q&amp;A
            </button>
            <button
              type="button"
              onClick={() => setMode("search")}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                mode === "search"
                  ? "bg-white text-indigo-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Search className="h-3.5 w-3.5" />
              Hybrid Semantic Search
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={entityType}
              onChange={(e) => setEntityType(e.target.value)}
              className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 focus:border-indigo-500 focus:bg-white focus:outline-none"
            >
              <option value="">All Entity Types</option>
              <option value="PROJECT">Projects Only</option>
              <option value="TENDER">Tenders Only</option>
              <option value="OFFICIAL">Officials Only</option>
            </select>

            <input
              type="text"
              value={stateFilter}
              onChange={(e) => setStateFilter(e.target.value)}
              placeholder="Filter by state (e.g. Assam)"
              className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-800 w-44 focus:border-indigo-500 focus:bg-white focus:outline-none"
            />
          </div>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col sm:flex-row gap-2.5">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                mode === "qa"
                  ? "Ask a grounded question (e.g. Which water or sanitation projects are funded in India?)"
                  : "Search semantically across tenders, projects, and officials..."
              }
              className="w-full rounded-xl border border-slate-200 bg-slate-50 pl-10 pr-4 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50 transition-colors shrink-0"
          >
            <Sparkles className="h-4 w-4" />
            {loading ? "Analyzing..." : mode === "qa" ? "Ask Grounded Q&A" : "Run Hybrid Search"}
          </button>
        </form>

        {/* Sample Prompt Chips */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-medium text-slate-400">Try:</span>
          {SAMPLE_QUERIES.map((sq) => (
            <button
              key={sq}
              type="button"
              onClick={() => {
                setQuery(sq);
                void runQuery(sq);
              }}
              className="px-2.5 py-1 rounded-full bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-xs text-slate-600 transition-colors"
            >
              {sq}
            </button>
          ))}
        </div>

        {error && (
          <div className="rounded-xl bg-rose-50 border border-rose-200 px-4 py-3 text-xs text-rose-700">
            {error}
          </div>
        )}

        {/* Grounded Q&A Output */}
        {mode === "qa" && qaResult && (
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold ${
                  qaResult.grounded
                    ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                    : "bg-amber-50 text-amber-800 ring-1 ring-amber-200"
                }`}
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                {qaResult.grounded
                  ? `Verified Grounded Answer (${qaResult.citations.length} citations)`
                  : "Insufficient Grounding — Refused to Hallucinate"}
              </span>
            </div>

            <div className="space-y-1.5 text-sm text-slate-800 leading-relaxed">
              {qaResult.answer.split("\n").map((line, i) => (
                <p key={i} className={line.startsWith("- ") ? "pl-3 text-slate-700" : "font-medium text-slate-900"}>
                  {line.replace(/\*\*/g, "")}
                </p>
              ))}
            </div>

            {qaResult.citations.length > 0 && (
              <div className="pt-3 border-t border-slate-200">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2.5">
                  Source Citations (Click to Inspect Provenance)
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
                  {qaResult.citations.map((cit) => {
                    const clickable = cit.entity_type === "TENDER" || cit.entity_type === "PROJECT";
                    return (
                      <button
                        key={`${cit.entity_type}-${cit.entity_id}`}
                        type="button"
                        disabled={!clickable}
                        onClick={() => openEntity(cit.entity_type, cit.entity_id)}
                        className={`text-left rounded-xl border border-slate-200 bg-white p-3 transition-all ${
                          clickable ? "hover:border-indigo-300 hover:shadow-sm cursor-pointer" : "cursor-default"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1 text-[11px] font-bold text-indigo-700">
                            [{cit.citation_index}] {cit.entity_type}
                          </span>
                          <span className="text-[10px] font-mono text-slate-400">
                            score {(cit.hybrid_score * 100).toFixed(0)}%
                          </span>
                        </div>
                        <p className="text-xs font-semibold text-slate-900 mt-1 line-clamp-2">
                          {cit.title}
                        </p>
                        <div className="flex items-center justify-between text-[11px] text-slate-500 mt-2">
                          <span>{cit.state || "India"}</span>
                          <span className="font-semibold text-slate-700">
                            {cit.value_inr ? formatInrCompact(cit.value_inr) : cit.ref_no || "Verified"}
                          </span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Hybrid Semantic Search Output */}
        {mode === "search" && searchResult && (
          <div className="space-y-3">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>
                Showing <strong className="text-slate-800">{searchResult.hits.length}</strong> ranked results across{" "}
                <strong className="text-slate-800">{searchResult.total_indexed}</strong> indexed chunks
              </span>
            </div>

            {searchResult.hits.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-500">
                No matching records found for &ldquo;{searchResult.query}&rdquo;.
              </div>
            ) : (
              <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 overflow-hidden">
                {searchResult.hits.map((hit) => {
                  const clickable = hit.entity_type === "TENDER" || hit.entity_type === "PROJECT";
                  return (
                    <div
                      key={hit.chunk_id}
                      onClick={() => clickable && openEntity(hit.entity_type, hit.entity_id)}
                      className={`p-4 bg-white flex flex-col sm:flex-row sm:items-start justify-between gap-3 ${
                        clickable ? "hover:bg-indigo-50/40 cursor-pointer" : ""
                      }`}
                    >
                      <div className="space-y-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-100 text-[10px] font-bold text-slate-700">
                            {hit.entity_type === "TENDER" ? (
                              <FileText className="h-3 w-3 text-indigo-600" />
                            ) : hit.entity_type === "PROJECT" ? (
                              <FolderKanban className="h-3 w-3 text-emerald-600" />
                            ) : (
                              <Users className="h-3 w-3 text-sky-600" />
                            )}
                            {hit.entity_type}
                          </span>
                          {typeof hit.metadata?.state === "string" && (
                            <span className="text-[11px] font-medium text-slate-500">
                              {hit.metadata.state}
                            </span>
                          )}
                        </div>
                        <h4 className="text-sm font-semibold text-slate-900">{hit.title}</h4>
                        <p className="text-xs text-slate-500 line-clamp-2">{hit.snippet}</p>
                      </div>

                      <div className="flex sm:flex-col items-end gap-1 shrink-0">
                        <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 text-[11px] font-bold">
                          Hybrid {(hit.hybrid_score * 100).toFixed(0)}%
                        </span>
                        <span className="text-[10px] text-slate-400 font-mono">
                          sem {(hit.semantic_score * 100).toFixed(0)}% · lex {(hit.lexical_score * 100).toFixed(0)}%
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Live Analytics Section */}
      <section className="space-y-4">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-5 w-5 text-indigo-600" />
          <h2 className="text-lg font-bold text-slate-900">
            Sector &amp; State Public Capital Analytics
          </h2>
        </div>

        {analyticsLoading && (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500 animate-pulse">
            Loading live PostgreSQL sector and state aggregations...
          </div>
        )}

        {analytics && !analyticsLoading && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Top Sectors by Budget */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Top Sectors by Sanctioned Capex</h3>
                  <p className="text-xs text-slate-500">
                    Total tracked budget: {formatInrCompact(analytics.total_project_budget_inr)} across {analytics.total_projects} projects
                  </p>
                </div>
              </div>
              <div className="space-y-3">
                {analytics.top_sectors.map((bucket) => {
                  const val = toNumber(bucket.total_value_inr);
                  const pct = Math.max(4, Math.round((val / maxSectorVal) * 100));
                  return (
                    <div key={bucket.label} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium text-slate-800 truncate pr-2">{bucket.label}</span>
                        <span className="font-semibold text-slate-900 shrink-0">
                          {formatInrCompact(bucket.total_value_inr)}{" "}
                          <span className="text-slate-400 font-normal">({bucket.count})</span>
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-indigo-600 transition-all"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Top States by Budget */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Top Jurisdictions by Project Budget</h3>
                  <p className="text-xs text-slate-500">
                    Includes state-mapped programs and national / multi-state allocations
                  </p>
                </div>
              </div>
              <div className="space-y-3">
                {analytics.top_states.map((bucket) => {
                  const val = toNumber(bucket.total_value_inr);
                  const pct = Math.max(4, Math.round((val / maxStateVal) * 100));
                  return (
                    <div key={bucket.label} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium text-slate-800 truncate pr-2">{bucket.label}</span>
                        <span className="font-semibold text-slate-900 shrink-0">
                          {formatInrCompact(bucket.total_value_inr)}{" "}
                          <span className="text-slate-400 font-normal">({bucket.count})</span>
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-emerald-600 transition-all"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Status & Department Level Breakdowns */}
            <div className="lg:col-span-2 grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-3">
                  Tender Lifecycle ({analytics.total_tenders})
                </h3>
                <div className="space-y-2">
                  {analytics.tender_statuses.map((b) => (
                    <div key={b.label} className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700">{b.label}</span>
                      <span className="font-bold text-slate-900">{b.count}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-3">
                  Project Status ({analytics.total_projects})
                </h3>
                <div className="space-y-2">
                  {analytics.project_statuses.map((b) => (
                    <div key={b.label} className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700">{b.label}</span>
                      <span className="font-bold text-slate-900">{b.count}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-3">
                  Department Hierarchy
                </h3>
                <div className="space-y-2">
                  {analytics.department_levels.map((b) => (
                    <div key={b.label} className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700">{b.label}</span>
                      <span className="font-bold text-slate-900">{b.count}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </section>

      <TenderDetailDrawer tenderId={selectedTenderId} onClose={() => setSelectedTenderId(null)} />
      <ProjectDetailDrawer projectId={selectedProjectId} onClose={() => setSelectedProjectId(null)} />
    </div>
  );
}
