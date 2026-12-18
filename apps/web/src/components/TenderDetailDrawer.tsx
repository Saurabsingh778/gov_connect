"use client";

import { useEffect, useState } from "react";
import { Building2, Calendar, IndianRupee, MapPin, X } from "lucide-react";
import { fetchTenderDetail } from "@/lib/api";
import type { TenderDetailOut } from "@/lib/types";
import { formatDateTime, formatInrCompact, formatInrFull, statusBadgeClasses } from "@/lib/format";
import { DiffTimelineViewer } from "./DiffTimelineViewer";
import { EntityLinksCard } from "./EntityLinksCard";
import { IssueReportPanel } from "./IssueReportPanel";

interface TenderDetailDrawerProps {
  tenderId: string | null;
  onClose: () => void;
}

export function TenderDetailDrawer({ tenderId, onClose }: TenderDetailDrawerProps) {
  const [detail, setDetail] = useState<TenderDetailOut | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!tenderId) {
      setDetail(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    fetchTenderDetail(tenderId)
      .then((res) => {
        if (active) setDetail(res);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load tender");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tenderId]);

  if (!tenderId) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
      <div className="relative w-full max-w-2xl bg-slate-50 h-full overflow-y-auto shadow-2xl border-l border-slate-200 flex flex-col">
        <div className="sticky top-0 z-10 bg-white border-b border-slate-200 px-6 py-4 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-[11px] font-mono text-indigo-600 font-semibold">
              {detail?.official_ref_no || "Loading tender..."}
            </p>
            <h2 className="text-base font-bold text-slate-900 mt-0.5 leading-snug">
              {detail?.title || "Tender Details"}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
            aria-label="Close drawer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-6 space-y-6 flex-1">
          {loading && (
            <div className="text-sm text-slate-500 animate-pulse">
              Loading tender provenance, versions, and graph links...
            </div>
          )}

          {error && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 p-4 text-sm text-rose-700">
              {error}
            </div>
          )}

          {detail && !loading && (
            <>
              {/* Key Metadata Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <IndianRupee className="h-3.5 w-3.5" />
                    Estimated Value
                  </div>
                  <p className="text-lg font-bold text-slate-900 mt-1">
                    {formatInrCompact(detail.estimated_value_inr)}
                  </p>
                  <p className="text-[11px] text-slate-400">
                    {formatInrFull(detail.estimated_value_inr)}
                  </p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span className="inline-flex items-center gap-1.5">
                      <Calendar className="h-3.5 w-3.5" />
                      Bid Close Date
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${statusBadgeClasses(
                        detail.status
                      )}`}
                    >
                      {detail.status}
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-slate-900 mt-1.5">
                    {formatDateTime(detail.bid_close_date)}
                  </p>
                  <p className="text-[11px] text-slate-400 mt-0.5">
                    Opened: {formatDateTime(detail.bid_open_date)}
                  </p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <Building2 className="h-3.5 w-3.5" />
                    Issuing Department
                  </div>
                  <p className="text-sm font-medium text-slate-900 mt-1">
                    {detail.department_name || "Unassigned"}
                  </p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <MapPin className="h-3.5 w-3.5" />
                    Jurisdiction
                  </div>
                  <p className="text-sm font-medium text-slate-900 mt-1">
                    {[detail.district, detail.state].filter(Boolean).join(", ") || "India"}
                  </p>
                </div>
              </div>

              {/* Entity Graph Links */}
              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2.5">
                  Entity Graph Relationships ({detail.links.length})
                </h3>
                <EntityLinksCard links={detail.links} currentEntityId={detail.tender_id} />
              </section>

              {/* Version History & Corrigendum Diffs */}
              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2.5">
                  Version History &amp; Corrigendum Diffs ({detail.versions.length})
                </h3>
                <DiffTimelineViewer versions={detail.versions} highlightTerm={detail.official_ref_no} />
              </section>

              {/* Human-in-the-Loop Issue Flagging */}
              <IssueReportPanel entityType="TENDER" entityId={detail.tender_id} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
