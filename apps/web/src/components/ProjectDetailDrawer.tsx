"use client";

import { useEffect, useState } from "react";
import { Building2, Calendar, IndianRupee, Layers, MapPin, X } from "lucide-react";
import { fetchProjectDetail } from "@/lib/api";
import type { ProjectDetailOut } from "@/lib/types";
import { formatDate, formatInrCompact, formatInrFull, statusBadgeClasses } from "@/lib/format";
import { EntityLinksCard } from "./EntityLinksCard";
import { DiffTimelineViewer } from "./DiffTimelineViewer";
import { IssueReportPanel } from "./IssueReportPanel";

interface ProjectDetailDrawerProps {
  projectId: string | null;
  onClose: () => void;
}

export function ProjectDetailDrawer({ projectId, onClose }: ProjectDetailDrawerProps) {
  const [detail, setDetail] = useState<ProjectDetailOut | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!projectId) {
      setDetail(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    fetchProjectDetail(projectId)
      .then((res) => {
        if (active) setDetail(res);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load project");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  if (!projectId) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
      <div className="relative w-full max-w-2xl bg-slate-50 h-full overflow-y-auto shadow-2xl border-l border-slate-200 flex flex-col">
        <div className="sticky top-0 z-10 bg-white border-b border-slate-200 px-6 py-4 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-[11px] font-mono text-indigo-600 font-semibold">
              {detail?.official_project_code || "Loading project..."}
            </p>
            <h2 className="text-base font-bold text-slate-900 mt-0.5 leading-snug">
              {detail?.name || "Project Details"}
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
              Loading project metadata and entity graph links...
            </div>
          )}

          {error && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 p-4 text-sm text-rose-700">
              {error}
            </div>
          )}

          {detail && !loading && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <IndianRupee className="h-3.5 w-3.5" />
                    Sanctioned Budget
                  </div>
                  <p className="text-lg font-bold text-slate-900 mt-1">
                    {formatInrCompact(detail.sanctioned_budget_inr)}
                  </p>
                  <p className="text-[11px] text-slate-400">
                    {formatInrFull(detail.sanctioned_budget_inr)}
                  </p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span className="inline-flex items-center gap-1.5">
                      <Calendar className="h-3.5 w-3.5" />
                      Timeline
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
                    {formatDate(detail.start_date)} → {formatDate(detail.expected_completion)}
                  </p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <Layers className="h-3.5 w-3.5" />
                    Sector
                  </div>
                  <p className="text-sm font-medium text-slate-900 mt-1">{detail.sector}</p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <MapPin className="h-3.5 w-3.5" />
                    State / Jurisdiction
                  </div>
                  <p className="text-sm font-medium text-slate-900 mt-1">
                    {[detail.district, detail.state].filter(Boolean).join(", ") || "India"}
                  </p>
                </div>

                <div className="sm:col-span-2 bg-white rounded-xl border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <Building2 className="h-3.5 w-3.5" />
                    Implementing Agency / Department
                  </div>
                  <p className="text-sm font-medium text-slate-900 mt-1">
                    {detail.department_name || "Government of India"}
                  </p>
                </div>
              </div>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2.5">
                  Entity Graph Relationships ({detail.links.length})
                </h3>
                <EntityLinksCard links={detail.links} currentEntityId={detail.project_id} />
              </section>

              {detail.versions.length > 0 && (
                <section>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2.5">
                    Document Versions ({detail.versions.length})
                  </h3>
                  <DiffTimelineViewer versions={detail.versions} highlightTerm={detail.official_project_code} />
                </section>
              )}

              {/* Human-in-the-Loop Issue Flagging */}
              <IssueReportPanel entityType="PROJECT" entityId={detail.project_id} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
