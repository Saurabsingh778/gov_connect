"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ChevronLeft, ChevronRight, Filter, Search, X } from "lucide-react";
import { fetchTenders } from "@/lib/api";
import type { PaginatedResponse, TenderOut } from "@/lib/types";
import { formatDate, formatInrCompact, statusBadgeClasses } from "@/lib/format";
import { TenderDetailDrawer } from "@/components/TenderDetailDrawer";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";

function TendersExplorerContent() {
  const searchParams = useSearchParams();
  const [q, setQ] = useState(searchParams.get("q") || "");
  const [stateFilter, setStateFilter] = useState(searchParams.get("state") || "");
  const [districtFilter, setDistrictFilter] = useState(searchParams.get("district") || "");
  const [statusFilter, setStatusFilter] = useState(searchParams.get("status") || "");
  const [sort, setSort] = useState<"newest" | "value_desc" | "closing_soon">("newest");
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [data, setData] = useState<PaginatedResponse<TenderOut> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedTenderId, setSelectedTenderId] = useState<string | null>(null);

  const loadTenders = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchTenders({
        q: q || undefined,
        state: stateFilter || undefined,
        district: districtFilter || undefined,
        status: statusFilter || undefined,
        sort,
        page,
        page_size: pageSize,
      });
      setData(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load tenders");
    } finally {
      setLoading(false);
    }
  }, [q, stateFilter, districtFilter, statusFilter, sort, page]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void loadTenders();
    }, 200);
    return () => clearTimeout(timer);
  }, [loadTenders]);

  const totalPages = data ? Math.max(1, Math.ceil(data.total / pageSize)) : 1;

  const clearFilters = () => {
    setQ("");
    setStateFilter("");
    setDistrictFilter("");
    setStatusFilter("");
    setSort("newest");
    setPage(1);
  };

  const hasFilters = Boolean(q || stateFilter || districtFilter || statusFilter);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            Tender Explorer
          </h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Search public procurement notices, inspect archived provenance, and track corrigendum diffs.
          </p>
        </div>
        {data && (
          <span className="text-xs font-medium text-slate-500">
            Showing {data.items.length} of {data.total.toLocaleString("en-IN")} tenders
          </span>
        )}
      </div>

      {/* Filter Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="lg:col-span-2 relative">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder="Search title or official ref no..."
              className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>

          <input
            type="text"
            value={stateFilter}
            onChange={(e) => {
              setStateFilter(e.target.value);
              setPage(1);
            }}
            placeholder="State (e.g. Assam)"
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />

          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            <option value="">All Statuses</option>
            <option value="OPEN">OPEN</option>
            <option value="EXTENDED">EXTENDED</option>
            <option value="AWARDED">AWARDED</option>
            <option value="CLOSED">CLOSED</option>
          </select>

          <select
            value={sort}
            onChange={(e) => {
              setSort(e.target.value as "newest" | "value_desc" | "closing_soon");
              setPage(1);
            }}
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            <option value="newest">Sort: Newest</option>
            <option value="value_desc">Sort: Highest Value</option>
            <option value="closing_soon">Sort: Closing Soon</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex items-center gap-2">
            <Filter className="h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={districtFilter}
              onChange={(e) => {
                setDistrictFilter(e.target.value);
                setPage(1);
              }}
              placeholder="Filter by district..."
              className="px-2.5 py-1 text-xs rounded-md border border-slate-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
            />
          </div>
          {hasFilters && (
            <button
              type="button"
              onClick={clearFilters}
              className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900"
            >
              <X className="h-3.5 w-3.5" />
              Clear filters
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {/* Results Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
              <tr>
                <th className="px-4 py-3">Tender &amp; Reference</th>
                <th className="px-4 py-3">Department</th>
                <th className="px-4 py-3">Location</th>
                <th className="px-4 py-3 text-right">Est. Value</th>
                <th className="px-4 py-3">Close Date</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    Loading tenders...
                  </td>
                </tr>
              )}
              {!loading && data?.items.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No tenders match the current filters.
                  </td>
                </tr>
              )}
              {!loading &&
                data?.items.map((t) => (
                  <tr
                    key={t.tender_id}
                    onClick={() => setSelectedTenderId(t.tender_id)}
                    className="hover:bg-indigo-50/40 cursor-pointer transition-colors"
                  >
                    <td className="px-4 py-3 max-w-md">
                      <p className="font-medium text-slate-900 line-clamp-2">{t.title}</p>
                      <div className="flex items-center gap-1.5 mt-0.5 flex-wrap">
                        <p className="text-[11px] font-mono text-indigo-600">
                          {t.official_ref_no}
                        </p>
                        <ProvenanceBadge provenance={(t as TenderOut & { data_provenance?: string }).data_provenance} />
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 max-w-xs truncate">
                      {t.department_name || "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">
                      {[t.district, t.state].filter(Boolean).join(", ") || "India"}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-900 whitespace-nowrap">
                      {formatInrCompact(t.estimated_value_inr)}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">
                      {formatDate(t.bid_close_date)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-block text-[10px] font-semibold px-2 py-0.5 rounded-full ${statusBadgeClasses(
                          t.status
                        )}`}
                      >
                        {t.status}
                      </span>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {data && data.total > pageSize && (
          <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
            <span>
              Page <strong>{page}</strong> of <strong>{totalPages}</strong>
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-white border border-slate-300 hover:bg-slate-50 disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-white border border-slate-300 hover:bg-slate-50 disabled:opacity-40"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      <TenderDetailDrawer
        tenderId={selectedTenderId}
        onClose={() => setSelectedTenderId(null)}
      />
    </div>
  );
}

export default function TendersPage() {
  return (
    <Suspense fallback={<div className="text-sm text-slate-500">Loading Tender Explorer...</div>}>
      <TendersExplorerContent />
    </Suspense>
  );
}
