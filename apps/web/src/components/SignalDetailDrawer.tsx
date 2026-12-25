"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileCheck2,
  FileText,
  IndianRupee,
  Languages,
  Landmark,
  MapPin,
  Network,
  Radar,
  RefreshCw,
  Users,
  X,
} from "lucide-react";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";
import { getApiAuthHeaders } from "@/components/apiAuth";
import { DocumentViewerModal } from "@/components/DocumentViewerModal";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface LinkedFiscalFlow {
  flow_id: string;
  fiscal_year: string;
  flow_stage: string;
  category: string;
  sub_category: string | null;
  ministry_name: string | null;
  demand_no: string | null;
  major_head_code: string | null;
  account_type: string | null;
  amount_inr: string;
  budget_estimate_inr: string | null;
  revised_estimate_inr: string | null;
  share_pct: number | null;
  link_source: string;
}

interface LinkedWorkforceGroup {
  service_group: string;
  sanctioned_strength: number;
  filled_strength: number;
  vacant_strength: number;
  vacancy_rate_pct: number;
}

interface LinkedWorkforceSummary {
  fiscal_year: string;
  entity_level: string;
  ministry_or_state: string;
  total_sanctioned: number;
  total_filled: number;
  total_vacant: number;
  vacancy_rate_pct: number;
  pay_and_allowances_inr: string | null;
  groups: LinkedWorkforceGroup[];
}

interface LinkedTender {
  tender_id: string;
  official_ref_no: string;
  title: string;
  department_name: string | null;
  estimated_value_inr: string | null;
  status: string;
  state: string | null;
  district: string | null;
  bid_close_date: string | null;
}

interface ResolvedEntityLink {
  link_id: string;
  from_type: string;
  from_id: string;
  to_type: string;
  to_id: string;
  relation_type: string;
  confidence_score: number;
  target_label: string | null;
}

interface ProofDocumentItem {
  proof_id: string;
  signal_id: string;
  raw_doc_id: string | null;
  scraper_code: string;
  document_url: string;
  document_title: string | null;
  file_type: string;
  mime_type: string;
  discovery_method: string;
  verification_status: string;
  sha256_hash: string | null;
  byte_size: number | null;
  page_count: number | null;
  row_count: number | null;
  extracted_text_preview: string | null;
  extracted_amount_inr: string | null;
  pii_redactions: number;
  preview_url: string | null;
  download_url: string | null;
}

interface ScrapedSignalDetail {
  signal_id: string;
  scraper_code: string;
  signal_type: string;
  external_id: string;
  title: string;
  summary: string | null;
  source_lang: "en" | "hi";
  title_en: string | null;
  title_hi: string | null;
  summary_en: string | null;
  summary_hi: string | null;
  translation_mode: string | null;
  ministry_or_agency: string | null;
  state: string | null;
  amount_inr: string | null;
  severity_or_tag: string;
  published_at: string | null;
  source_url: string;
  scraped_at: string;
  data_provenance?: DataProvenance;
  entity_links_count: number;
  entity_links: ResolvedEntityLink[];
  fiscal_flows: LinkedFiscalFlow[];
  workforce: LinkedWorkforceSummary | null;
  related_tenders: LinkedTender[];
  proof_documents_count?: number;
  has_verified_proof?: boolean;
  proof_documents?: ProofDocumentItem[];
}

interface SignalDetailDrawerProps {
  signalId: string | null;
  onClose: () => void;
}

function fmtInr(valStr: string | null | undefined): string {
  if (!valStr) return "—";
  const val = Number(valStr);
  if (!Number.isFinite(val) || val <= 0) return "—";
  const cr = val / 1e7;
  if (cr >= 100000) return `₹${(cr / 100000).toFixed(2)} Lakh Cr`;
  if (cr >= 1) return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: 1 })} Cr`;
  return `₹${(val / 1e5).toFixed(1)} Lakh`;
}

function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function severityClasses(tag: string): string {
  switch (tag) {
    case "AUDIT_RED_FLAG":
      return "bg-rose-50 text-rose-700 ring-rose-200";
    case "SOVEREIGN_DEBT":
      return "bg-amber-50 text-amber-800 ring-amber-200";
    case "CABINET_DECISION":
      return "bg-indigo-50 text-indigo-700 ring-indigo-200";
    case "POSTING_CHANGE":
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    case "TENDER_NOTICE":
      return "bg-cyan-50 text-cyan-800 ring-cyan-200";
    case "LEGISLATIVE_BILL":
      return "bg-violet-50 text-violet-700 ring-violet-200";
    case "LEGAL_GAZETTE":
      return "bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-200";
    default:
      return "bg-slate-100 text-slate-700 ring-slate-200";
  }
}

export function SignalDetailDrawer({ signalId, onClose }: SignalDetailDrawerProps) {
  const [detail, setDetail] = useState<ScrapedSignalDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [translating, setTranslating] = useState(false);
  const [harvestingProofs, setHarvestingProofs] = useState(false);
  const [viewerDoc, setViewerDoc] = useState<{ docId: string; title: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!signalId) {
      setDetail(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    fetch(`${API_BASE}/scrapers/signals/${encodeURIComponent(signalId)}/detail`)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data: ScrapedSignalDetail) => {
        if (active) setDetail(data);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load signal details");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [signalId]);

  const handleLiveTranslate = async (targetLang: "en" | "hi") => {
    if (!detail) return;
    setTranslating(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/scrapers/translate`, {
        method: "POST",
        headers: getApiAuthHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ signal_id: detail.signal_id, target_lang: targetLang }),
      });
      if (!res.ok) {
        const hint = res.status === 401 || res.status === 403 ? " — set a write:scrapers API key on the Developer API page" : "";
        throw new Error(`Translation failed (HTTP ${res.status}${hint})`);
      }
      const data = await res.json();
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              title_en: targetLang === "en" ? data.translated_title : prev.title_en,
              summary_en: targetLang === "en" ? data.translated_summary : prev.summary_en,
              title_hi: targetLang === "hi" ? data.translated_title : prev.title_hi,
              summary_hi: targetLang === "hi" ? data.translated_summary : prev.summary_hi,
              translation_mode: data.translation_mode,
            }
          : prev
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to translate signal");
    } finally {
      setTranslating(false);
    }
  };

  const handleHarvestSignalProofs = async () => {
    if (!detail) return;
    setHarvestingProofs(true);
    setError(null);
    try {
      const res = await fetch(
        `${API_BASE}/scrapers/proofs/harvest?signal_id=${encodeURIComponent(detail.signal_id)}&only_missing=false`,
        {
          method: "POST",
          headers: getApiAuthHeaders(),
        }
      );
      if (!res.ok) {
        const hint = res.status === 401 || res.status === 403 ? " — set a write:scrapers API key on the Developer API page" : "";
        throw new Error(`Proof harvest failed (HTTP ${res.status}${hint})`);
      }
      const reload = await fetch(`${API_BASE}/scrapers/signals/${encodeURIComponent(detail.signal_id)}/detail`);
      if (reload.ok) {
        const updated: ScrapedSignalDetail = await reload.json();
        setDetail(updated);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to harvest official proof documents");
    } finally {
      setHarvestingProofs(false);
    }
  };

  if (!signalId) return null;

  const targetLang: "en" | "hi" = detail?.source_lang === "hi" ? "en" : "hi";
  const translatedTitle = targetLang === "en" ? detail?.title_en : detail?.title_hi;
  const translatedSummary = targetLang === "en" ? detail?.summary_en : detail?.summary_hi;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/45 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-3xl bg-slate-50 h-full overflow-y-auto shadow-2xl border-l border-slate-200 flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Sticky Header */}
        <div className="sticky top-0 z-10 bg-white border-b border-slate-200 px-6 py-4 flex items-start justify-between gap-4">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 ring-1 ring-inset ring-indigo-200">
                <Radar className="h-3 w-3" />
                Signal Intelligence
              </span>
              {detail && (
                <>
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded-full ring-1 ring-inset ${severityClasses(
                      detail.severity_or_tag
                    )}`}
                  >
                    {detail.severity_or_tag.replace(/_/g, " ")}
                  </span>
                  <ProvenanceBadge provenance={detail.data_provenance} size="sm" />
                  <span className="text-[11px] font-mono text-slate-500">
                    {detail.scraper_code} · {detail.external_id}
                  </span>
                </>
              )}
            </div>
            <h2 className="text-base font-bold text-slate-900 leading-snug">
              {detail ? detail.title_en || detail.title : "Loading live signal intelligence..."}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 shrink-0"
            aria-label="Close drawer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-6 space-y-6 flex-1">
          {loading && (
            <div className="text-sm text-slate-500 animate-pulse py-8 text-center">
              Cross-wiring linked Ministry budget, workforce strength, tenders &amp; entity graph...
            </div>
          )}

          {error && (
            <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-xs text-rose-700">
              {error}
            </div>
          )}

          {detail && !loading && (
            <>
              {/* Key Signal Metadata Bar */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="bg-white rounded-xl border border-slate-200 p-3">
                  <div className="flex items-center gap-1 text-[11px] text-slate-500">
                    <Building2 className="h-3.5 w-3.5 text-indigo-600" />
                    Agency
                  </div>
                  <p className="text-xs font-semibold text-slate-900 mt-1 line-clamp-2">
                    {detail.ministry_or_agency || "Government of India"}
                  </p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3">
                  <div className="flex items-center gap-1 text-[11px] text-slate-500">
                    <IndianRupee className="h-3.5 w-3.5 text-emerald-600" />
                    Extracted Amount
                  </div>
                  <p className="text-sm font-bold text-slate-900 mt-1">
                    {fmtInr(detail.amount_inr)}
                  </p>
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3">
                  <div className="flex items-center gap-1 text-[11px] text-slate-500">
                    <MapPin className="h-3.5 w-3.5 text-sky-600" />
                    State / UT
                  </div>
                  {detail.state ? (
                    <Link
                      href={`/states/${encodeURIComponent(detail.state)}`}
                      className="text-xs font-semibold text-indigo-700 hover:underline mt-1 inline-flex items-center gap-1"
                    >
                      {detail.state}
                      <ArrowRight className="h-3 w-3" />
                    </Link>
                  ) : (
                    <p className="text-xs font-semibold text-slate-700 mt-1">Pan-India</p>
                  )}
                </div>

                <div className="bg-white rounded-xl border border-slate-200 p-3">
                  <div className="flex items-center gap-1 text-[11px] text-slate-500">
                    <Clock className="h-3.5 w-3.5 text-amber-600" />
                    Published
                  </div>
                  <p className="text-xs font-semibold text-slate-900 mt-1">
                    {fmtDateTime(detail.published_at || detail.scraped_at)}
                  </p>
                </div>
              </div>

              {/* Side-by-Side Original vs. Hindi/English Translation */}
              <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Languages className="h-4 w-4 text-indigo-600" />
                    <h3 className="text-xs font-bold uppercase tracking-wide text-slate-800">
                      Original vs. {targetLang === "en" ? "English" : "हिन्दी (Hindi)"} Translation
                    </h3>
                    {detail.translation_mode && (
                      <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700">
                        {detail.translation_mode}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={translating}
                      onClick={() => void handleLiveTranslate(targetLang)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-semibold bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50"
                    >
                      <RefreshCw className={`h-3 w-3 ${translating ? "animate-spin" : ""}`} />
                      {translating
                        ? "Translating..."
                        : targetLang === "en"
                          ? "Live Translate → EN"
                          : "Live Translate → हिं"}
                    </button>
                    <a
                      href={detail.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-50"
                    >
                      Official Source
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 divide-y md:divide-y-0 md:divide-x divide-slate-200">
                  {/* Original Column */}
                  <div className="p-4 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                        Original ({detail.source_lang === "hi" ? "हिन्दी / HI" : "English / EN"})
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-slate-900 leading-snug">{detail.title}</p>
                    {detail.summary && (
                      <p className="text-xs text-slate-600 leading-relaxed">{detail.summary}</p>
                    )}
                  </div>

                  {/* Translated Column */}
                  <div className="p-4 space-y-2 bg-indigo-50/25">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-indigo-100 text-indigo-800">
                        {targetLang === "en" ? "English Translation (EN)" : "हिन्दी अनुवाद (HI)"}
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-slate-900 leading-snug">
                      {translatedTitle || "Click Live Translate above to generate translation."}
                    </p>
                    {translatedSummary && (
                      <p className="text-xs text-slate-600 leading-relaxed">{translatedSummary}</p>
                    )}
                  </div>
                </div>
              </section>

              {/* Official Proof Documents (Phase 10.4b PDF / CSV / TXT / XLSX Evidence) */}
              <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 bg-emerald-50/70 border-b border-emerald-200 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <FileCheck2 className="h-4 w-4 text-emerald-700" />
                    <h3 className="text-xs font-bold uppercase tracking-wide text-emerald-950">
                      Official Proof Documents ({detail.proof_documents?.length ?? 0})
                    </h3>
                    {detail.has_verified_proof && (
                      <span className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                        <CheckCircle2 className="h-3 w-3" />
                        Archived &amp; Verified
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={harvestingProofs}
                    onClick={() => void handleHarvestSignalProofs()}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-semibold bg-emerald-700 text-white hover:bg-emerald-800 disabled:opacity-50"
                  >
                    <RefreshCw className={`h-3 w-3 ${harvestingProofs ? "animate-spin" : ""}`} />
                    {harvestingProofs ? "Gathering Proofs..." : "Gather Proofs Now"}
                  </button>
                </div>

                {!detail.proof_documents || detail.proof_documents.length === 0 ? (
                  <p className="p-4 text-xs text-slate-500">
                    No official PDF, CSV, TXT, or XLSX proof attachments archived yet for this signal. Click{" "}
                    <strong>Gather Proofs Now</strong> to scan the official source page and archive proof files.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {detail.proof_documents.map((p) => (
                      <div key={p.proof_id} className="p-4 space-y-2">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                                {p.file_type}
                              </span>
                              <span
                                className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                                  p.verification_status === "VERIFIED_ARCHIVED"
                                    ? "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200"
                                    : p.verification_status === "FETCH_FAILED"
                                      ? "bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-200"
                                      : "bg-amber-50 text-amber-800 ring-1 ring-inset ring-amber-200"
                                }`}
                              >
                                {p.verification_status.replace(/_/g, " ")}
                              </span>
                              {p.byte_size != null && (
                                <span className="text-[10px] font-mono text-slate-500">
                                  {p.byte_size >= 1024 * 1024
                                    ? `${(p.byte_size / (1024 * 1024)).toFixed(2)} MB`
                                    : `${Math.max(1, Math.round(p.byte_size / 1024))} KB`}
                                </span>
                              )}
                              {p.page_count != null && (
                                <span className="text-[10px] text-slate-500">{p.page_count} pages</span>
                              )}
                              {p.row_count != null && (
                                <span className="text-[10px] text-slate-500">{p.row_count} rows</span>
                              )}
                              {p.sha256_hash && (
                                <span className="text-[10px] font-mono text-slate-400">
                                  SHA256:{p.sha256_hash.slice(0, 10)}
                                </span>
                              )}
                            </div>
                            <p className="text-xs font-semibold text-slate-900 mt-1">
                              {p.document_title || p.document_url}
                            </p>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            {p.raw_doc_id && (
                              <button
                                type="button"
                                onClick={() =>
                                  setViewerDoc({
                                    docId: p.raw_doc_id as string,
                                    title: p.document_title || `${p.file_type} Official Proof`,
                                  })
                                }
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-semibold bg-indigo-600 text-white hover:bg-indigo-700"
                              >
                                <FileText className="h-3 w-3" />
                                Inspect Proof
                              </button>
                            )}
                            {p.download_url && (
                              <a
                                href={`${API_BASE.replace(/\/api\/v1$/, "")}${p.download_url}`}
                                className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-50"
                              >
                                <Download className="h-3 w-3" />
                                Download
                              </a>
                            )}
                            <a
                              href={p.document_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-50"
                            >
                              Source
                              <ExternalLink className="h-3 w-3" />
                            </a>
                          </div>
                        </div>
                        {p.extracted_text_preview && (
                          <pre className="text-[11px] text-slate-700 bg-slate-50 border border-slate-200 rounded-lg p-2.5 whitespace-pre-wrap font-mono max-h-36 overflow-y-auto">
                            {p.extracted_text_preview.slice(0, 500)}
                            {p.extracted_text_preview.length > 500 ? "..." : ""}
                          </pre>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Linked Ministry Budget (Phase 7 fiscal_flows) */}
              <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Landmark className="h-4 w-4 text-emerald-600" />
                    <h3 className="text-xs font-bold uppercase tracking-wide text-slate-800">
                      Linked Ministry Budget (fiscal_flows · {detail.fiscal_flows.length})
                    </h3>
                  </div>
                  <Link
                    href="/money-flow"
                    className="text-[11px] font-semibold text-indigo-600 hover:underline inline-flex items-center gap-1"
                  >
                    Open Money Flow
                    <ArrowRight className="h-3 w-3" />
                  </Link>
                </div>

                {detail.fiscal_flows.length === 0 ? (
                  <p className="p-4 text-xs text-slate-500">
                    No direct Union Budget fiscal_flows matched this agency yet.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {detail.fiscal_flows.map((fl) => (
                      <div key={fl.flow_id} className="px-4 py-3 flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700">
                              {fl.fiscal_year}
                            </span>
                            {fl.account_type && (
                              <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                                {fl.account_type}
                              </span>
                            )}
                            {fl.link_source === "ENTITY_GRAPH" && (
                              <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-violet-50 text-violet-700">
                                Graph Edge
                              </span>
                            )}
                          </div>
                          <p className="text-xs font-semibold text-slate-900 mt-1">{fl.category}</p>
                          <p className="text-[11px] text-slate-500">
                            {[fl.ministry_name, fl.demand_no ? `Demand ${fl.demand_no}` : null, fl.major_head_code ? `MH ${fl.major_head_code}` : null]
                              .filter(Boolean)
                              .join(" · ") || fl.flow_stage}
                          </p>
                        </div>
                        <div className="text-right shrink-0">
                          <p className="text-sm font-bold text-slate-900">{fmtInr(fl.amount_inr)}</p>
                          {fl.share_pct != null && (
                            <p className="text-[10px] text-slate-500">{fl.share_pct.toFixed(2)}% share</p>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Linked Ministry / State Workforce Strength (Phase 8) */}
              <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Users className="h-4 w-4 text-indigo-600" />
                    <h3 className="text-xs font-bold uppercase tracking-wide text-slate-800">
                      Linked Workforce Strength (Phase 8)
                    </h3>
                  </div>
                  <Link
                    href="/workforce"
                    className="text-[11px] font-semibold text-indigo-600 hover:underline inline-flex items-center gap-1"
                  >
                    Open Workforce
                    <ArrowRight className="h-3 w-3" />
                  </Link>
                </div>

                {!detail.workforce ? (
                  <p className="p-4 text-xs text-slate-500">
                    No matching Phase 8 establishment strength record found for this agency.
                  </p>
                ) : (
                  <div className="p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-bold text-slate-900">
                          {detail.workforce.ministry_or_state}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          {detail.workforce.fiscal_year} · {detail.workforce.entity_level.replace(/_/g, " ")}
                        </p>
                      </div>
                      <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 ring-1 ring-inset ring-amber-200">
                        {detail.workforce.vacancy_rate_pct.toFixed(1)}% Vacancy
                      </span>
                    </div>

                    <div className="grid grid-cols-3 gap-2.5 text-center">
                      <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                        <p className="text-[10px] uppercase text-slate-500">Sanctioned</p>
                        <p className="text-sm font-bold text-slate-900 mt-0.5">
                          {detail.workforce.total_sanctioned.toLocaleString("en-IN")}
                        </p>
                      </div>
                      <div className="rounded-lg bg-emerald-50/70 border border-emerald-200 p-2.5">
                        <p className="text-[10px] uppercase text-emerald-700">Filled</p>
                        <p className="text-sm font-bold text-emerald-800 mt-0.5">
                          {detail.workforce.total_filled.toLocaleString("en-IN")}
                        </p>
                      </div>
                      <div className="rounded-lg bg-rose-50/70 border border-rose-200 p-2.5">
                        <p className="text-[10px] uppercase text-rose-700">Vacant</p>
                        <p className="text-sm font-bold text-rose-800 mt-0.5">
                          {detail.workforce.total_vacant.toLocaleString("en-IN")}
                        </p>
                      </div>
                    </div>

                    {detail.workforce.groups.length > 0 && (
                      <div className="space-y-1.5 pt-1">
                        {detail.workforce.groups.map((g) => (
                          <div key={g.service_group} className="text-xs">
                            <div className="flex items-center justify-between mb-0.5">
                              <span className="font-medium text-slate-700">
                                {g.service_group.replace("_", " ")}
                              </span>
                              <span className="text-[11px] text-slate-500">
                                {g.vacant_strength.toLocaleString("en-IN")} vacant /{" "}
                                {g.sanctioned_strength.toLocaleString("en-IN")} ({g.vacancy_rate_pct.toFixed(1)}%)
                              </span>
                            </div>
                            <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                              <div
                                className="h-full rounded-full bg-indigo-500"
                                style={{
                                  width: `${Math.min(100, Math.max(4, 100 - g.vacancy_rate_pct))}%`,
                                }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </section>

              {/* Related Public Tenders */}
              <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-blue-600" />
                    <h3 className="text-xs font-bold uppercase tracking-wide text-slate-800">
                      Related Public Tenders ({detail.related_tenders.length})
                    </h3>
                  </div>
                  <Link
                    href={detail.state ? `/tenders?state=${encodeURIComponent(detail.state)}` : "/tenders"}
                    className="text-[11px] font-semibold text-indigo-600 hover:underline inline-flex items-center gap-1"
                  >
                    Browse Tenders
                    <ArrowRight className="h-3 w-3" />
                  </Link>
                </div>

                {detail.related_tenders.length === 0 ? (
                  <p className="p-4 text-xs text-slate-500">
                    No matching tenders linked to this agency or state yet.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {detail.related_tenders.map((t) => (
                      <div key={t.tender_id} className="px-4 py-3 flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="text-xs font-semibold text-slate-900 line-clamp-2">{t.title}</p>
                          <p className="text-[11px] text-slate-500 mt-0.5">
                            <span className="font-mono">{t.official_ref_no}</span>
                            {t.state ? ` · ${t.state}` : ""}
                            {t.department_name ? ` · ${t.department_name}` : ""}
                          </p>
                        </div>
                        <div className="text-right shrink-0">
                          <p className="text-xs font-bold text-slate-900">
                            {fmtInr(t.estimated_value_inr)}
                          </p>
                          <span className="inline-block mt-0.5 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                            {t.status}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Entity Graph Edges */}
              <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center gap-2">
                  <Network className="h-4 w-4 text-purple-600" />
                  <h3 className="text-xs font-bold uppercase tracking-wide text-slate-800">
                    Entity Graph Relationships ({detail.entity_links.length})
                  </h3>
                </div>

                {detail.entity_links.length === 0 ? (
                  <p className="p-4 text-xs text-slate-500">No entity_links edges recorded yet.</p>
                ) : (
                  <div className="p-4 grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {detail.entity_links.map((lk) => (
                      <div
                        key={lk.link_id}
                        className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 flex items-start justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-violet-100 text-violet-800">
                              {lk.relation_type}
                            </span>
                            <span className="text-[10px] font-semibold text-slate-600">{lk.to_type}</span>
                          </div>
                          <p className="text-xs font-medium text-slate-900 mt-1 truncate">
                            {lk.target_label || lk.to_id}
                          </p>
                        </div>
                        <span className="text-[11px] font-mono text-slate-500 shrink-0">
                          {Math.round(lk.confidence_score * 100)}%
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </div>
      <DocumentViewerModal
        docId={viewerDoc?.docId ?? null}
        title={viewerDoc?.title}
        onClose={() => setViewerDoc(null)}
      />
    </div>
  );
}
