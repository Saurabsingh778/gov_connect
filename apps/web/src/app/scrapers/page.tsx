"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileCheck2,
  FileText,
  IndianRupee,
  Languages,
  Link2,
  MapPin,
  Network,
  Play,
  Radar,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import { SignalDetailDrawer } from "@/components/SignalDetailDrawer";
import { DocumentViewerModal } from "@/components/DocumentViewerModal";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";
import { getApiAuthHeaders } from "@/components/apiAuth";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

type TabKey = "feed" | "audit_debt" | "proofs" | "telemetry";
type DisplayLangMode = "en" | "hi" | "original";

interface ScraperCardStatus {
  scraper_code: string;
  display_name: string;
  portal_url: string;
  signal_type: string;
  description: string;
  total_signals: number;
  last_run_status: string | null;
  last_run_mode: string | null;
  last_run_at: string | null;
  last_items_fetched: number;
  last_items_new: number;
  last_duration_ms: number;
  proofs_verified_count?: number;
  proof_coverage_pct?: number;
}

interface ScrapersStatusData {
  total_scrapers: number;
  total_signals: number;
  audit_red_flags_count: number;
  sovereign_debt_signals_count: number;
  total_runs: number;
  verified_proofs_count?: number;
  scrapers: ScraperCardStatus[];
}

interface ScrapedSignalItem {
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
  content_hash: string;
  raw_metadata_json: Record<string, unknown>;
  scraped_at: string;
  entity_links_count: number;
  proof_documents_count?: number;
  has_verified_proof?: boolean;
  primary_proof_raw_doc_id?: string | null;
  data_provenance?: DataProvenance;
}

interface ProofVaultItem {
  proof_id: string;
  signal_id: string;
  raw_doc_id: string | null;
  scraper_code: string;
  document_url: string;
  document_title: string | null;
  file_type: string;
  verification_status: string;
  sha256_hash: string | null;
  byte_size: number | null;
  page_count: number | null;
  row_count: number | null;
  extracted_text_preview: string | null;
  signal_title: string | null;
  download_url: string | null;
  discovered_at: string;
}

interface ScraperRunItem {
  run_id: string;
  scraper_code: string;
  mode: string;
  status: string;
  http_status: number | null;
  items_fetched: number;
  items_new: number;
  items_updated: number;
  entity_links_created: number;
  duration_ms: number;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
}

function fmtCrore(inrStr: string | null | undefined): string | null {
  if (!inrStr) return null;
  const val = Number(inrStr);
  if (!Number.isFinite(val) || val <= 0) return null;
  const cr = val / 1e7;
  if (cr >= 100000) return `₹${(cr / 100000).toFixed(2)} Lakh Cr`;
  if (cr >= 1) return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: 1 })} Cr`;
  return `₹${(val / 1e5).toFixed(1)} Lakh`;
}

function fmtTimestamp(iso: string | null | undefined): string {
  if (!iso) return "Never";
  try {
    return new Date(iso).toLocaleString("en-IN", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function severityBadge(tag: string): string {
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
    case "PARLIAMENT_DISCLOSURE":
      return "bg-teal-50 text-teal-800 ring-teal-200";
    case "FISCAL_ACTUAL":
      return "bg-blue-50 text-blue-800 ring-blue-200";
    case "LEGAL_GAZETTE":
      return "bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-200";
    case "HIGH_IMPACT":
      return "bg-sky-50 text-sky-700 ring-sky-200";
    default:
      return "bg-slate-100 text-slate-600 ring-slate-200";
  }
}

function modeBadge(mode: string | null): string {
  if (mode === "LIVE_RSS" || mode === "LIVE_HTTP") {
    return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  }
  if (mode === "FALLBACK_CACHE") {
    return "bg-amber-50 text-amber-800 ring-amber-200";
  }
  return "bg-slate-100 text-slate-600 ring-slate-200";
}

export default function ScrapersMissionControlPage() {
  const { locale } = useLanguage();
  const [tab, setTab] = useState<TabKey>("feed");
  const [displayLang, setDisplayLang] = useState<DisplayLangMode>(locale);
  const [statusData, setStatusData] = useState<ScrapersStatusData | null>(null);
  const [signals, setSignals] = useState<ScrapedSignalItem[]>([]);
  const [signalsTotal, setSignalsTotal] = useState(0);
  const [runs, setRuns] = useState<ScraperRunItem[]>([]);
  const [proofs, setProofs] = useState<ProofVaultItem[]>([]);
  const [proofFileTypeFilter, setProofFileTypeFilter] = useState("ALL");
  const [harvestingProofs, setHarvestingProofs] = useState(false);
  const [viewerDoc, setViewerDoc] = useState<{ docId: string; title: string } | null>(null);

  // Slide-over Entity Graph & Side-by-Side Translation Drawer
  const [activeSignalId, setActiveSignalId] = useState<string | null>(null);

  // Per-card original toggle & on-demand translation state
  const [showOriginalIds, setShowOriginalIds] = useState<Record<string, boolean>>({});
  const [translatingId, setTranslatingId] = useState<string | null>(null);
  const [batchTranslating, setBatchTranslating] = useState(false);

  // Filters
  const [scraperFilter, setScraperFilter] = useState("ALL");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [q, setQ] = useState("");

  // Live run state
  const [runningCode, setRunningCode] = useState<string | null>(null);
  const [runToast, setRunToast] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Keep feed display language synced when user toggles global EN | हिं in Navbar
  useEffect(() => {
    setDisplayLang(locale);
    setShowOriginalIds({});
  }, [locale]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const sigParams = new URLSearchParams({ page_size: "60" });
      if (scraperFilter !== "ALL") sigParams.set("scraper_code", scraperFilter);
      if (tab !== "audit_debt" && severityFilter !== "ALL") {
        sigParams.set("severity", severityFilter);
      }
      if (q.trim()) sigParams.set("q", q.trim());

      const proofParams = new URLSearchParams({ page_size: "60" });
      if (scraperFilter !== "ALL") proofParams.set("scraper_code", scraperFilter);
      if (proofFileTypeFilter !== "ALL") proofParams.set("file_type", proofFileTypeFilter);
      if (q.trim()) proofParams.set("q", q.trim());

      const [stRes, sigRes, runRes, proofRes] = await Promise.all([
        fetch(`${API_BASE}/scrapers/status`),
        fetch(`${API_BASE}/scrapers/signals?${sigParams.toString()}`),
        fetch(`${API_BASE}/scrapers/runs?limit=50`),
        fetch(`${API_BASE}/scrapers/proofs?${proofParams.toString()}`),
      ]);
      if (!stRes.ok) throw new Error(`Status HTTP ${stRes.status}`);
      if (!sigRes.ok) throw new Error(`Signals HTTP ${sigRes.status}`);

      const stJson: ScrapersStatusData = await stRes.json();
      const sigJson = await sigRes.json();
      const runJson: ScraperRunItem[] = runRes.ok ? await runRes.json() : [];
      const proofJson = proofRes.ok ? await proofRes.json() : { items: [] };

      setStatusData(stJson);
      setSignals(sigJson.items || []);
      setSignalsTotal(sigJson.total || 0);
      setRuns(runJson);
      setProofs(proofJson.items || []);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load scraper mission control");
    } finally {
      setLoading(false);
    }
  }, [scraperFilter, severityFilter, proofFileTypeFilter, q, tab]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void loadAll();
    }, 150);
    return () => clearTimeout(timer);
  }, [loadAll]);

  const handleHarvestProofs = async (code: string) => {
    setHarvestingProofs(true);
    setRunToast(null);
    setError(null);
    try {
      const res = await fetch(
        `${API_BASE}/scrapers/proofs/harvest?scraper_code=${encodeURIComponent(code)}&max_signals=30`,
        {
          method: "POST",
          headers: getApiAuthHeaders(),
        }
      );
      if (!res.ok) {
        const hint = res.status === 401 || res.status === 403 ? " — set a write:scrapers API key on the Developer API page" : "";
        throw new Error(`Proof harvest failed (HTTP ${res.status}${hint})`);
      }
      const data = await res.json();
      setRunToast(
        `Proof Vault updated (${data.scraper_code}): scanned ${data.signals_scanned} signals, verified & archived ${data.proofs_verified} official proofs (${Math.round((data.bytes_archived || 0) / 1024)} KB).`
      );
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to harvest official proof documents");
    } finally {
      setHarvestingProofs(false);
    }
  };

  const handleRunScraper = async (code: string) => {
    setRunningCode(code);
    setRunToast(null);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/scrapers/run?scraper_code=${encodeURIComponent(code)}&max_items=20`, {
        method: "POST",
        headers: getApiAuthHeaders(),
      });
      if (!res.ok) {
        const hint = res.status === 401 || res.status === 403 ? " — set a write:scrapers API key on the Developer API page" : "";
        throw new Error(`Live scrape failed (HTTP ${res.status}${hint})`);
      }
      const data = await res.json();
      const alertsCreated = Number(data.total_watchlist_alerts_created || 0);
      const alertPart =
        alertsCreated > 0 ? `, ${alertsCreated} watchlist alert${alertsCreated === 1 ? "" : "s"} triggered` : "";
      setRunToast(
        `Scrape complete (${data.requested_scraper}): ${data.total_items_fetched} fetched, ${data.total_items_new} new signals, ${data.total_entity_links_created} entity_links created${alertPart}.`
      );
      window.dispatchEvent(new Event("govconnect:alerts-updated"));
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to execute live scrape");
    } finally {
      setRunningCode(null);
    }
  };

  const handleTranslateSignal = async (sig: ScrapedSignalItem, targetLang: "en" | "hi") => {
    setTranslatingId(sig.signal_id);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/scrapers/translate`, {
        method: "POST",
        headers: getApiAuthHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ signal_id: sig.signal_id, target_lang: targetLang }),
      });
      if (!res.ok) {
        const hint = res.status === 401 || res.status === 403 ? " — set a write:scrapers API key on the Developer API page" : "";
        throw new Error(`Translation failed (HTTP ${res.status}${hint})`);
      }
      const data = await res.json();
      setSignals((prev) =>
        prev.map((item) => {
          if (item.signal_id !== sig.signal_id) return item;
          return {
            ...item,
            title_en: targetLang === "en" ? data.translated_title : item.title_en,
            summary_en: targetLang === "en" ? data.translated_summary : item.summary_en,
            title_hi: targetLang === "hi" ? data.translated_title : item.title_hi,
            summary_hi: targetLang === "hi" ? data.translated_summary : item.summary_hi,
            translation_mode: data.translation_mode,
          };
        })
      );
      setShowOriginalIds((prev) => ({ ...prev, [sig.signal_id]: false }));
      setDisplayLang(targetLang);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to translate signal");
    } finally {
      setTranslatingId(null);
    }
  };

  const handleBatchTranslate = async (targetLang: "en" | "hi") => {
    setBatchTranslating(true);
    setRunToast(null);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/scrapers/translate-batch?target_lang=${targetLang}&limit=60`, {
        method: "POST",
        headers: getApiAuthHeaders(),
      });
      if (!res.ok) {
        const hint = res.status === 401 || res.status === 403 ? " — set a write:scrapers API key on the Developer API page" : "";
        throw new Error(`Batch translation failed (HTTP ${res.status}${hint})`);
      }
      const data = await res.json();
      setDisplayLang(targetLang);
      setShowOriginalIds({});
      setRunToast(
        `Translated ${data.signals_processed} signals to ${targetLang === "en" ? "English" : "Hindi"} (${data.signals_translated_live} live, ${data.signals_glossary_fallback} glossary).`
      );
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to batch translate signals");
    } finally {
      setBatchTranslating(false);
    }
  };

  const displayedSignals =
    tab === "audit_debt"
      ? signals.filter((s) => s.severity_or_tag === "AUDIT_RED_FLAG" || s.severity_or_tag === "SOVEREIGN_DEBT")
      : signals;

  const totalPortals = statusData?.total_scrapers ?? 9;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-indigo-600 mb-1">
            <Radar className="h-3.5 w-3.5" />
            Phase 9.2 · Autonomous Live Civic Scrapers + HI ↔ EN Translation
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">
            Scraper Mission Control &amp; Live Intelligence Pulse
          </h1>
          <p className="text-sm text-slate-600 mt-1 max-w-3xl">
            <strong>{totalPortals} live polite RSS &amp; HTML scrapers</strong> pulling from <strong>PIB</strong>,{" "}
            <strong>RBI</strong>, <strong>CAG</strong>, <strong>DoPT/PESB</strong>, <strong>CPPP/GeM</strong>,{" "}
            <strong>PRS Parliament Bills</strong>, and <strong>Gazette / Supreme Court</strong>. Click any signal
            to inspect its linked Ministry budget, workforce strength, related tenders, and side-by-side translation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={`${API_BASE}/exports/signals?format=csv${scraperFilter !== "ALL" ? `&scraper_code=${encodeURIComponent(scraperFilter)}` : ""}`}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 shadow-sm"
          >
            <Download className="h-3.5 w-3.5" />
            Export Bilingual CSV
          </a>
          <button
            type="button"
            disabled={batchTranslating}
            onClick={() => void handleBatchTranslate(displayLang === "hi" ? "hi" : "en")}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold bg-white border border-indigo-300 text-indigo-700 hover:bg-indigo-50 disabled:opacity-50 shadow-sm transition-colors"
          >
            <Languages className={`h-3.5 w-3.5 ${batchTranslating ? "animate-pulse" : ""}`} />
            {batchTranslating
              ? "Translating..."
              : displayLang === "hi"
              ? "Live Translate All → हिं"
              : "Live Translate All → EN"}
          </button>
          <button
            type="button"
            disabled={harvestingProofs}
            onClick={() => void handleHarvestProofs(scraperFilter !== "ALL" ? scraperFilter : "all")}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 shadow-sm transition-colors"
          >
            <FileCheck2 className={`h-3.5 w-3.5 ${harvestingProofs ? "animate-pulse" : ""}`} />
            {harvestingProofs ? "Gathering Proofs..." : `Gather Official Proofs (${statusData?.verified_proofs_count ?? 0})`}
          </button>
          <button
            type="button"
            disabled={runningCode !== null}
            onClick={() => void handleRunScraper("all")}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50 shadow-sm transition-colors"
          >
            {runningCode === "all" ? (
              <RefreshCw className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Play className="h-3.5 w-3.5" />
            )}
            {runningCode === "all" ? "Scraping All 7 Portals..." : `Run All ${totalPortals} Live Scrapers`}
          </button>
        </div>
      </div>

      {/* DPDP & Robots Banner */}
      <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 px-4 py-3 flex items-start sm:items-center gap-2.5 text-xs text-emerald-900">
        <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5 sm:mt-0" />
        <span>
          <strong>Polite, Bilingual &amp; DPDP-Safe Live Engine:</strong> Respects{" "}
          <code className="bg-emerald-100 px-1 rounded">robots.txt</code>, archives SHA-256 raw payloads, runs
          pre-persistence DPDP PII scrubbing, auto-translates Hindi ↔ English notices, auto-evaluates saved
          watchlists, and transparently labels every run as{" "}
          <code className="bg-emerald-100 px-1 rounded">LIVE_RSS</code> /{" "}
          <code className="bg-emerald-100 px-1 rounded">LIVE_HTTP</code> or{" "}
          <code className="bg-emerald-100 px-1 rounded">FALLBACK_CACHE</code>.
        </span>
      </div>

      {runToast && (
        <div className="rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 flex items-center gap-2 text-xs font-medium text-indigo-900">
          <CheckCircle2 className="h-4 w-4 text-indigo-600 shrink-0" />
          {runToast}
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">{error}</div>
      )}

      {/* 7 Live Portal Cards */}
      {statusData && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {statusData.scrapers.map((sc) => {
            const isBusy = runningCode === sc.scraper_code || runningCode === "all";
            return (
              <div
                key={sc.scraper_code}
                className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col justify-between gap-3"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ring-1 ring-inset ${modeBadge(
                        sc.last_run_mode
                      )}`}
                    >
                      {sc.last_run_mode || "NOT RUN YET"}
                    </span>
                    <span className="text-xs font-mono font-bold text-slate-800">{sc.total_signals} signals</span>
                  </div>
                  <h2 className="text-sm font-bold text-slate-900 leading-snug">{sc.display_name}</h2>
                  <p className="text-xs text-slate-500 line-clamp-2">{sc.description}</p>
                </div>

                <div className="pt-2 border-t border-slate-100 flex items-center justify-between gap-2 text-[11px] text-slate-500">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3 w-3" />
                    {fmtTimestamp(sc.last_run_at)}
                  </span>
                  <button
                    type="button"
                    disabled={runningCode !== null}
                    onClick={() => void handleRunScraper(sc.scraper_code)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md font-semibold bg-slate-100 text-slate-700 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-40 transition-colors"
                  >
                    <RefreshCw className={`h-3 w-3 ${isBusy ? "animate-spin" : ""}`} />
                    {isBusy ? "Running..." : "Run Live"}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Tabs + Feed Language Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
        <div className="inline-flex flex-wrap rounded-xl bg-slate-200/70 p-1 text-xs font-medium gap-1">
          {(
            [
              { key: "feed", label: `Live Cross-Portal Feed (${signalsTotal})`, icon: Radar },
              {
                key: "audit_debt",
                label: `CAG Red-Flags & RBI Debt (${(statusData?.audit_red_flags_count ?? 0) + (statusData?.sovereign_debt_signals_count ?? 0)})`,
                icon: AlertTriangle,
              },
              { key: "proofs", label: `Proof Vault (${statusData?.verified_proofs_count ?? proofs.length})`, icon: FileCheck2 },
              { key: "telemetry", label: `Run Telemetry (${runs.length})`, icon: Activity },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => setTab(item.key)}
                className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg transition-colors ${
                  tab === item.key ? "bg-white text-indigo-700 shadow-sm" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          {/* Bidirectional HI <-> EN Feed Toggle */}
          <div className="inline-flex items-center rounded-lg border border-slate-300 bg-white p-0.5 shadow-sm">
            <span className="px-2 text-[11px] font-medium text-slate-500 inline-flex items-center gap-1">
              <Languages className="h-3.5 w-3.5 text-indigo-600" />
              Feed:
            </span>
            {(
              [
                { key: "en", label: "English" },
                { key: "hi", label: "हिन्दी" },
                { key: "original", label: "Original" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.key}
                type="button"
                onClick={() => {
                  setDisplayLang(opt.key);
                  setShowOriginalIds({});
                }}
                className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-colors ${
                  displayLang === opt.key
                    ? "bg-indigo-600 text-white"
                    : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <Link href="/money-flow" className="text-indigo-600 hover:underline font-medium">
            Money Flow →
          </Link>
          <span className="text-slate-300">|</span>
          <Link href="/workforce" className="text-indigo-600 hover:underline font-medium">
            Workforce →
          </Link>
        </div>
      </div>

      {/* TAB 1 & 2: LIVE INTELLIGENCE FEED */}
      {(tab === "feed" || tab === "audit_debt") && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-4 gap-3">
            <div className="sm:col-span-2 relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search Cabinet approvals, CAG audits, GeM tenders, Parliament Bills, SC notices..."
                className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>
            <select
              value={scraperFilter}
              onChange={(e) => setScraperFilter(e.target.value)}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white"
            >
              <option value="ALL">All {totalPortals} Live Portals</option>
              <option value="pib_press_releases">PIB Press Releases</option>
              <option value="rbi_press_releases">RBI Sovereign Debt &amp; Policy</option>
              <option value="cag_audit_reports">CAG Audit Reports</option>
              <option value="dopt_pesb_postings">DoPT / PESB Postings</option>
              <option value="cppp_gem_tenders">CPPP &amp; GeM Live Tenders</option>
              <option value="prs_parliament_bills">PRS Parliament Bills</option>
              <option value="gazette_sc_notices">Gazette &amp; Supreme Court</option>
            </select>
            {tab === "feed" ? (
              <select
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white"
              >
                <option value="ALL">All Signal Tags</option>
                <option value="AUDIT_RED_FLAG">CAG Audit Red-Flag</option>
                <option value="SOVEREIGN_DEBT">RBI Sovereign Debt</option>
                <option value="CABINET_DECISION">Cabinet Decision</option>
                <option value="POSTING_CHANGE">Posting / Board Change</option>
                <option value="TENDER_NOTICE">CPPP / GeM Tender</option>
                <option value="LEGISLATIVE_BILL">Parliament Bill</option>
                <option value="LEGAL_GAZETTE">Gazette / Supreme Court</option>
                <option value="HIGH_IMPACT">High Impact</option>
              </select>
            ) : (
              <div className="flex items-center px-3 text-xs font-medium text-rose-700 bg-rose-50 rounded-lg border border-rose-200">
                Showing CAG Audits &amp; RBI Debt Only
              </div>
            )}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 shadow-sm divide-y divide-slate-100">
            {loading && <p className="p-8 text-center text-sm text-slate-500">Loading live scraped signals...</p>}
            {!loading && displayedSignals.length === 0 && (
              <div className="p-8 text-center space-y-2">
                <p className="text-sm text-slate-600">No scraped signals yet for this filter.</p>
                <p className="text-xs text-slate-500">
                  Click <strong>Run All {totalPortals} Live Scrapers</strong> above or run{" "}
                  <code className="bg-slate-100 px-1.5 py-0.5 rounded">make wave7</code>.
                </p>
              </div>
            )}
            {!loading &&
              displayedSignals.map((sig) => {
                const amt = fmtCrore(sig.amount_inr);
                const runMode = String(sig.raw_metadata_json?.mode || "");
                const showOrig = Boolean(showOriginalIds[sig.signal_id]) || displayLang === "original";

                let shownTitle = sig.title;
                let shownSummary = sig.summary;
                let translatedLabel: string | null = null;

                if (!showOrig && displayLang === "en" && sig.source_lang === "hi" && sig.title_en) {
                  shownTitle = sig.title_en;
                  shownSummary = sig.summary_en || sig.summary;
                  translatedLabel = "Translated HI → EN";
                } else if (!showOrig && displayLang === "hi" && sig.source_lang === "en" && sig.title_hi) {
                  shownTitle = sig.title_hi;
                  shownSummary = sig.summary_hi || sig.summary;
                  translatedLabel = "Translated EN → HI";
                }

                const targetForLiveBtn: "en" | "hi" = sig.source_lang === "hi" ? "en" : "hi";
                const isTranslatingThis = translatingId === sig.signal_id;

                return (
                  <div
                    key={sig.signal_id}
                    onClick={() => setActiveSignalId(sig.signal_id)}
                    className="p-4 hover:bg-indigo-50/40 cursor-pointer flex flex-col lg:flex-row lg:items-start justify-between gap-3 transition-colors group"
                  >
                    <div className="space-y-1.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ring-1 ring-inset ${severityBadge(
                            sig.severity_or_tag
                          )}`}
                        >
                          {sig.severity_or_tag.replace(/_/g, " ")}
                        </span>
                        <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                          {sig.scraper_code}
                        </span>
                        <ProvenanceBadge provenance={sig.data_provenance} />
                        {runMode && (
                          <span
                            className={`text-[10px] font-semibold px-1.5 py-0.5 rounded ring-1 ring-inset ${modeBadge(
                              runMode
                            )}`}
                          >
                            {runMode}
                          </span>
                        )}
                        {translatedLabel && (
                          <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 ring-1 ring-inset ring-indigo-200">
                            <Languages className="h-3 w-3" />
                            {translatedLabel}
                          </span>
                        )}
                        {amt && (
                          <span className="inline-flex items-center gap-0.5 text-[11px] font-bold px-2 py-0.5 rounded bg-emerald-50 text-emerald-700">
                            <IndianRupee className="h-3 w-3" />
                            {amt.replace("₹", "")}
                          </span>
                        )}
                        {sig.state && (
                          <span className="inline-flex items-center gap-0.5 text-[11px] font-medium px-2 py-0.5 rounded bg-sky-50 text-sky-700">
                            <MapPin className="h-3 w-3" />
                            {sig.state}
                          </span>
                        )}
                        {sig.entity_links_count > 0 && (
                          <span className="inline-flex items-center gap-0.5 text-[11px] font-medium px-2 py-0.5 rounded bg-violet-50 text-violet-700">
                            <Link2 className="h-3 w-3" />
                            {sig.entity_links_count} graph links
                          </span>
                        )}
                      </div>

                      <h3 className="text-sm font-semibold text-slate-900 group-hover:text-indigo-700 transition-colors leading-snug">
                        {shownTitle}
                      </h3>
                      {shownSummary && <p className="text-xs text-slate-600 line-clamp-2">{shownSummary}</p>}

                      <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500 pt-0.5">
                        {sig.ministry_or_agency && (
                          <span>
                            Agency: <strong className="text-slate-700">{sig.ministry_or_agency}</strong>
                          </span>
                        )}
                        <span>
                          · Published: <strong>{fmtTimestamp(sig.published_at || sig.scraped_at)}</strong>
                        </span>
                        <span>
                          · Source Lang: <strong className="uppercase">{sig.source_lang}</strong>
                        </span>
                      </div>
                    </div>

                    <div
                      className="shrink-0 flex flex-wrap lg:flex-col items-end gap-1.5"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => setActiveSignalId(sig.signal_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 text-white hover:bg-indigo-700 transition-colors shadow-sm"
                        >
                          <Network className="h-3 w-3" />
                          Inspect Graph
                        </button>
                        <a
                          href={sig.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-white border border-slate-300 text-slate-700 hover:bg-indigo-50 hover:text-indigo-700 hover:border-indigo-300 transition-colors"
                        >
                          Source
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      </div>

                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          disabled={isTranslatingThis}
                          onClick={() => void handleTranslateSignal(sig, targetForLiveBtn)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium bg-indigo-50 text-indigo-700 hover:bg-indigo-100 disabled:opacity-50 transition-colors"
                        >
                          <Languages className="h-3 w-3" />
                          {isTranslatingThis
                            ? "..."
                            : targetForLiveBtn === "en"
                            ? "Translate → EN"
                            : "हिन्दी में अनुवाद"}
                        </button>
                        {translatedLabel && (
                          <button
                            type="button"
                            onClick={() =>
                              setShowOriginalIds((prev) => ({ ...prev, [sig.signal_id]: !prev[sig.signal_id] }))
                            }
                            className="px-2 py-1 rounded-md text-[11px] font-medium bg-slate-100 text-slate-600 hover:bg-slate-200 transition-colors"
                          >
                            Original
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
          </div>
        </div>
      )}

      {/* TAB 3: RUN TELEMETRY */}
      {tab === "telemetry" && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase tracking-wider text-[10px]">
              <tr>
                <th className="px-4 py-3 text-left font-semibold">Scraper</th>
                <th className="px-4 py-3 text-left font-semibold">Mode</th>
                <th className="px-4 py-3 text-left font-semibold">Status</th>
                <th className="px-4 py-3 text-right font-semibold">HTTP</th>
                <th className="px-4 py-3 text-right font-semibold">Fetched</th>
                <th className="px-4 py-3 text-right font-semibold">New</th>
                <th className="px-4 py-3 text-right font-semibold">Links</th>
                <th className="px-4 py-3 text-right font-semibold">Duration</th>
                <th className="px-4 py-3 text-left font-semibold">Started</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {runs.map((r) => (
                <tr key={r.run_id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-mono font-semibold text-slate-800">{r.scraper_code}</td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ring-1 ring-inset ${modeBadge(r.mode)}`}>
                      {r.mode}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-medium text-emerald-700">{r.status}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{r.http_status ?? "—"}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{r.items_fetched}</td>
                  <td className="px-4 py-2.5 text-right font-mono font-bold text-indigo-700">{r.items_new}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{r.entity_links_created}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{r.duration_ms} ms</td>
                  <td className="px-4 py-2.5 text-slate-500">{fmtTimestamp(r.started_at)}</td>
                </tr>
              ))}
              {runs.length === 0 && (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                    No scraper runs recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* TAB 3: OFFICIAL PROOF VAULT (PDF / CSV / TXT / XLSX) */}
      {tab === "proofs" && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {(["ALL", "PDF", "CSV", "TXT", "XLSX", "DOCX"] as const).map((ft) => (
                <button
                  key={ft}
                  type="button"
                  onClick={() => setProofFileTypeFilter(ft)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                    proofFileTypeFilter === ft
                      ? "bg-emerald-600 text-white border-emerald-600"
                      : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {ft === "ALL" ? "All Formats" : ft}
                </button>
              ))}
            </div>
            <button
              type="button"
              disabled={harvestingProofs}
              onClick={() => void handleHarvestProofs(scraperFilter !== "ALL" ? scraperFilter : "all")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-700 text-white hover:bg-emerald-800 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${harvestingProofs ? "animate-spin" : ""}`} />
              {harvestingProofs ? "Scanning Official Portals..." : "Scan & Archive Missing Proofs"}
            </button>
          </div>

          {proofs.length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
              No archived proof documents match your filter yet. Click <strong>Scan &amp; Archive Missing Proofs</strong> to gather PDF/CSV/TXT evidence from official portal pages.
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {proofs.map((p) => (
                <div key={p.proof_id} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                          {p.file_type}
                        </span>
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200">
                          {p.verification_status.replace(/_/g, " ")}
                        </span>
                        <span className="text-[10px] font-mono text-slate-500">{p.scraper_code}</span>
                        {p.byte_size != null && (
                          <span className="text-[10px] font-mono text-slate-400">
                            {Math.max(1, Math.round(p.byte_size / 1024))} KB
                          </span>
                        )}
                      </div>
                      <h3 className="text-sm font-bold text-slate-900 mt-1 line-clamp-2">
                        {p.document_title || p.document_url}
                      </h3>
                      {p.signal_title && (
                        <button
                          type="button"
                          onClick={() => setActiveSignalId(p.signal_id)}
                          className="text-[11px] text-indigo-600 hover:underline mt-0.5 text-left line-clamp-1"
                        >
                          Signal: {p.signal_title}
                        </button>
                      )}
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
                          Inspect
                        </button>
                      )}
                      <a
                        href={p.document_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-50"
                      >
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  </div>
                  {p.extracted_text_preview && (
                    <p className="text-xs text-slate-600 bg-slate-50 rounded-lg p-2.5 border border-slate-100 line-clamp-3 font-mono">
                      {p.extracted_text_preview}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Signal Detail & Entity Graph Slide-over Drawer */}
      <SignalDetailDrawer
        signalId={activeSignalId}
        onClose={() => setActiveSignalId(null)}
      />
      <DocumentViewerModal
        docId={viewerDoc?.docId ?? null}
        title={viewerDoc?.title}
        onClose={() => setViewerDoc(null)}
      />
    </div>
  );
}
