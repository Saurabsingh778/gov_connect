"use client";

import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { fetchDocumentPreview, getDocumentRawUrl } from "@/lib/api";
import type { DocumentPreviewResponse } from "@/lib/types";

interface DocumentViewerModalProps {
  docId: string | null;
  highlight?: string | null;
  title?: string;
  onClose: () => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DocumentViewerModal({
  docId,
  highlight,
  title,
  onClose,
}: DocumentViewerModalProps) {
  const [preview, setPreview] = useState<DocumentPreviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // CSV controls
  const [searchInput, setSearchInput] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 50;

  // PDF controls
  const [pdfTab, setPdfTab] = useState<"render" | "text">("render");
  const [pdfTextQuery, setPdfTextQuery] = useState("");

  useEffect(() => {
    setSearchInput("");
    setAppliedQuery("");
    setPage(1);
    setPdfTab("render");
    setPdfTextQuery("");
  }, [docId]);

  useEffect(() => {
    if (!docId) {
      setPreview(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    fetchDocumentPreview(docId, {
      q: appliedQuery || undefined,
      highlight: highlight || undefined,
      page,
      page_size: pageSize,
    })
      .then((res) => {
        if (active) setPreview(res);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load document preview");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [docId, appliedQuery, highlight, page]);

  const filteredPdfPages = useMemo(() => {
    if (!preview?.pdf_pages) return [];
    const q = pdfTextQuery.trim().toLowerCase();
    if (!q) return preview.pdf_pages;
    return preview.pdf_pages.filter((p) => p.text.toLowerCase().includes(q));
  }, [preview, pdfTextQuery]);

  useEffect(() => {
    if (!docId) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [docId, onClose]);

  if (!docId || typeof document === "undefined") return null;

  const rawInlineUrl = getDocumentRawUrl(docId, false);
  const rawDownloadUrl = getDocumentRawUrl(docId, true);
  const totalPages = preview ? Math.max(1, Math.ceil(preview.filtered_rows / preview.page_size)) : 1;

  function handleCsvSearch(e: React.FormEvent) {
    e.preventDefault();
    setPage(1);
    setAppliedQuery(searchInput.trim());
  }

  return createPortal(
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/60 backdrop-blur-[2px] p-3 sm:p-6">
      <div className="relative w-full max-w-6xl h-[88vh] bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden">
        {/* Top Header */}
        <div className="px-5 py-3.5 border-b border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shrink-0">
              {preview?.kind === "csv" ? (
                <FileSpreadsheet className="h-5 w-5" />
              ) : preview?.kind === "pdf" ? (
                <FileText className="h-5 w-5" />
              ) : (
                <FileCode2 className="h-5 w-5" />
              )}
            </span>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-sm font-bold text-slate-900 truncate">
                  {preview?.filename || title || "Document Viewer"}
                </h2>
                {preview && (
                  <span className="px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-700 text-[10px] font-bold uppercase">
                    {preview.kind}
                  </span>
                )}
                {preview && (
                  <span className="text-[11px] text-slate-500">
                    {formatBytes(preview.byte_size)}
                  </span>
                )}
              </div>
              {preview?.s3_key && (
                <p className="text-[11px] font-mono text-slate-400 truncate">
                  {preview.s3_key}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <a
              href={rawDownloadUrl}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <Download className="h-3.5 w-3.5" />
              Download
            </a>
            {preview?.source_url && (
              <a
                href={preview.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Raw Source
              </a>
            )}
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-200/70"
              aria-label="Close viewer"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 flex flex-col min-h-0 bg-white">
          {loading && !preview && (
            <div className="flex-1 flex items-center justify-center text-sm text-slate-500 animate-pulse">
              Loading structured document preview...
            </div>
          )}

          {error && (
            <div className="m-6 rounded-xl bg-rose-50 border border-rose-200 p-4 text-sm text-rose-700">
              {error}
            </div>
          )}

          {/* CSV Viewer */}
          {preview && preview.kind === "csv" && (
            <>
              <div className="px-5 py-3 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-3 shrink-0">
                <form onSubmit={handleCsvSearch} className="flex items-center gap-2 flex-1 max-w-md">
                  <div className="relative flex-1">
                    <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={searchInput}
                      onChange={(e) => setSearchInput(e.target.value)}
                      placeholder="Search any cell, tender ID, department, or amount..."
                      className="w-full rounded-lg border border-slate-200 bg-slate-50 pl-8 pr-3 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                    />
                  </div>
                  <button
                    type="submit"
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 text-xs font-semibold text-white hover:bg-indigo-700"
                  >
                    Filter
                  </button>
                  {appliedQuery && (
                    <button
                      type="button"
                      onClick={() => {
                        setSearchInput("");
                        setAppliedQuery("");
                        setPage(1);
                      }}
                      className="px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-500 hover:bg-slate-100"
                    >
                      Clear
                    </button>
                  )}
                </form>

                <div className="flex items-center gap-3 text-xs text-slate-500">
                  {highlight && preview.highlighted_count > 0 && (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 font-semibold ring-1 ring-indigo-200">
                      <Sparkles className="h-3 w-3" />
                      Matched &ldquo;{highlight}&rdquo; ({preview.highlighted_count})
                    </span>
                  )}
                  <span>
                    <strong className="text-slate-800">{preview.columns.length}</strong> cols ·{" "}
                    <strong className="text-slate-800">{preview.filtered_rows.toLocaleString("en-IN")}</strong>{" "}
                    {appliedQuery ? `of ${preview.total_rows.toLocaleString("en-IN")} ` : ""}rows
                  </span>
                </div>
              </div>

              <div className="flex-1 overflow-auto relative">
                {loading && (
                  <div className="absolute inset-0 bg-white/60 z-20 flex items-center justify-center text-xs text-slate-500">
                    Updating table...
                  </div>
                )}
                <table className="min-w-full border-collapse text-xs">
                  <thead className="sticky top-0 z-10 bg-slate-100 border-b border-slate-200">
                    <tr>
                      <th className="sticky left-0 z-20 bg-slate-100 px-3 py-2.5 text-right font-mono font-semibold text-slate-500 border-r border-slate-200 w-12">
                        #
                      </th>
                      {preview.columns.map((col, idx) => (
                        <th
                          key={idx}
                          className="px-3 py-2.5 text-left font-semibold text-slate-700 whitespace-nowrap border-r border-slate-200/70"
                        >
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {preview.rows.length === 0 ? (
                      <tr>
                        <td
                          colSpan={preview.columns.length + 1}
                          className="py-12 text-center text-slate-400"
                        >
                          No rows matched your filter.
                        </td>
                      </tr>
                    ) : (
                      preview.rows.map((row) => (
                        <tr
                          key={row.row_number}
                          className={
                            row.highlighted
                              ? "bg-indigo-50/90 hover:bg-indigo-100/70"
                              : "even:bg-slate-50/50 hover:bg-slate-100/60"
                          }
                        >
                          <td
                            className={`sticky left-0 px-3 py-2 text-right font-mono border-r border-slate-200 ${
                              row.highlighted
                                ? "bg-indigo-100 text-indigo-800 font-bold"
                                : "bg-white text-slate-400"
                            }`}
                          >
                            {row.row_number}
                          </td>
                          {row.cells.map((cell, cIdx) => (
                            <td
                              key={cIdx}
                              title={cell}
                              className={`px-3 py-2 max-w-xs truncate border-r border-slate-100 ${
                                row.highlighted ? "text-slate-900 font-medium" : "text-slate-700"
                              }`}
                            >
                              {cell || <span className="text-slate-300">—</span>}
                            </td>
                          ))}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              {/* Pagination */}
              <div className="px-5 py-2.5 border-t border-slate-200 bg-slate-50 flex items-center justify-between text-xs text-slate-600 shrink-0">
                <span>
                  Page <strong>{preview.page}</strong> of <strong>{totalPages}</strong>
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    Prev
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40"
                  >
                    Next
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </>
          )}

          {/* PDF Viewer */}
          {preview && preview.kind === "pdf" && (
            <>
              <div className="px-5 py-2.5 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-3 shrink-0">
                <div className="inline-flex rounded-lg bg-slate-100 p-0.5">
                  <button
                    type="button"
                    onClick={() => setPdfTab("render")}
                    className={`px-3 py-1 rounded-md text-xs font-semibold transition-colors ${
                      pdfTab === "render"
                        ? "bg-white text-indigo-700 shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    Rendered PDF
                  </button>
                  <button
                    type="button"
                    onClick={() => setPdfTab("text")}
                    className={`px-3 py-1 rounded-md text-xs font-semibold transition-colors ${
                      pdfTab === "text"
                        ? "bg-white text-indigo-700 shadow-sm"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    Extracted Text ({preview.page_count || preview.pdf_pages.length} pages)
                  </button>
                </div>

                {pdfTab === "text" && (
                  <div className="relative w-64">
                    <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={pdfTextQuery}
                      onChange={(e) => setPdfTextQuery(e.target.value)}
                      placeholder="Search extracted PDF text..."
                      className="w-full rounded-lg border border-slate-200 bg-slate-50 pl-8 pr-3 py-1 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                    />
                  </div>
                )}
              </div>

              {pdfTab === "render" ? (
                <div className="flex-1 bg-slate-100 min-h-0">
                  <iframe
                    src={rawInlineUrl}
                    title={preview.filename}
                    className="w-full h-full border-0"
                  />
                </div>
              ) : (
                <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-slate-50">
                  {filteredPdfPages.length === 0 ? (
                    <p className="text-center text-sm text-slate-400 py-8">
                      No pages matched &ldquo;{pdfTextQuery}&rdquo;.
                    </p>
                  ) : (
                    filteredPdfPages.map((pg) => (
                      <div
                        key={pg.page_num}
                        className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
                      >
                        <div className="text-[11px] font-bold uppercase tracking-wide text-indigo-600 mb-2">
                          Page {pg.page_num}
                        </div>
                        <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 leading-relaxed">
                          {pg.text || "(No selectable text on this page)"}
                        </pre>
                      </div>
                    ))
                  )}
                </div>
              )}
            </>
          )}

          {/* JSON / Text Viewer */}
          {preview && (preview.kind === "json" || preview.kind === "text") && (
            <div className="flex-1 overflow-auto p-5 bg-slate-950 text-slate-100">
              {preview.truncated && (
                <div className="mb-3 rounded-lg bg-amber-900/50 border border-amber-700 px-3 py-2 text-xs text-amber-200">
                  Preview truncated to first 30 KB. Use the Download button above for the full file.
                </div>
              )}
              <pre className="text-xs font-mono leading-relaxed whitespace-pre-wrap break-words">
                {preview.text_preview}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
