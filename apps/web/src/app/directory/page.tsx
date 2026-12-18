"use client";

import { useCallback, useEffect, useState } from "react";
import { Building2, ChevronLeft, ChevronRight, ExternalLink, Search, ShieldCheck, Users } from "lucide-react";
import { fetchDepartments, fetchDirectory } from "@/lib/api";
import type { DepartmentOut, OfficialOut, PaginatedResponse } from "@/lib/types";
import { formatDate } from "@/lib/format";

type Tab = "officials" | "departments";

export default function DirectoryPage() {
  const [tab, setTab] = useState<Tab>("officials");
  const [q, setQ] = useState("");
  const [jurisdiction, setJurisdiction] = useState("");
  const [level, setLevel] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  const [officials, setOfficials] = useState<PaginatedResponse<OfficialOut> | null>(null);
  const [departments, setDepartments] = useState<PaginatedResponse<DepartmentOut> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (tab === "officials") {
        const res = await fetchDirectory({
          q: q || undefined,
          jurisdiction: jurisdiction || undefined,
          page,
          page_size: pageSize,
        });
        setOfficials(res);
      } else {
        const res = await fetchDepartments({
          q: q || undefined,
          level: level || undefined,
          page,
          page_size: pageSize,
        });
        setDepartments(res);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load directory data");
    } finally {
      setLoading(false);
    }
  }, [tab, q, jurisdiction, level, page]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void loadData();
    }, 200);
    return () => clearTimeout(timer);
  }, [loadData]);

  const activeTotal = tab === "officials" ? officials?.total ?? 0 : departments?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(activeTotal / pageSize));

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
            Official Directory &amp; Departments
          </h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Publicly disclosed government ministries, state departments, and DPDP-compliant official postings.
          </p>
        </div>

        <div className="inline-flex rounded-lg bg-slate-200/70 p-1 text-xs font-medium self-start">
          <button
            type="button"
            onClick={() => {
              setTab("officials");
              setPage(1);
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md transition-colors ${
              tab === "officials"
                ? "bg-white text-indigo-700 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Users className="h-3.5 w-3.5" />
            Public Officials
          </button>
          <button
            type="button"
            onClick={() => {
              setTab("departments");
              setPage(1);
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md transition-colors ${
              tab === "departments"
                ? "bg-white text-indigo-700 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Building2 className="h-3.5 w-3.5" />
            Departments
          </button>
        </div>
      </div>

      {/* DPDP Notice */}
      <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 flex items-center gap-2.5 text-xs text-emerald-900">
        <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />
        <span>
          <strong>DPDP Act 2023 Safeguard:</strong> Only publicly disclosed official designations, ministries, and{" "}
          <code className="bg-emerald-100 px-1 rounded">.gov.in</code> / <code className="bg-emerald-100 px-1 rounded">.nic.in</code>{" "}
          office emails are stored. Personal mobile numbers, Aadhaar/PAN, and private emails are automatically scrubbed.
        </span>
      </div>

      {/* Filter Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="sm:col-span-2 relative">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder={
              tab === "officials"
                ? "Search officer name, designation, or ministry..."
                : "Search department or ministry name..."
            }
            className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        {tab === "officials" ? (
          <input
            type="text"
            value={jurisdiction}
            onChange={(e) => {
              setJurisdiction(e.target.value);
              setPage(1);
            }}
            placeholder="Jurisdiction (e.g. India)"
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        ) : (
          <select
            value={level}
            onChange={(e) => {
              setLevel(e.target.value);
              setPage(1);
            }}
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            <option value="">All Levels</option>
            <option value="CENTRAL">CENTRAL</option>
            <option value="STATE">STATE</option>
            <option value="PSU">PSU</option>
          </select>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      )}

      {/* Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          {tab === "officials" ? (
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                <tr>
                  <th className="px-4 py-3">Officer &amp; Designation</th>
                  <th className="px-4 py-3">Ministry / Department</th>
                  <th className="px-4 py-3">Jurisdiction</th>
                  <th className="px-4 py-3">Official Email</th>
                  <th className="px-4 py-3">As Of</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading && (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                      Loading official directory...
                    </td>
                  </tr>
                )}
                {!loading && officials?.items.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                      No official records found.
                    </td>
                  </tr>
                )}
                {!loading &&
                  officials?.items.map((o) => (
                    <tr key={o.record_id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{o.officer_name || "—"}</p>
                        <p className="text-xs text-indigo-700">{o.designation}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-700 max-w-xs">
                        {o.department_name || "—"}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {o.jurisdiction || "—"}
                      </td>
                      <td className="px-4 py-3 text-xs font-mono text-slate-600">
                        {o.office_email || "—"}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                        {formatDate(o.as_of_date)}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          ) : (
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                <tr>
                  <th className="px-4 py-3">Department / Organization</th>
                  <th className="px-4 py-3">Ministry / State</th>
                  <th className="px-4 py-3">Level</th>
                  <th className="px-4 py-3">Portal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading && (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                      Loading departments...
                    </td>
                  </tr>
                )}
                {!loading && departments?.items.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                      No departments found.
                    </td>
                  </tr>
                )}
                {!loading &&
                  departments?.items.map((d) => (
                    <tr key={d.department_id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-medium text-slate-900">{d.name}</td>
                      <td className="px-4 py-3 text-xs text-slate-600">{d.ministry_or_state}</td>
                      <td className="px-4 py-3">
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 ring-1 ring-slate-200">
                          {d.level}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {d.official_url ? (
                          <a
                            href={d.official_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-indigo-600 hover:underline"
                          >
                            Visit
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          )}
        </div>

        {activeTotal > pageSize && (
          <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
            <span>
              Page <strong>{page}</strong> of <strong>{totalPages}</strong> ({activeTotal} total)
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
    </div>
  );
}
