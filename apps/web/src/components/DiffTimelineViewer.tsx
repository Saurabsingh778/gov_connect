"use client";

import { useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  Eye,
  FileCode2,
  GitCommitHorizontal,
  ShieldCheck,
} from "lucide-react";
import type { DocumentVersionOut } from "@/lib/types";
import { formatDateTime, formatInrCompact } from "@/lib/format";
import { DocumentViewerModal } from "./DocumentViewerModal";

interface DiffTimelineViewerProps {
  versions: DocumentVersionOut[];
  highlightTerm?: string | null;
}

export function DiffTimelineViewer({ versions, highlightTerm }: DiffTimelineViewerProps) {
  const [expandedJson, setExpandedJson] = useState<Record<string, boolean>>({});
  const [viewerDocId, setViewerDocId] = useState<string | null>(null);

  if (!versions || versions.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 p-4 text-xs text-slate-500">
        No archived document versions linked to this entity yet.
      </div>
    );
  }

  return (
    <>
      <div className="space-y-4">
        {versions.map((ver) => {
          const diff = ver.diff_summary_json;
          const showJson = !!expandedJson[ver.version_id];
          return (
            <div
              key={ver.version_id}
              className="rounded-xl border border-slate-200 bg-white overflow-hidden"
            >
              <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <GitCommitHorizontal className="h-4 w-4 text-indigo-600" />
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-indigo-600 text-white">
                    v{ver.version_num}
                  </span>
                  <span className="text-xs font-medium text-slate-700">
                    {ver.version_num === 1 ? "Initial Notice Snapshot" : `Corrigendum / Revision #${ver.version_num - 1}`}
                  </span>
                  <span className="text-xs text-slate-400">•</span>
                  <span className="text-xs text-slate-500">
                    {formatDateTime(ver.published_at)}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  {ver.doc_id && (
                    <button
                      type="button"
                      onClick={() => setViewerDocId(ver.doc_id)}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 transition-colors"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      View Document
                    </button>
                  )}
                  {ver.source_url && (
                    <a
                      href={ver.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-600 hover:text-indigo-700 hover:border-indigo-200"
                      title="Open raw official source URL"
                    >
                      Raw Link
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>

              <div className="p-4 space-y-3">
                {/* Provenance Row */}
                {ver.s3_key && (
                  <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500 font-mono bg-slate-50 px-2.5 py-1.5 rounded-md border border-slate-100">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <ShieldCheck className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                      <span className="truncate">Archive: {ver.s3_key}</span>
                    </div>
                  </div>
                )}

                {/* Diff Highlights & Structured Deltas */}
                {diff && diff.has_changes && (
                  <div className="space-y-3">
                    {diff.highlights && diff.highlights.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {diff.highlights.map((h, i) => (
                          <span
                            key={i}
                            className="inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 ring-1 ring-amber-200"
                          >
                            <AlertTriangle className="h-3 w-3" />
                            {h}
                          </span>
                        ))}
                      </div>
                    )}

                    {diff.field_diffs && diff.field_diffs.length > 0 && (
                      <div>
                        <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                          Structured Field Changes ({diff.field_diffs.length})
                        </h4>
                        <div className="space-y-1.5">
                          {diff.field_diffs.map((fd, idx) => (
                            <div
                              key={idx}
                              className="rounded-lg border border-slate-200 p-2.5 text-xs grid grid-cols-1 sm:grid-cols-12 gap-2 items-center"
                            >
                              <div className="sm:col-span-3 font-mono font-medium text-slate-700">
                                {fd.field}
                              </div>
                              <div className="sm:col-span-4 bg-rose-50 text-rose-800 px-2 py-1 rounded line-through truncate">
                                {fd.kind === "currency"
                                  ? formatInrCompact(String(fd.old_value ?? ""))
                                  : String(fd.old_value ?? "—")}
                              </div>
                              <div className="sm:col-span-5 bg-emerald-50 text-emerald-800 px-2 py-1 rounded font-medium flex items-center justify-between gap-2">
                                <span className="truncate">
                                  {fd.kind === "currency"
                                    ? formatInrCompact(String(fd.new_value ?? ""))
                                    : String(fd.new_value ?? "—")}
                                </span>
                                {fd.delta_days !== undefined && (
                                  <span className="text-[10px] font-bold shrink-0">
                                    {fd.delta_days > 0 ? `+${fd.delta_days}d` : `${fd.delta_days}d`}
                                  </span>
                                )}
                                {fd.delta_percent !== undefined && fd.delta_percent !== null && (
                                  <span className="text-[10px] font-bold shrink-0">
                                    {fd.delta_percent > 0 ? `+${fd.delta_percent}%` : `${fd.delta_percent}%`}
                                  </span>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {diff.clause_diffs && diff.clause_diffs.length > 0 && (
                      <div>
                        <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                          Clause-Level Diffs ({diff.clause_diffs.length})
                        </h4>
                        <div className="space-y-2">
                          {diff.clause_diffs.map((cd, idx) => (
                            <div
                              key={idx}
                              className="rounded-lg border border-slate-200 overflow-hidden text-xs"
                            >
                              <div className="px-2.5 py-1 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                                <span
                                  className={`font-semibold text-[10px] px-1.5 py-0.5 rounded ${
                                    cd.change_type === "ADDED"
                                      ? "bg-emerald-100 text-emerald-800"
                                      : cd.change_type === "REMOVED"
                                        ? "bg-rose-100 text-rose-800"
                                        : "bg-amber-100 text-amber-800"
                                  }`}
                                >
                                  {cd.change_type}
                                </span>
                                {cd.change_type === "MODIFIED" && (
                                  <span className="text-[10px] text-slate-500">
                                    Similarity: {Math.round(cd.similarity * 100)}%
                                  </span>
                                )}
                              </div>
                              <div className="divide-y divide-slate-100">
                                {cd.old_text && (
                                  <div className="p-2.5 bg-rose-50/70 text-rose-900">
                                    <span className="font-mono font-bold mr-1.5 text-rose-600">-</span>
                                    {cd.old_text}
                                  </div>
                                )}
                                {cd.new_text && (
                                  <div className="p-2.5 bg-emerald-50/70 text-emerald-900">
                                    <span className="font-mono font-bold mr-1.5 text-emerald-600">+</span>
                                    {cd.new_text}
                                  </div>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Collapsible Raw Extracted JSON */}
                <div>
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedJson((prev) => ({
                        ...prev,
                        [ver.version_id]: !prev[ver.version_id],
                      }))
                    }
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
                  >
                    {showJson ? (
                      <ChevronDown className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5" />
                    )}
                    <FileCode2 className="h-3.5 w-3.5" />
                    {showJson ? "Hide" : "Inspect"} Extracted JSON Provenance
                  </button>
                  {showJson && (
                    <pre className="mt-2 p-3 rounded-lg bg-slate-900 text-slate-100 text-[11px] font-mono overflow-x-auto max-h-64">
                      {JSON.stringify(ver.extracted_json, null, 2)}
                    </pre>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <DocumentViewerModal
        docId={viewerDocId}
        highlight={highlightTerm}
        onClose={() => setViewerDocId(null)}
      />
    </>
  );
}
