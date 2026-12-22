"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ArrowLeft, MapPin } from "lucide-react";
import { StateIntelligenceView } from "@/components/StateIntelligenceView";
import { TenderDetailDrawer } from "@/components/TenderDetailDrawer";
import { ProjectDetailDrawer } from "@/components/ProjectDetailDrawer";
import { SignalDetailDrawer } from "@/components/SignalDetailDrawer";

export default function StateIntelligencePage() {
  const params = useParams<{ state: string }>();
  const stateName = decodeURIComponent(String(params?.state || "Uttar Pradesh"));

  const [activeTenderId, setActiveTenderId] = useState<string | null>(null);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [activeSignalId, setActiveSignalId] = useState<string | null>(null);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <Link
            href="/"
            className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to 36-State India Map
          </Link>
          <div className="flex items-center gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <MapPin className="h-4 w-4" />
            </span>
            <div>
              <h1 className="text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight">
                {stateName} — State Intelligence Hub
              </h1>
              <p className="text-xs sm:text-sm text-slate-600">
                Unified view of Finance Commission Devolution (Phase 7.2), Workforce Vacancies (Phase 8), Public Projects/Tenders, and Live Civic Signals (Phase 9.2).
              </p>
            </div>
          </div>
        </div>
      </div>

      <StateIntelligenceView
        stateName={stateName}
        onSelectTender={(id) => setActiveTenderId(id)}
        onSelectProject={(id) => setActiveProjectId(id)}
        onSelectSignal={(id) => setActiveSignalId(id)}
      />

      <TenderDetailDrawer tenderId={activeTenderId} onClose={() => setActiveTenderId(null)} />
      <ProjectDetailDrawer projectId={activeProjectId} onClose={() => setActiveProjectId(null)} />
      <SignalDetailDrawer signalId={activeSignalId} onClose={() => setActiveSignalId(null)} />
    </div>
  );
}
