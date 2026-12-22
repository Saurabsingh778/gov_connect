"use client";

import React from "react";
import { CheckCircle2, FlaskConical, Info } from "lucide-react";

export type DataProvenance = "OFFICIAL" | "ESTIMATE" | "SAMPLE";

interface ProvenanceBadgeProps {
  provenance?: DataProvenance | string | null;
  size?: "xs" | "sm";
  className?: string;
}

const PROVENANCE_CONFIG: Record<
  DataProvenance,
  { label: string; title: string; classes: string; Icon: typeof CheckCircle2 }
> = {
  OFFICIAL: {
    label: "Official",
    title: "Live or verified record from an official government portal or feed",
    classes: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    Icon: CheckCircle2,
  },
  ESTIMATE: {
    label: "Estimate",
    title: "Curated/modeled figures compiled from Union Budget, Finance Commission, or DoE PRU publications",
    classes: "bg-amber-50 text-amber-800 ring-amber-200",
    Icon: Info,
  },
  SAMPLE: {
    label: "Sample",
    title: "Development/offline sample record — excluded from production environments",
    classes: "bg-rose-50 text-rose-700 ring-rose-200",
    Icon: FlaskConical,
  },
};

export function ProvenanceBadge({
  provenance,
  size = "xs",
  className = "",
}: ProvenanceBadgeProps) {
  const normalized = (provenance || "OFFICIAL").toString().trim().toUpperCase();
  const key: DataProvenance =
    normalized === "ESTIMATE" || normalized === "SAMPLE" ? normalized : "OFFICIAL";
  const cfg = PROVENANCE_CONFIG[key];
  const Icon = cfg.Icon;
  const sizeClasses =
    size === "sm"
      ? "px-2 py-0.5 text-[11px] gap-1"
      : "px-1.5 py-0.5 text-[10px] gap-1";

  return (
    <span
      title={cfg.title}
      className={`inline-flex items-center rounded-full font-semibold ring-1 ring-inset whitespace-nowrap ${cfg.classes} ${sizeClasses} ${className}`}
    >
      <Icon className={size === "sm" ? "h-3 w-3 shrink-0" : "h-2.5 w-2.5 shrink-0"} />
      {cfg.label}
    </span>
  );
}
