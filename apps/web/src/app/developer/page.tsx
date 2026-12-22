"use client";

import { useEffect, useState } from "react";
import {
  Check,
  Code2,
  Copy,
  Download,
  KeyRound,
  Plug,
  Plus,
  Terminal,
  Trash2,
} from "lucide-react";
import { useLanguage } from "@/components/LanguageProvider";
import { getApiAuthHeaders, getStoredApiKey, saveStoredApiKey } from "@/components/apiAuth";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface ApiKeyItem {
  key_id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  rate_limit_per_minute: number;
  owner_email?: string | null;
  is_active: boolean;
  created_at?: string | null;
}

interface ConnectorPlugin {
  source_code: string;
  portal_name: string;
  base_url: string;
  tier: string;
  entity_kind: string;
  states_covered: string[];
  supports_corrigenda: boolean;
  version: string;
  description: string;
}

const ALL_SCOPES = [
  "read:tenders",
  "read:projects",
  "read:directory",
  "read:exports",
  "read:intelligence",
  "write:watchlists",
  "write:scrapers",
  "write:webhooks",
  "admin:keys",
];

export default function DeveloperPage() {
  const { t } = useLanguage();

  // Open Export Builder state
  const [dataset, setDataset] = useState<"tenders" | "projects" | "directory">("tenders");
  const [exportFormat, setExportFormat] = useState<"csv" | "geojson" | "json">("csv");
  const [stateFilter, setStateFilter] = useState("");
  const [exportLimit, setExportLimit] = useState("500");

  // API Keys state
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [keyName, setKeyName] = useState("");
  const [ownerEmail, setOwnerEmail] = useState("");
  const [selectedScopes, setSelectedScopes] = useState<string[]>([
    "read:tenders",
    "read:projects",
    "read:directory",
    "read:exports",
  ]);
  const [newlyCreatedKey, setNewlyCreatedKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);
  const [creatingKey, setCreatingKey] = useState(false);
  const [adminKeyInput, setAdminKeyInput] = useState("");
  const [authSavedToast, setAuthSavedToast] = useState(false);

  // Connector SDK Catalog state
  const [connectors, setConnectors] = useState<ConnectorPlugin[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadDeveloperData() {
    setLoading(true);
    setError(null);
    try {
      const [keysRes, connRes] = await Promise.all([
        fetch(`${API_BASE}/developer/keys`, { headers: getApiAuthHeaders() }),
        fetch(`${API_BASE}/developer/connectors`),
      ]);
      if (keysRes.ok) {
        setKeys(await keysRes.json());
      }
      if (connRes.ok) {
        setConnectors(await connRes.json());
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load developer portal data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setAdminKeyInput(getStoredApiKey());
    void loadDeveloperData();
  }, []);

  function buildExportUrl(): string {
    const effectiveFormat = dataset === "directory" && exportFormat === "geojson" ? "json" : exportFormat;
    const params = new URLSearchParams({
      format: effectiveFormat,
      limit: exportLimit || "500",
    });
    if (stateFilter.trim()) {
      if (dataset === "directory") {
        params.set("jurisdiction", stateFilter.trim());
      } else {
        params.set("state", stateFilter.trim());
      }
    }
    return `${API_BASE}/exports/${dataset}?${params.toString()}`;
  }

  function toggleScope(scope: string) {
    setSelectedScopes((prev) =>
      prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope]
    );
  }

  async function handleCreateKey(e: React.FormEvent) {
    e.preventDefault();
    if (keyName.trim().length < 2) {
      setError("Please enter a descriptive API key name (at least 2 characters).");
      return;
    }
    setCreatingKey(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/developer/keys`, {
        method: "POST",
        headers: getApiAuthHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({
          name: keyName.trim(),
          owner_email: ownerEmail.trim() || null,
          scopes: selectedScopes.length > 0 ? selectedScopes : ["read:tenders", "read:exports"],
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed with HTTP ${res.status}`);
      }
      const created = await res.json();
      setNewlyCreatedKey(created.api_key);
      setKeyName("");
      setOwnerEmail("");
      await loadDeveloperData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create API key");
    } finally {
      setCreatingKey(false);
    }
  }

  async function handleRevokeKey(keyId: string) {
    try {
      const res = await fetch(`${API_BASE}/developer/keys/${keyId}`, { method: "DELETE", headers: getApiAuthHeaders() });
      if (res.ok) {
        setKeys((prev) => prev.filter((k) => k.key_id !== keyId));
      }
    } catch {
      setError("Failed to revoke API key");
    }
  }

  async function copyKeyToClipboard() {
    if (!newlyCreatedKey) return;
    await navigator.clipboard.writeText(newlyCreatedKey);
    setCopiedKey(true);
    setTimeout(() => setCopiedKey(false), 2000);
  }

  const exportUrl = buildExportUrl();

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2.5">
            <Code2 className="h-6 w-6 text-indigo-600" />
            {t("devTitle")}
          </h1>
          <p className="text-sm text-slate-600 mt-1">{t("devSubtitle")}</p>
        </div>
        <a
          href={`${API_BASE.replace(/\/api\/v1$/, "")}/docs`}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 transition-colors self-start"
        >
          <Terminal className="h-4 w-4" />
          OpenAPI Swagger Docs
        </a>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">
          {error}
        </div>
      )}

      {/* Row 1: Open Data Bulk Exports & Scoped API Keys */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Bulk Export Builder */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <Download className="h-4 w-4 text-indigo-600" />
              {t("devExportHeading")}
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">{t("devExportDesc")}</p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Dataset</label>
              <select
                value={dataset}
                onChange={(e) => setDataset(e.target.value as "tenders" | "projects" | "directory")}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
              >
                <option value="tenders">Public Tenders</option>
                <option value="projects">Public Investment Projects</option>
                <option value="directory">Official Directory (DPDP-Safe)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Format</label>
              <select
                value={dataset === "directory" && exportFormat === "geojson" ? "json" : exportFormat}
                onChange={(e) => setExportFormat(e.target.value as "csv" | "geojson" | "json")}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
              >
                <option value="csv">CSV (RFC 4180)</option>
                <option value="json">JSON</option>
                {dataset !== "directory" && <option value="geojson">GeoJSON (RFC 7946)</option>}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                {dataset === "directory" ? "Jurisdiction Filter (optional)" : "State Filter (optional)"}
              </label>
              <input
                type="text"
                value={stateFilter}
                onChange={(e) => setStateFilter(e.target.value)}
                placeholder="e.g. Assam, Karnataka, Maharashtra"
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Max Rows</label>
              <input
                type="number"
                min={1}
                max={5000}
                value={exportLimit}
                onChange={(e) => setExportLimit(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div className="rounded-lg bg-slate-900 px-3.5 py-2.5 text-xs font-mono text-emerald-300 overflow-x-auto">
            GET {exportUrl}
          </div>

          <a
            href={exportUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 transition-colors"
          >
            <Download className="h-4 w-4" />
            {t("devDownloadBtn")}
          </a>
        </section>

        {/* Scoped API Key Manager */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-indigo-600" />
              {t("devKeysHeading")}
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">{t("devKeysDesc")}</p>
          </div>

          {/* Active API / Admin Key Bar */}
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <label className="text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                Active API / Admin Key (sent as X-API-Key for key &amp; scraper actions)
              </label>
              {authSavedToast && (
                <span className="text-[11px] font-semibold text-emerald-700">Saved</span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <input
                type="password"
                value={adminKeyInput}
                onChange={(e) => setAdminKeyInput(e.target.value)}
                placeholder="Paste ADMIN_API_KEY or gc_live_... key"
                className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-mono text-slate-800 focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => {
                  saveStoredApiKey(adminKeyInput);
                  setAuthSavedToast(true);
                  setTimeout(() => setAuthSavedToast(false), 2000);
                  void loadDeveloperData();
                }}
                className="px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800"
              >
                Use Key
              </button>
            </div>
          </div>

          {newlyCreatedKey && (
            <div className="rounded-xl border border-emerald-300 bg-emerald-50 p-3.5 space-y-2">
              <p className="text-xs font-semibold text-emerald-900">
                Save this API key now — it will not be shown again:
              </p>
              <div className="flex items-center gap-2">
                <code className="flex-1 rounded bg-white px-2.5 py-1.5 text-xs font-mono text-slate-900 border border-emerald-200 overflow-x-auto">
                  {newlyCreatedKey}
                </code>
                <button
                  type="button"
                  onClick={copyKeyToClipboard}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
                >
                  {copiedKey ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedKey ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          )}

          <form onSubmit={handleCreateKey} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input
                type="text"
                value={keyName}
                onChange={(e) => setKeyName(e.target.value)}
                placeholder="Key name (e.g. Civic Research Notebook)"
                className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
              />
              <input
                type="email"
                value={ownerEmail}
                onChange={(e) => setOwnerEmail(e.target.value)}
                placeholder="Contact email (optional)"
                className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
              />
            </div>

            <div className="flex flex-wrap gap-1.5">
              {ALL_SCOPES.map((scope) => {
                const active = selectedScopes.includes(scope);
                return (
                  <button
                    key={scope}
                    type="button"
                    onClick={() => toggleScope(scope)}
                    className={`px-2.5 py-1 rounded-full text-xs font-medium transition-colors ${
                      active
                        ? "bg-indigo-100 text-indigo-800 ring-1 ring-indigo-300"
                        : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                    }`}
                  >
                    {scope}
                  </button>
                );
              })}
            </div>

            <button
              type="submit"
              disabled={creatingKey}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 disabled:opacity-50"
            >
              <Plus className="h-4 w-4" />
              {creatingKey ? "Generating..." : t("devCreateKeyBtn")}
            </button>
          </form>

          {keys.length > 0 && (
            <div className="divide-y divide-slate-100 border-t border-slate-100 pt-2">
              {keys.map((k) => (
                <div key={k.key_id} className="py-2.5 flex items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-medium text-slate-900">
                      {k.name}{" "}
                      <code className="ml-1 text-xs font-mono text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded">
                        {k.key_prefix}...
                      </code>
                    </p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {k.rate_limit_per_minute} req/min · {k.scopes.join(", ")}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRevokeKey(k.key_id)}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                    title="Revoke API key"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Row 2: Connector SDK Catalog */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
            <Plug className="h-4 w-4 text-indigo-600" />
            {t("devSdkHeading")}
          </h2>
          <span className="text-xs font-medium text-slate-500">
            {loading ? "Loading..." : `${connectors.length} registered adapters`}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {connectors.map((c) => (
            <div
              key={c.source_code}
              className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-2"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">{c.portal_name}</h3>
                  <code className="text-[11px] text-indigo-700 font-mono">{c.source_code}</code>
                </div>
                <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200">
                  {c.entity_kind}
                </span>
              </div>
              <p className="text-xs text-slate-600">{c.description}</p>
              <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] text-slate-500">
                <span className="px-2 py-0.5 rounded bg-white border border-slate-200">{c.tier}</span>
                <span className="px-2 py-0.5 rounded bg-white border border-slate-200">v{c.version}</span>
                {c.supports_corrigenda && (
                  <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                    Corrigenda Diffs
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Row 3: Quickstart Snippets */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
          <Terminal className="h-4 w-4 text-indigo-600" />
          {t("devQuickstartHeading")}
        </h2>
        <pre className="rounded-xl bg-slate-900 text-slate-100 p-4 text-xs font-mono overflow-x-auto leading-relaxed">
{`# Fetch Karnataka & Assam tenders as GeoJSON using your Developer API key
curl -H "X-API-Key: gc_live_YOUR_KEY_HERE" \\
  "${API_BASE}/exports/tenders?format=geojson&limit=200" -o tenders.geojson

# Trigger an HMAC-SHA256 signed webhook digest for a watchlist (dry run)
curl -X POST "${API_BASE}/watchlists/<WATCHLIST_ID>/dispatch-webhook" \\
  -H "Content-Type: application/json" \\
  -d '{"target_url": "https://example.org/webhooks/govconnect", "dry_run": true}'`}
        </pre>
      </section>
    </div>
  );
}
