"use client";

import { Network } from "lucide-react";
import type { EntityLinkOut } from "@/lib/types";
import { relationBadgeClasses } from "@/lib/format";

interface EntityLinksCardProps {
  links: EntityLinkOut[];
  currentEntityId: string;
}

export function EntityLinksCard({ links, currentEntityId }: EntityLinksCardProps) {
  if (!links || links.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 p-4 text-xs text-slate-500">
        No entity graph relationships recorded yet.
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
      {links.map((lk) => {
        const isOutgoing = lk.from_id === currentEntityId;
        const targetType = isOutgoing ? lk.to_type : lk.from_type;
        const targetId = isOutgoing ? lk.to_id : lk.from_id;
        return (
          <div
            key={lk.link_id}
            className="rounded-lg border border-slate-200 bg-white p-3 flex items-start justify-between gap-2"
          >
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 flex-wrap">
                <Network className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                <span
                  className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${relationBadgeClasses(
                    lk.relation_type
                  )}`}
                >
                  {lk.relation_type}
                </span>
                <span className="text-[11px] font-medium text-slate-700">
                  {targetType}
                </span>
              </div>
              <p className="text-[11px] font-mono text-slate-400 mt-1 truncate">
                {targetId}
              </p>
            </div>
            <span className="text-[11px] font-medium text-slate-500 shrink-0">
              {Math.round(lk.confidence_score * 100)}%
            </span>
          </div>
        );
      })}
    </div>
  );
}
