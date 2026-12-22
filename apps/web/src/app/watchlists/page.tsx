"use client";

import { useEffect, useState } from "react";
import {
  Bell,
  Check,
  FileText,
  FolderKanban,
  Plus,
  Radar,
  RefreshCw,
  Trash2,
} from "lucide-react";
import {
  createWatchlist,
  deleteWatchlist,
  evaluateWatchlist,
  fetchWatchlistAlerts,
  fetchWatchlists,
  markAlertRead,
} from "@/lib/api";
import type {
  WatchlistAlertOut,
  WatchlistFilterQuery,
  WatchlistOut,
} from "@/lib/types";
import { formatDateTime } from "@/lib/format";
import { TenderDetailDrawer } from "@/components/TenderDetailDrawer";
import { ProjectDetailDrawer } from "@/components/ProjectDetailDrawer";
import { SignalDetailDrawer } from "@/components/SignalDetailDrawer";

type EntityScope = "ALL" | "TENDER" | "PROJECT" | "SCRAPED_SIGNAL";

export default function WatchlistsPage() {
  const [watchlists, setWatchlists] = useState<WatchlistOut[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [alerts, setAlerts] = useState<WatchlistAlertOut[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);

  const [loading, setLoading] = useState(true);
  const [alertsLoading, setAlertsLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Create form state
  const [name, setName] = useState("");
  const [entityType, setEntityType] = useState<EntityScope>("ALL");
  const [keywords, setKeywords] = useState("");
  const [stateInput, setStateInput] = useState("");
  const [sectorInput, setSectorInput] = useState("");
  const [minCrInput, setMinCrInput] = useState("");
  const [creating, setCreating] = useState(false);

  const [selectedTenderId, setSelectedTenderId] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [selectedSignalId, setSelectedSignalId] = useState<string | null>(null);

  const notifyNavbar = () => {
    window.dispatchEvent(new Event("govconnect:alerts-updated"));
  };

  async function loadWatchlists(preferId?: string) {
    setLoading(true);
    setError(null);
    try {
      const list = await fetchWatchlists();
      setWatchlists(list);
      const nextId =
        preferId && list.some((w) => w.watchlist_id === preferId)
          ? preferId
          : selectedId && list.some((w) => w.watchlist_id === selectedId)
            ? selectedId
            : list[0]?.watchlist_id || null;
      setSelectedId(nextId);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load watchlists");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadWatchlists();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setAlerts([]);
      return;
    }
    let active = true;
    setAlertsLoading(true);
    fetchWatchlistAlerts(selectedId, unreadOnly)
      .then((res) => {
        if (active) setAlerts(res);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load alerts");
      })
      .finally(() => {
        if (active) setAlertsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId, unreadOnly]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (name.trim().length < 2) {
      setError("Please enter a watchlist name.");
      return;
    }
    setCreating(true);
    setError(null);
    try {
      const filterQuery: WatchlistFilterQuery = {
        entity_type: entityType as WatchlistFilterQuery["entity_type"],
      };
      if (keywords.trim()) filterQuery.q = keywords.trim();
      if (stateInput.trim()) filterQuery.state = stateInput.trim();
      if (sectorInput.trim()) filterQuery.sector = sectorInput.trim();
      if (minCrInput.trim() && Number(minCrInput) > 0) {
        filterQuery.min_value_inr = Math.round(Number(minCrInput) * 1e7);
      }

      const created = await createWatchlist({
        name: name.trim(),
        filter_query_json: filterQuery,
        alert_channel: "IN_APP",
      });
      setName("");
      setKeywords("");
      setStateInput("");
      setSectorInput("");
      setMinCrInput("");
      await loadWatchlists(created.watchlist_id);
      const freshAlerts = await fetchWatchlistAlerts(created.watchlist_id, unreadOnly);
      setAlerts(freshAlerts);
      notifyNavbar();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create watchlist");
    } finally {
      setCreating(false);
    }
  }

  async function handleEvaluate(id: string) {
    setBusyId(id);
    setError(null);
    try {
      await evaluateWatchlist(id);
      await loadWatchlists(id);
      if (selectedId === id) {
        const freshAlerts = await fetchWatchlistAlerts(id, unreadOnly);
        setAlerts(freshAlerts);
      }
      notifyNavbar();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Evaluation failed");
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(id: string) {
    setBusyId(id);
    setError(null);
    try {
      await deleteWatchlist(id);
      await loadWatchlists();
      notifyNavbar();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusyId(null);
    }
  }

  async function handleMarkRead(alert: WatchlistAlertOut) {
    if (alert.is_read) return;
    try {
      const updated = await markAlertRead(alert.alert_id);
      setAlerts((prev) =>
        prev.map((a) => (a.alert_id === updated.alert_id ? updated : a))
      );
      setWatchlists((prev) =>
        prev.map((w) =>
          w.watchlist_id === alert.watchlist_id
            ? { ...w, unread_alerts: Math.max(0, w.unread_alerts - 1) }
            : w
        )
      );
      notifyNavbar();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to mark alert read");
    }
  }

  const activeWatchlist = watchlists.find((w) => w.watchlist_id === selectedId) || null;

  return (
    <div className="space-y-6">
      <div>
        <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 text-xs font-semibold ring-1 ring-indigo-200 mb-2">
          <Bell className="h-3.5 w-3.5" />
          Smart Watchlists &amp; Auto-Alerts (Tenders · Projects · Wave 7 Live Signals)
        </div>
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">
          Automated Public-Data Monitoring
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Save multi-facet filters on Indian states, sectors, keywords, and minimum budget thresholds to receive deduplicated alerts whenever matching tenders, projects, or live Wave 7 scraped signals (PIB, CAG, PRS, RBI, GeM) arrive.
        </p>
      </div>

      {error && (
        <div className="rounded-xl bg-rose-50 border border-rose-200 px-4 py-3 text-xs text-rose-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left Column: Create Form + Saved Watchlists */}
        <div className="xl:col-span-5 space-y-6">
          <form
            onSubmit={handleCreate}
            className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
          >
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Plus className="h-4 w-4 text-indigo-600" />
              Create Smart Watchlist
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="sm:col-span-2">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">
                  Watchlist Name *
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. CAG Audit Red-Flags or UP Infrastructure > ₹500 Cr"
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-600 mb-1">
                  Entity Scope
                </label>
                <select
                  value={entityType}
                  onChange={(e) => setEntityType(e.target.value as EntityScope)}
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                >
                  <option value="ALL">All (Tenders, Projects &amp; Live Signals)</option>
                  <option value="SCRAPED_SIGNAL">Live Scraped Signals Only</option>
                  <option value="TENDER">Tenders Only</option>
                  <option value="PROJECT">Projects Only</option>
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-600 mb-1">
                  State / UT
                </label>
                <input
                  type="text"
                  value={stateInput}
                  onChange={(e) => setStateInput(e.target.value)}
                  placeholder="e.g. Uttar Pradesh, Assam, Tamil Nadu"
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-600 mb-1">
                  Keywords
                </label>
                <input
                  type="text"
                  value={keywords}
                  onChange={(e) => setKeywords(e.target.value)}
                  placeholder="e.g. cabinet, audit, railway, solar"
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-600 mb-1">
                  Min Budget (₹ Crore)
                </label>
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={minCrInput}
                  onChange={(e) => setMinCrInput(e.target.value)}
                  placeholder="e.g. 100"
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
              </div>

              <div className="sm:col-span-2">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">
                  Sector / Ministry / Tag (optional)
                </label>
                <input
                  type="text"
                  value={sectorInput}
                  onChange={(e) => setSectorInput(e.target.value)}
                  placeholder="e.g. Water, Railways, Health, AUDIT_RED_FLAG"
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={creating}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50 transition-colors"
            >
              <Bell className="h-3.5 w-3.5" />
              {creating ? "Creating & Scanning Live DB..." : "Create Watchlist & Run Immediate Scan"}
            </button>
          </form>

          {/* Saved Watchlists */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <h2 className="text-sm font-bold text-slate-900">
              Saved Watchlists ({watchlists.length})
            </h2>

            {loading ? (
              <p className="text-xs text-slate-500 animate-pulse">Loading watchlists...</p>
            ) : watchlists.length === 0 ? (
              <p className="text-xs text-slate-500 py-4 text-center">
                No watchlists yet. Create your first rule above to scan live tenders, projects, and scraped signals.
              </p>
            ) : (
              <div className="space-y-2.5">
                {watchlists.map((wl) => {
                  const isSelected = wl.watchlist_id === selectedId;
                  const fq = wl.filter_query_json || {};
                  return (
                    <div
                      key={wl.watchlist_id}
                      onClick={() => setSelectedId(wl.watchlist_id)}
                      className={`rounded-xl border p-3.5 cursor-pointer transition-all ${
                        isSelected
                          ? "border-indigo-400 bg-indigo-50/50 shadow-sm"
                          : "border-slate-200 bg-white hover:border-slate-300"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h3 className="text-sm font-semibold text-slate-900 truncate">
                            {wl.name}
                          </h3>
                          <div className="flex flex-wrap gap-1.5 mt-1.5">
                            {fq.entity_type && (
                              <span className="px-2 py-0.5 rounded bg-slate-100 text-[10px] font-semibold text-slate-600">
                                {fq.entity_type}
                              </span>
                            )}
                            {fq.state && (
                              <span className="px-2 py-0.5 rounded bg-emerald-50 text-[10px] font-semibold text-emerald-700">
                                {fq.state}
                              </span>
                            )}
                            {fq.q && (
                              <span className="px-2 py-0.5 rounded bg-indigo-50 text-[10px] font-semibold text-indigo-700">
                                &ldquo;{fq.q}&rdquo;
                              </span>
                            )}
                            {fq.sector && (
                              <span className="px-2 py-0.5 rounded bg-amber-50 text-[10px] font-semibold text-amber-800">
                                {fq.sector}
                              </span>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-1 shrink-0">
                          {wl.unread_alerts > 0 && (
                            <span className="px-2 py-0.5 rounded-full bg-rose-600 text-white text-[10px] font-bold">
                              {wl.unread_alerts} new
                            </span>
                          )}
                          <button
                            type="button"
                            title="Re-scan database"
                            disabled={busyId === wl.watchlist_id}
                            onClick={(e) => {
                              e.stopPropagation();
                              void handleEvaluate(wl.watchlist_id);
                            }}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-indigo-600 hover:bg-white"
                          >
                            <RefreshCw
                              className={`h-3.5 w-3.5 ${
                                busyId === wl.watchlist_id ? "animate-spin" : ""
                              }`}
                            />
                          </button>
                          <button
                            type="button"
                            title="Delete watchlist"
                            disabled={busyId === wl.watchlist_id}
                            onClick={(e) => {
                              e.stopPropagation();
                              void handleDelete(wl.watchlist_id);
                            }}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-white"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>

                      <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400">
                        <span>{wl.total_alerts} total matches</span>
                        <span>Last scan: {formatDateTime(wl.last_notified_at)}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Right Column: Live Alerts Feed */}
        <div className="xl:col-span-7 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-base font-bold text-slate-900">
                {activeWatchlist ? activeWatchlist.name : "Matched Alerts Feed"}
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                {activeWatchlist
                  ? `${alerts.length} alerts shown · Click any alert to inspect full provenance, entity graph, or diffs`
                  : "Select or create a watchlist on the left to inspect matched tenders, projects, and live scraped signals."}
              </p>
            </div>

            {activeWatchlist && (
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600 cursor-pointer">
                <input
                  type="checkbox"
                  checked={unreadOnly}
                  onChange={(e) => setUnreadOnly(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                Unread only
              </label>
            )}
          </div>

          {alertsLoading ? (
            <p className="text-sm text-slate-500 animate-pulse py-8 text-center">
              Loading matched alerts...
            </p>
          ) : !activeWatchlist ? (
            <div className="py-12 text-center text-sm text-slate-400">
              Create a watchlist to start tracking live public procurement, capital projects, and Wave 7 civic signals.
            </div>
          ) : alerts.length === 0 ? (
            <div className="py-12 text-center text-sm text-slate-400">
              No {unreadOnly ? "unread " : ""}alerts match this watchlist yet.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {alerts.map((alert) => {
                const isSignal = alert.entity_type === "SCRAPED_SIGNAL";
                return (
                  <div
                    key={alert.alert_id}
                    onClick={() => {
                      if (alert.entity_type === "TENDER") setSelectedTenderId(alert.entity_id);
                      if (alert.entity_type === "PROJECT") setSelectedProjectId(alert.entity_id);
                      if (isSignal) setSelectedSignalId(alert.entity_id);
                      void handleMarkRead(alert);
                    }}
                    className={`py-3.5 px-3 -mx-3 rounded-xl flex items-start justify-between gap-4 cursor-pointer transition-colors ${
                      alert.is_read ? "hover:bg-slate-50" : "bg-indigo-50/40 hover:bg-indigo-50/70"
                    }`}
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        {!alert.is_read && (
                          <span className="h-2 w-2 rounded-full bg-rose-600 shrink-0" />
                        )}
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white border border-slate-200 text-[10px] font-bold text-slate-700">
                          {alert.entity_type === "TENDER" ? (
                            <FileText className="h-3 w-3 text-indigo-600" />
                          ) : isSignal ? (
                            <Radar className="h-3 w-3 text-violet-600" />
                          ) : (
                            <FolderKanban className="h-3 w-3 text-emerald-600" />
                          )}
                          {isSignal ? "LIVE SIGNAL" : alert.entity_type}
                        </span>
                        <span className="text-[11px] font-medium text-indigo-700">
                          {alert.match_reason}
                        </span>
                      </div>
                      <p className="text-sm font-semibold text-slate-900 leading-snug">
                        {alert.entity_title}
                      </p>
                      <p className="text-[11px] text-slate-400">
                        Detected: {formatDateTime(alert.created_at)}
                      </p>
                    </div>

                    {!alert.is_read && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleMarkRead(alert);
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-white text-[11px] font-medium text-slate-600 hover:text-indigo-700 hover:border-indigo-300 shrink-0"
                      >
                        <Check className="h-3 w-3" />
                        Mark Read
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <TenderDetailDrawer tenderId={selectedTenderId} onClose={() => setSelectedTenderId(null)} />
      <ProjectDetailDrawer projectId={selectedProjectId} onClose={() => setSelectedProjectId(null)} />
      <SignalDetailDrawer signalId={selectedSignalId} onClose={() => setSelectedSignalId(null)} />
    </div>
  );
}
