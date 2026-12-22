"use client";

import Link from "next/link";
import { ExternalLink, MapPin, X } from "lucide-react";
import { StateIntelligenceView } from "@/components/StateIntelligenceView";

interface StateIntelligenceDrawerProps {
  stateName: string | null;
  onClose: () => void;
  onSelectTender?: (tenderId: string) => void;
  onSelectProject?: (projectId: string) => void;
  onSelectSignal?: (signalId: string) => void;
}

export function StateIntelligenceDrawer({
  stateName,
  onClose,
  onSelectTender,
  onSelectProject,
  onSelectSignal,
}: StateIntelligenceDrawerProps) {
  if (!stateName) return null;

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end bg-slate-900/40 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-3xl bg-slate-50 h-full overflow-y-auto shadow-2xl border-l border-slate-200 flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sticky top-0 z-10 bg-white border-b border-slate-200 px-6 py-4 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-indigo-600">
              <MapPin className="h-3.5 w-3.5" />
              Unified State Intelligence
            </div>
            <h2 className="text-lg font-bold text-slate-900 mt-0.5 leading-snug">{stateName}</h2>
            <p className="text-xs text-slate-500">
              FC Devolution · Workforce Vacancies · Projects &amp; Tenders · Live Scraped Signals
            </p>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <Link
              href={`/states/${encodeURIComponent(stateName)}`}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-indigo-50 text-indigo-700 hover:bg-indigo-100 transition-colors"
            >
              Full Page
              <ExternalLink className="h-3 w-3" />
            </Link>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              aria-label="Close state intelligence drawer"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="p-6 flex-1">
          <StateIntelligenceView
            stateName={stateName}
            onSelectTender={onSelectTender}
            onSelectProject={onSelectProject}
            onSelectSignal={onSelectSignal}
          />
        </div>
      </div>
    </div>
  );
}
