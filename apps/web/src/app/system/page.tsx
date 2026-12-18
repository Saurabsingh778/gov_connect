"use client";

import { useEffect, useState } from "react";
import { Database, ExternalLink, RefreshCw, ShieldAlert } from "lucide-react";
import { fetchSystemSources } from "@/lib/api";
import type { SystemSourcesResponse } from "@/lib/types";
import { formatDateTime, statusBadgeClasses } from "@/lib/format";

export default function SystemHealthPage() {
  const [data, setData] = useState<SystemSourcesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchSystemSources();
      setData(res);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load system sources");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const totalRows = data
    ? Object.values(data.table_counts).reduce((sum, n) => sum + n, 0)
    : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            System Health &amp; Data Provenance
          </h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Live connector health, polling schedules, and PostgreSQL table counts across integrated public portals.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 self-start"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {/* Database Inventory Grid */}
      {data && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Database className="h-4 w-4 text-indigo-600" />
              <h2 className="text-sm font-semibold text-slate-900">
                Live PostgreSQL Table Counts ({totalRows.toLocaleString("en-IN")} total rows)
              </h2>
            </div>
            {data.cached && (
              <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700">
                Redis Cached
              </span>
            )}
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {Object.entries(data.table_counts).map(([table, count]) => (
              <div
                key={table}
                className="rounded-lg border border-slate-200 bg-slate-50/70 p-3"
              >
                <p className="text-[11px] font-mono text-slate-500 truncate">{table}</p>
                <p className="text-lg font-bold text-slate-900 mt-1">
                  {count.toLocaleString("en-IN")}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Sources Health Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">
            Integrated Data Sources &amp; Connector Status
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
              <tr>
                <th className="px-4 py-3">Portal &amp; Source Code</th>
                <th className="px-4 py-3">Tier</th>
                <th className="px-4 py-3">Polling Cron</th>
                <th className="px-4 py-3">Last Success</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    Loading source health...
                  </td>
                </tr>
              )}
              {!loading &&
                data?.sources.map((s) => (
                  <tr key={s.source_id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <a
                        href={s.base_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-medium text-slate-900 hover:text-indigo-600 inline-flex items-center gap-1"
                      >
                        {s.portal_name}
                        <ExternalLink className="h-3 w-3 text-slate-400" />
                      </a>
                      <p className="text-[11px] font-mono text-slate-500 mt-0.5">
                        {s.source_code}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{s.tier}</td>
                    <td className="px-4 py-3 text-xs font-mono text-slate-600">
                      {s.polling_cron}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">
                      {formatDateTime(s.last_success_at)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-block text-[10px] font-semibold px-2 py-0.5 rounded-full ${statusBadgeClasses(
                          s.health_status
                        )}`}
                      >
                        {s.health_status}
                      </span>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Transparency & Disclaimer Card */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 flex items-start gap-3 text-xs text-slate-600 leading-relaxed">
        <ShieldAlert className="h-5 w-5 text-indigo-600 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-slate-900">
            Data Provenance, CAPTCHA Policy &amp; Non-Affiliation Disclaimer
          </p>
          <p>
            GovConnect aggregates open Indian public-sector data strictly via public APIs, open data
            feeds, and polite rate-limited archiving. Portals enforcing CAPTCHAs (such as{" "}
            <code className="bg-slate-100 px-1 rounded">cppp_central_tenders_feed</code>) are
            honestly marked <code className="bg-amber-50 text-amber-800 px-1 rounded">DEGRADED_CAPTCHA</code>{" "}
            and never bypassed; open CivicDataLab procurement feeds are used as transparent fallbacks.
          </p>
        </div>
      </div>
    </div>
  );
}
