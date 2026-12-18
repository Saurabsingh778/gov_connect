"use client";

import { useState } from "react";
import { CheckCircle2, Flag } from "lucide-react";
import { createIssueReport } from "@/lib/api";
import type { IssueCategory } from "@/lib/types";

interface IssueReportPanelProps {
  entityType: "TENDER" | "PROJECT" | "OFFICIAL" | "DEPARTMENT";
  entityId: string;
}

const CATEGORIES: { value: IssueCategory; label: string }[] = [
  { value: "OCR_ERROR", label: "OCR / Parsing Error" },
  { value: "WRONG_STATE", label: "Incorrect State / Geo Mapping" },
  { value: "WRONG_VALUE", label: "Incorrect Budget / Amount" },
  { value: "DUPLICATE", label: "Duplicate Record" },
  { value: "STALE_DATA", label: "Outdated Status / Stale Record" },
  { value: "PII_CONCERN", label: "DPDP / Personal PII Concern" },
  { value: "OTHER", label: "Other Data Quality Issue" },
];

export function IssueReportPanel({ entityType, entityId }: IssueReportPanelProps) {
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState<IssueCategory>("OCR_ERROR");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (description.trim().length < 5) {
      setError("Please provide at least 5 characters describing the issue.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await createIssueReport({
        entity_type: entityType,
        entity_id: entityId,
        issue_category: category,
        description: description.trim(),
      });
      setSubmitted(true);
      setDescription("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to submit issue report");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
          <Flag className="h-3.5 w-3.5 text-amber-600" />
          Human-in-the-Loop Data Verification
        </div>
        {!open && !submitted && (
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="text-xs font-medium text-indigo-600 hover:text-indigo-800"
          >
            Flag an Issue
          </button>
        )}
      </div>

      {submitted && (
        <div className="mt-2.5 flex items-center gap-2 rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-800">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
          Issue logged to the review queue. Thank you for helping keep public data accurate.
        </div>
      )}

      {open && !submitted && (
        <form onSubmit={handleSubmit} className="mt-3 space-y-3">
          <div>
            <label className="block text-[11px] font-medium text-slate-600 mb-1">
              Issue Category
            </label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value as IssueCategory)}
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
            >
              {CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-medium text-slate-600 mb-1">
              Details
            </label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the incorrect field, expected value, or source discrepancy..."
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
            />
          </div>
          {error && <p className="text-xs text-rose-600">{error}</p>}
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="px-3 py-1.5 rounded-lg text-xs font-medium text-slate-600 hover:bg-slate-100"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-3 py-1.5 rounded-lg bg-indigo-600 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {submitting ? "Submitting..." : "Submit Report"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
