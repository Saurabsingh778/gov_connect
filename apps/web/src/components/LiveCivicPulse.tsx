"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  IndianRupee,
  MapPin,
  Radar,
  Scale,
  ShoppingBag,
  Sparkles,
} from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import { ProvenanceBadge, type DataProvenance } from "@/components/ProvenanceBadge";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface PulseSignalItem {
  signal_id: string;
  scraper_code: string;
  signal_type: string;
  title: string;
  summary: string | null;
  source_lang: "en" | "hi";
  title_en: string | null;
  title_hi: string | null;
  ministry_or_agency: string | null;
  state: string | null;
  amount_inr: string | null;
  severity_or_tag: string;
  published_at: string | null;
  scraped_at: string;
  source_url: string;
  data_provenance?: DataProvenance;
}

type PulseFilterKey =
  | "ALL"
  | "pib_press_releases"
  | "cag_audit_reports"
  | "prs_parliament_bills"
  | "cppp_gem_tenders"
  | "rbi_press_releases"
  | "sansad_parliament_qa"
  | "cga_monthly_accounts"
  | "cppp_award_of_contract"
  | "debarment_watchlists";

interface LiveCivicPulseProps {
  onSelectSignal: (signalId: string) => void;
}

function fmtAmount(inrStr: string | null | undefined): string | null {
  if (!inrStr) return null;
  const val = Number(inrStr);
  if (!Number.isFinite(val) || val <= 0) return null;
  const cr = val / 1e7;
  if (cr >= 100000) return `₹${(cr / 100000).toFixed(2)} Lakh Cr`;
  if (cr >= 1) return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: 1 })} Cr`;
  return `₹${(val / 1e5).toFixed(1)} Lakh`;
}

function tagClasses(tag: string): string {
  switch (tag) {
    case "AUDIT_RED_FLAG":
    case "DEBARMENT_RED_FLAG":
    case "RED_FLAG_AWARD":
    case "CLEARANCE_STALLED":
    case "DISTRICT_STALLED":
      return "bg-rose-50 text-rose-700 ring-rose-200";
    case "CONTRACT_AWARD":
    case "LAND_NH_ACT_3A":
    case "LAND_NH_ACT_3D":
    case "SCHEME_PMGSY":
      return "bg-sky-50 text-sky-800 ring-sky-200";
    case "SOVEREIGN_DEBT":
      return "bg-amber-50 text-amber-800 ring-amber-200";
    case "CABINET_DECISION":
      return "bg-indigo-50 text-indigo-700 ring-indigo-200";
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
    case "POSTING_CHANGE":
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    default:
      return "bg-slate-100 text-slate-700 ring-slate-200";
  }
}

export function LiveCivicPulse({ onSelectSignal }: LiveCivicPulseProps) {
  const { locale } = useLanguage();
  const [signals, setSignals] = useState<PulseSignalItem[]>([]);
  const [totalSignals, setTotalSignals] = useState<number>(0);
  const [activeFilter, setActiveFilter] = useState<PulseFilterKey>("ALL");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/scrapers/signals?page_size=24`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!active || !data) return;
        setSignals(data.items || []);
        setTotalSignals(Number(data.total || 0));
      })
      .catch(() => {
        // Silently degrade if scraper endpoint unavailable
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const visibleSignals = useMemo(() => {
    if (activeFilter !== "ALL") {
      return signals.filter((s) => s.scraper_code === activeFilter).slice(0, 4);
    }
    const preferredOrder = [
      "sansad_parliament_qa",
      "cga_monthly_accounts",
      "pib_press_releases",
      "cag_audit_reports",
      "prs_parliament_bills",
      "cppp_gem_tenders",
      "rbi_press_releases",
    ];
    const picked: PulseSignalItem[] = [];
    const seen = new Set<string>();
    for (const code of preferredOrder) {
      const match = signals.find((s) => s.scraper_code === code && !seen.has(s.signal_id));
      if (match) {
        picked.push(match);
        seen.add(match.signal_id);
      }
      if (picked.length >= 4) break;
    }
    for (const s of signals) {
      if (picked.length >= 4) break;
      if (!seen.has(s.signal_id)) {
        picked.push(s);
        seen.add(s.signal_id);
      }
    }
    return picked;
  }, [signals, activeFilter]);

  if (!loading && signals.length === 0) {
    return null;
  }

  return (
    <section className="card-modern overflow-hidden">
      {/* Header Strip */}
      <div className="px-5 py-4 bg-gradient-to-r from-slate-50 via-indigo-50/40 to-white border-b border-slate-100 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200 text-[11px] font-bold uppercase tracking-wider">
            <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
            Live Civic Pulse
          </span>
          <span className="text-xs text-slate-600">
            Latest official signals across 15 government portals
            {totalSignals > 0 ? (
              <span className="ml-1.5 font-semibold text-slate-900">
                ({totalSignals.toLocaleString("en-IN")} live)
              </span>
            ) : null}
          </span>
        </div>

        <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-0.5 lg:pb-0">
          {(
            [
              { key: "ALL", label: "All", icon: Sparkles },
              { key: "sansad_parliament_qa", label: "Parliament Q&A", icon: Scale },
              { key: "cga_monthly_accounts", label: "CGA Actuals", icon: IndianRupee },
              { key: "pib_press_releases", label: "PIB Cabinet", icon: Radar },
              { key: "cag_audit_reports", label: "CAG Audits", icon: AlertTriangle },
              { key: "prs_parliament_bills", label: "PRS Bills", icon: Scale },
              { key: "cppp_gem_tenders", label: "GeM / CPPP", icon: ShoppingBag },
            ] as const
          ).map((pill) => {
            const Icon = pill.icon;
            const active = activeFilter === pill.key;
            return (
              <button
                key={pill.key}
                type="button"
                onClick={() => setActiveFilter(pill.key)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[11px] font-semibold transition-all whitespace-nowrap shrink-0 ${
                  active
                    ? "bg-slate-900 text-white shadow-sm"
                    : "bg-white text-slate-600 border border-slate-200 hover:border-indigo-300 hover:text-indigo-700"
                }`}
              >
                <Icon className="h-3 w-3" />
                {pill.label}
              </button>
            );
          })}

          <Link
            href="/scrapers"
            className="ml-1 inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-[11px] font-semibold text-indigo-600 bg-indigo-50 hover:bg-indigo-100 transition-colors whitespace-nowrap shrink-0"
          >
            All Signals
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      </div>

      {/* Signal Cards */}
      <div className="p-4 sm:p-5">
        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3.5">
            {[0, 1, 2, 3].map((idx) => (
              <div
                key={idx}
                className="h-32 rounded-2xl bg-slate-100/80 border border-slate-200/70 animate-pulse p-4"
              />
            ))}
          </div>
        ) : visibleSignals.length === 0 ? (
          <p className="text-xs text-slate-500 py-6 text-center">
            No signals yet for this filter. Open Live Signals &amp; Proofs to refresh portals.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3.5">
            {visibleSignals.map((sig) => {
              const shownTitle =
                locale === "hi"
                  ? sig.title_hi || sig.title
                  : sig.title_en || sig.title;
              const amt = fmtAmount(sig.amount_inr);
              return (
                <button
                  key={sig.signal_id}
                  type="button"
                  onClick={() => onSelectSignal(sig.signal_id)}
                  className="text-left rounded-2xl bg-slate-50/70 hover:bg-white border border-slate-200/80 hover:border-indigo-300 hover:shadow-md hover:shadow-indigo-500/5 p-4 transition-all duration-200 flex flex-col justify-between gap-3 group"
                >
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <div className="flex items-center gap-1 flex-wrap">
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ring-1 ring-inset ${tagClasses(
                            sig.severity_or_tag
                          )}`}
                        >
                          {sig.severity_or_tag.replace(/_/g, " ")}
                        </span>
                        <ProvenanceBadge provenance={sig.data_provenance} />
                      </div>
                      {amt && (
                        <span className="inline-flex items-center gap-0.5 text-[10px] font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full">
                          <IndianRupee className="h-2.5 w-2.5" />
                          {amt.replace("₹", "")}
                        </span>
                      )}
                    </div>
                    <p className="text-[13px] font-semibold text-slate-900 leading-snug line-clamp-2 group-hover:text-indigo-700 transition-colors">
                      {shownTitle}
                    </p>
                  </div>

                  <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500 pt-2.5 border-t border-slate-200/70">
                    <span className="truncate font-medium">
                      {sig.ministry_or_agency || sig.scraper_code}
                    </span>
                    {sig.state && (
                      <span className="inline-flex items-center gap-0.5 text-sky-700 font-semibold shrink-0">
                        <MapPin className="h-2.5 w-2.5" />
                        {sig.state}
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
