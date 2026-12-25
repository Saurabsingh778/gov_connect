"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  Bell,
  Building2,
  Code2,
  FileText,
  FolderKanban,
  IndianRupee,
  Map as MapIcon,
  MapPin,
  Radar,
  Search,
  ShieldAlert,
  Sparkles,
  Trees,
  Users,
  X,
} from "lucide-react";

interface PaletteModule {
  href: string;
  title: string;
  description: string;
  category: string;
  keywords: string;
  icon: React.ComponentType<{ className?: string }>;
}

const MODULES: PaletteModule[] = [
  {
    href: "/",
    title: "Home Dashboard",
    description: "Interactive India map, breaking civic pulse & national overview",
    category: "Overview",
    keywords: "home dashboard map india summary overview",
    icon: MapIcon,
  },
  {
    href: "/money-flow",
    title: "Money Flow & Union Budget",
    description: "10-year Union Budget, live CGA monthly actuals & RBI SDL/G-Sec yields",
    category: "Budgets & Projects",
    keywords: "budget money flow finance tax cga rbi sdl gsec debt devolution spending",
    icon: IndianRupee,
  },
  {
    href: "/projects",
    title: "Public Investment Projects",
    description: "Sanctioned capital expenditure, highways, railways & infrastructure",
    category: "Budgets & Projects",
    keywords: "projects capex infrastructure highway metro world bank investment",
    icon: FolderKanban,
  },
  {
    href: "/workforce",
    title: "Public Workforce & Pay",
    description: "Sanctioned vs. vacant government posts, Parliament Q&A & pay outflows",
    category: "Budgets & Projects",
    keywords: "workforce jobs vacancies employees salary pension parliament qa dopt",
    icon: Users,
  },
  {
    href: "/tenders",
    title: "Government Tenders",
    description: "Active public tenders, corrigendum diffs & verified provenance",
    category: "Tenders & Works",
    keywords: "tenders bids procurement cppp gem corrigendum notice",
    icon: FileText,
  },
  {
    href: "/contractors",
    title: "Contractors & Debarment Watchlists",
    description: "Award winners, market concentration (HHI), risk scores & GeM suspensions",
    category: "Tenders & Works",
    keywords: "contractors vendors awards debarment blacklist fraud risk gem aoc",
    icon: ShieldAlert,
  },
  {
    href: "/clearances",
    title: "Environmental Clearances & Land",
    description: "MoEFCC EC/FC approvals, NHAI land gazettes & eGramSwaraj district works",
    category: "Tenders & Works",
    keywords: "clearances parivesh environment forest land nhai gazette district egramswaraj",
    icon: Trees,
  },
  {
    href: "/intelligence",
    title: "Ask AI & Semantic Search",
    description: "Citation-enforced Q&A and hybrid search across all 16 public-data domains",
    category: "Live & AI",
    keywords: "ai qa ask search semantic rag question answer citations",
    icon: Sparkles,
  },
  {
    href: "/scrapers",
    title: "Live Signals & Proof Vault",
    description: "15 official government portals, HI/EN translation & archived proof PDFs",
    category: "Live & AI",
    keywords: "scrapers live signals proofs pdf vault pib cag rbi prs sansad",
    icon: Radar,
  },
  {
    href: "/watchlists",
    title: "Watchlists & Red-Flag Alerts",
    description: "Custom rules to monitor states, contractors, tenders & audit red-flags",
    category: "Live & AI",
    keywords: "watchlists alerts notifications monitor track red flags",
    icon: Bell,
  },
  {
    href: "/directory",
    title: "Official Directory",
    description: "Ministries, departments, LGD hierarchy & DPDP-safe nodal officers",
    category: "Platform",
    keywords: "directory ministries departments officials igod lgd contacts",
    icon: Building2,
  },
  {
    href: "/developer",
    title: "Developer API & Open Exports",
    description: "Bulk CSV/GeoJSON/JSON downloads, scoped API keys & Connector SDK",
    category: "Platform",
    keywords: "developer api export csv json geojson sdk webhooks keys",
    icon: Code2,
  },
  {
    href: "/system",
    title: "System Health & Provenance",
    description: "Live portal health, table counts & data provenance audit",
    category: "Platform",
    keywords: "system health status uptime database provenance portals",
    icon: Activity,
  },
];

const INDIAN_STATES = [
  "Andhra Pradesh",
  "Arunachal Pradesh",
  "Assam",
  "Bihar",
  "Chhattisgarh",
  "Delhi",
  "Goa",
  "Gujarat",
  "Haryana",
  "Himachal Pradesh",
  "Jammu and Kashmir",
  "Jharkhand",
  "Karnataka",
  "Kerala",
  "Ladakh",
  "Madhya Pradesh",
  "Maharashtra",
  "Manipur",
  "Meghalaya",
  "Mizoram",
  "Nagaland",
  "Odisha",
  "Puducherry",
  "Punjab",
  "Rajasthan",
  "Sikkim",
  "Tamil Nadu",
  "Telangana",
  "Tripura",
  "Uttar Pradesh",
  "Uttarakhand",
  "West Bengal",
  "Chandigarh",
  "Andaman and Nicobar Islands",
  "Dadra and Nagar Haveli and Daman and Diu",
  "Lakshadweep",
];

export function openCommandPalette() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("govconnect:open-command-palette"));
  }
}

export function CommandPalette() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    const onCustomOpen = () => setOpen(true);

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("govconnect:open-command-palette", onCustomOpen);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("govconnect:open-command-palette", onCustomOpen);
    };
  }, []);

  useEffect(() => {
    if (open) {
      setQuery("");
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matchedModules = MODULES.filter((m) => {
      if (!q) return true;
      return (
        m.title.toLowerCase().includes(q) ||
        m.description.toLowerCase().includes(q) ||
        m.category.toLowerCase().includes(q) ||
        m.keywords.includes(q)
      );
    }).map((m) => ({
      type: "module" as const,
      id: m.href,
      href: m.href,
      title: m.title,
      subtitle: m.description,
      badge: m.category,
      icon: m.icon,
    }));

    const matchedStates = q
      ? INDIAN_STATES.filter((s) => s.toLowerCase().includes(q))
          .slice(0, 6)
          .map((s) => ({
            type: "state" as const,
            id: `state:${s}`,
            href: `/states/${encodeURIComponent(s)}`,
            title: s,
            subtitle: "Open State & District Intelligence, Devolution, SDL Yields & Signals",
            badge: "State / UT",
            icon: MapPin,
          }))
      : [];

    return [...matchedModules, ...matchedStates];
  }, [query]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  const handleSelect = (href: string) => {
    setOpen(false);
    router.push(href);
  };

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[10vh] px-4 bg-slate-900/45 backdrop-blur-sm"
      onClick={() => setOpen(false)}
    >
      <div
        className="w-full max-w-2xl rounded-2xl bg-white shadow-2xl border border-slate-200/90 overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-4 py-3.5 border-b border-slate-100">
          <Search className="h-4 w-4 text-indigo-500 shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") {
                e.preventDefault();
                setSelectedIndex((prev) => (results.length ? (prev + 1) % results.length : 0));
              } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setSelectedIndex((prev) =>
                  results.length ? (prev - 1 + results.length) % results.length : 0
                );
              } else if (e.key === "Enter" && results[selectedIndex]) {
                e.preventDefault();
                handleSelect(results[selectedIndex].href);
              }
            }}
            placeholder="Search any module, topic, or Indian state (e.g. Budget, Uttar Pradesh, PDFs)..."
            className="w-full text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none bg-transparent"
          />
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
            aria-label="Close search"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[60vh] overflow-y-auto p-2">
          {results.length === 0 ? (
            <div className="py-10 text-center space-y-2">
              <p className="text-sm font-medium text-slate-700">No matching module or state</p>
              <p className="text-xs text-slate-500">
                Try searching in{" "}
                <button
                  type="button"
                  onClick={() => handleSelect("/intelligence")}
                  className="text-indigo-600 font-semibold hover:underline"
                >
                  Ask AI &amp; Semantic Search
                </button>{" "}
                for full-text document answers.
              </p>
            </div>
          ) : (
            <div className="space-y-0.5">
              {results.map((item, idx) => {
                const Icon = item.icon;
                const active = idx === selectedIndex;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onMouseEnter={() => setSelectedIndex(idx)}
                    onClick={() => handleSelect(item.href)}
                    className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl text-left transition-colors ${
                      active ? "bg-indigo-50/90 text-indigo-950" : "hover:bg-slate-50 text-slate-800"
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <span
                        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${
                          active
                            ? "bg-indigo-600 text-white shadow-sm"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        <Icon className="h-4 w-4" />
                      </span>
                      <div className="min-w-0">
                        <p className="text-sm font-semibold truncate">{item.title}</p>
                        <p className="text-xs text-slate-500 truncate">{item.subtitle}</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="hidden sm:inline-block text-[10px] font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                        {item.badge}
                      </span>
                      <ArrowRight
                        className={`h-3.5 w-3.5 transition-transform ${
                          active ? "text-indigo-600 translate-x-0.5" : "text-slate-300"
                        }`}
                      />
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="px-4 py-2.5 bg-slate-50/90 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-500">
          <div className="flex items-center gap-3">
            <span>
              <kbd className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">
                ↑↓
              </kbd>{" "}
              Navigate
            </span>
            <span>
              <kbd className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">
                Enter
              </kbd>{" "}
              Open
            </span>
            <span>
              <kbd className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">
                Esc
              </kbd>{" "}
              Close
            </span>
          </div>
          <button
            type="button"
            onClick={() => handleSelect("/intelligence")}
            className="inline-flex items-center gap-1 text-indigo-600 font-semibold hover:text-indigo-800"
          >
            <Sparkles className="h-3 w-3" />
            Ask AI Q&amp;A
          </button>
        </div>
      </div>
    </div>
  );
}
