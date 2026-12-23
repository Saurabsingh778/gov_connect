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
    <section className="rounded-xl bg-white border border-indigo-200 shadow-sm overflow-hidden">
      {/* Top Breaking Strip Header */}
      <div className="px-5 py-3.5 bg-indigo-50/70 border-b border-indigo-100 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-800 ring-1 ring-inset ring-emerald-300 text-[11px] font-bold uppercase tracking-wider">
            <span className="h-2 w-2 rounded-full bg-emerald-600 animate-pulse" />
            Live Civic Pulse
          </span>
          <span className="text-xs text-slate-700">
            Real-time breaking signals from{" "}
            <strong className="text-slate-900">PIB</strong>,{" "}
            <strong className="text-slate-900">CAG</strong>,{" "}
            <strong className="text-slate-900">PRS Bills</strong> &amp;{" "}
            <strong className="text-slate-900">GeM/CPPP</strong>
            {totalSignals > 0 ? ` (${totalSignals} live)` : ""}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { key: "ALL", label: "All Breaking", icon: Sparkles },
              { key: "sansad_parliament_qa", label: "Parliament Q&A", icon: Scale },
              { key: "cga_monthly_accounts", label: "CGA Actuals", icon: IndianRupee },
              { key: "pib_press_releases", label: "PIB Cabinet", icon: Radar },
              { key: "cag_audit_reports", label: "CAG Red-Flags", icon: AlertTriangle },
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
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors ${
                  active
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "bg-white text-slate-700 border border-slate-200 hover:bg-indigo-50 hover:text-indigo-700 hover:border-indigo-200"
                }`}
              >
                <Icon className="h-3 w-3" />
                {pill.label}
              </button>
            );
          })}

          <Link
            href="/scrapers"
            className="ml-1 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold text-indigo-700 hover:text-indigo-900 hover:bg-indigo-100/70 transition-colors"
          >
            Mission Control
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      </div>

      {/* Breaking Signal Cards */}
      <div className="p-4">
        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
            {[0, 1, 2, 3].map((idx) => (
              <div
                key={idx}
                className="h-28 rounded-xl bg-slate-100 border border-slate-200 animate-pulse p-3.5"
              />
            ))}
          </div>
        ) : visibleSignals.length === 0 ? (
          <p className="text-xs text-slate-500 py-4 text-center">
            No signals yet for this portal filter. Click Mission Control to run live scrapers.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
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
                  className="text-left rounded-xl bg-slate-50 hover:bg-indigo-50/50 border border-slate-200 hover:border-indigo-300 p-3.5 transition-all flex flex-col justify-between gap-2.5 group"
                >
                  <div className="space-y-1.5">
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
                        <span className="inline-flex items-center gap-0.5 text-[10px] font-bold text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded">
                          <IndianRupee className="h-2.5 w-2.5" />
                          {amt.replace("₹", "")}
                        </span>
                      )}
                    </div>
                    <p className="text-xs font-semibold text-slate-900 leading-snug line-clamp-2 group-hover:text-indigo-700 transition-colors">
                      {shownTitle}
                    </p>
                  </div>

                  <div className="flex items-center justify-between gap-2 text-[11px] text-slate-600 pt-2 border-t border-slate-200/80">
                    <span className="truncate font-medium">
                      {sig.ministry_or_agency || sig.scraper_code}
                    </span>
                    {sig.state && (
                      <span className="inline-flex items-center gap-0.5 text-sky-700 font-medium shrink-0">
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
