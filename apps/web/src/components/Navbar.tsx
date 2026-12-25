"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  Bell,
  Building2,
  ChevronDown,
  Code2,
  FileText,
  FolderKanban,
  IndianRupee,
  Languages,
  Landmark,
  Map as MapIcon,
  Menu,
  Radar,
  Search,
  ShieldAlert,
  Sparkles,
  Trees,
  Users,
  X,
} from "lucide-react";
import { fetchHealth } from "@/lib/api";
import { useLanguage } from "@/components/LanguageProvider";
import { openCommandPalette } from "@/components/CommandPalette";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface NavSubItem {
  href: string;
  labelKey: string;
  desc: string;
  icon: React.ComponentType<{ className?: string }>;
  accent: string;
}

interface NavGroup {
  id: string;
  labelKey: string;
  items: NavSubItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    id: "finance",
    labelKey: "navGroupFinance",
    items: [
      {
        href: "/money-flow",
        labelKey: "navMoneyFlow",
        desc: "10-year Union Budget, CGA actuals & RBI yields",
        icon: IndianRupee,
        accent: "text-indigo-600 bg-indigo-50",
      },
      {
        href: "/projects",
        labelKey: "navProjects",
        desc: "Sanctioned capex & public infrastructure works",
        icon: FolderKanban,
        accent: "text-emerald-600 bg-emerald-50",
      },
      {
        href: "/workforce",
        labelKey: "navWorkforce",
        desc: "Sanctioned vs. vacant posts & pay outflows",
        icon: Users,
        accent: "text-amber-600 bg-amber-50",
      },
    ],
  },
  {
    id: "procurement",
    labelKey: "navGroupProcurement",
    items: [
      {
        href: "/tenders",
        labelKey: "navTenders",
        desc: "Active tenders, corrigendum diffs & provenance",
        icon: FileText,
        accent: "text-sky-600 bg-sky-50",
      },
      {
        href: "/contractors",
        labelKey: "navContractors",
        desc: "Award winners, risk scores & GeM debarments",
        icon: ShieldAlert,
        accent: "text-rose-600 bg-rose-50",
      },
      {
        href: "/clearances",
        labelKey: "navClearances",
        desc: "MoEFCC clearances, NHAI gazettes & district works",
        icon: Trees,
        accent: "text-teal-600 bg-teal-50",
      },
    ],
  },
  {
    id: "live",
    labelKey: "navGroupLive",
    items: [
      {
        href: "/intelligence",
        labelKey: "navIntelligence",
        desc: "Citation-enforced AI Q&A & semantic search",
        icon: Sparkles,
        accent: "text-violet-600 bg-violet-50",
      },
      {
        href: "/scrapers",
        labelKey: "navScrapers",
        desc: "15 official portals, translations & Proof Vault",
        icon: Radar,
        accent: "text-blue-600 bg-blue-50",
      },
      {
        href: "/watchlists",
        labelKey: "navWatchlists",
        desc: "Custom alert rules & live red-flag tracking",
        icon: Bell,
        accent: "text-pink-600 bg-pink-50",
      },
    ],
  },
  {
    id: "more",
    labelKey: "navGroupMore",
    items: [
      {
        href: "/directory",
        labelKey: "navDirectory",
        desc: "Ministries, departments & nodal officers",
        icon: Building2,
        accent: "text-slate-700 bg-slate-100",
      },
      {
        href: "/developer",
        labelKey: "navDeveloper",
        desc: "Bulk CSV/GeoJSON exports, API keys & SDK",
        icon: Code2,
        accent: "text-cyan-600 bg-cyan-50",
      },
      {
        href: "/system",
        labelKey: "navSystem",
        desc: "Live portal health & provenance status",
        icon: Activity,
        accent: "text-emerald-600 bg-emerald-50",
      },
    ],
  },
];

export function Navbar() {
  const pathname = usePathname();
  const { locale, toggleLocale, t } = useLanguage();
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [apiVersion, setApiVersion] = useState<string>("");
  const [unreadAlerts, setUnreadAlerts] = useState<number>(0);
  const [signalUnreadAlerts, setSignalUnreadAlerts] = useState<number>(0);

  const [openGroup, setOpenGroup] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const navRef = useRef<HTMLDivElement>(null);

  const loadUnreadCount = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/alerts/unread-count`);
      if (!res.ok) return;
      const data = await res.json();
      setUnreadAlerts(Number(data.unread_count || 0));
      setSignalUnreadAlerts(Number(data.signal_unread_count || 0));
    } catch {
      // Silently ignore when backend is offline
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((h) => {
        if (active) {
          setApiOnline(h.status === "ok");
          setApiVersion(h.version);
        }
      })
      .catch(() => {
        if (active) setApiOnline(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    void loadUnreadCount();
    const interval = setInterval(() => {
      void loadUnreadCount();
    }, 60_000);
    const onAlertsUpdated = () => {
      void loadUnreadCount();
    };
    window.addEventListener("govconnect:alerts-updated", onAlertsUpdated);
    return () => {
      clearInterval(interval);
      window.removeEventListener("govconnect:alerts-updated", onAlertsUpdated);
    };
  }, [loadUnreadCount, pathname]);

  // Close menus on route change or outside click
  useEffect(() => {
    setOpenGroup(null);
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (navRef.current && !navRef.current.contains(e.target as Node)) {
        setOpenGroup(null);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  const badgeText = unreadAlerts > 99 ? "99+" : String(unreadAlerts);
  const badgeTitle =
    signalUnreadAlerts > 0
      ? `${unreadAlerts} unread watchlist alerts (${signalUnreadAlerts} from live scraped signals)`
      : `${unreadAlerts} unread watchlist alerts`;

  const isGroupActive = (group: NavGroup) =>
    group.items.some((item) => pathname.startsWith(item.href));

  return (
    <header
      ref={navRef}
      className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur-md supports-[backdrop-filter]:bg-white/75"
    >
      <div className="w-full max-w-[1920px] mx-auto px-4 sm:px-6 lg:px-8 2xl:px-10 h-16 flex items-center justify-between gap-4">
        {/* Left: Brand + Grouped Desktop Navigation */}
        <div className="flex items-center gap-6 min-w-0">
          <Link href="/" className="flex items-center gap-2.5 group shrink-0">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-sky-600 text-white shadow-sm group-hover:shadow-indigo-200 group-hover:scale-[1.02] transition-all">
              <Landmark className="h-5 w-5" />
            </span>
            <div className="leading-tight">
              <span className="font-bold text-slate-900 tracking-tight text-[15px] block">
                GovConnect
              </span>
              <span className="text-[10px] text-slate-500 hidden sm:block whitespace-nowrap">
                {t("brandSubtitle")}
              </span>
            </div>
          </Link>

          <nav className="hidden lg:flex items-center gap-1">
            <Link
              href="/"
              className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[13px] font-medium transition-colors ${
                pathname === "/"
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-600 hover:bg-slate-100/80 hover:text-slate-900"
              }`}
            >
              <MapIcon className="h-3.5 w-3.5" />
              {t("navDashboard")}
            </Link>

            {NAV_GROUPS.map((group) => {
              const active = isGroupActive(group);
              const isOpen = openGroup === group.id;
              const groupHasAlerts = group.id === "live" && unreadAlerts > 0;

              return (
                <div key={group.id} className="relative">
                  <button
                    type="button"
                    onClick={() => setOpenGroup(isOpen ? null : group.id)}
                    className={`inline-flex items-center gap-1 px-3 py-2 rounded-xl text-[13px] font-medium transition-colors ${
                      active || isOpen
                        ? "bg-indigo-50 text-indigo-700"
                        : "text-slate-600 hover:bg-slate-100/80 hover:text-slate-900"
                    }`}
                  >
                    <span>{t(group.labelKey)}</span>
                    {groupHasAlerts && (
                      <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />
                    )}
                    <ChevronDown
                      className={`h-3.5 w-3.5 transition-transform duration-150 ${
                        isOpen ? "rotate-180 text-indigo-600" : "text-slate-400"
                      }`}
                    />
                  </button>

                  {isOpen && (
                    <div className="absolute left-0 mt-2 w-80 rounded-2xl bg-white shadow-xl shadow-slate-900/10 border border-slate-200/90 p-2 z-40">
                      <div className="space-y-1">
                        {group.items.map((item) => {
                          const Icon = item.icon;
                          const itemActive = pathname.startsWith(item.href);
                          const showBadge = item.href === "/watchlists" && unreadAlerts > 0;
                          return (
                            <Link
                              key={item.href}
                              href={item.href}
                              title={showBadge ? badgeTitle : undefined}
                              className={`flex items-start gap-3 p-2.5 rounded-xl transition-colors ${
                                itemActive
                                  ? "bg-indigo-50/80 text-indigo-950"
                                  : "hover:bg-slate-50 text-slate-800"
                              }`}
                            >
                              <span
                                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${item.accent}`}
                              >
                                <Icon className="h-4 w-4" />
                              </span>
                              <div className="min-w-0 flex-1">
                                <div className="flex items-center gap-1.5">
                                  <span className="text-sm font-semibold text-slate-900">
                                    {t(item.labelKey)}
                                  </span>
                                  {showBadge && (
                                    <span className="inline-flex items-center justify-center min-w-[18px] h-[18px] px-1.5 rounded-full bg-rose-600 text-white text-[10px] font-bold leading-none">
                                      {badgeText}
                                    </span>
                                  )}
                                </div>
                                <p className="text-xs text-slate-500 mt-0.5 leading-snug">
                                  {item.desc}
                                </p>
                              </div>
                            </Link>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </nav>
        </div>

        {/* Right: Quick Search, Alerts Bell, Locale, API Dot & Mobile Menu */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={openCommandPalette}
            className="hidden sm:inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-100/90 hover:bg-slate-200/70 text-slate-500 hover:text-slate-800 border border-slate-200/80 text-xs transition-colors"
          >
            <Search className="h-3.5 w-3.5 text-slate-400" />
            <span className="hidden md:inline">{t("navSearchPlaceholder")}</span>
            <kbd className="hidden xl:inline-flex items-center px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px] text-slate-500">
              ⌘K
            </kbd>
          </button>

          <button
            type="button"
            onClick={openCommandPalette}
            aria-label="Search"
            className="sm:hidden p-2 rounded-xl text-slate-600 hover:bg-slate-100 transition-colors"
          >
            <Search className="h-4 w-4" />
          </button>

          <Link
            href="/watchlists"
            title={unreadAlerts > 0 ? badgeTitle : t("navWatchlists")}
            className={`relative p-2 rounded-xl transition-colors ${
              pathname.startsWith("/watchlists")
                ? "bg-indigo-50 text-indigo-700"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <Bell className="h-4 w-4" />
            {unreadAlerts > 0 && (
              <span className="absolute -top-0.5 -right-0.5 inline-flex items-center justify-center min-w-[16px] h-4 px-1 rounded-full bg-rose-600 text-white text-[9px] font-bold leading-none ring-2 ring-white">
                {badgeText}
              </span>
            )}
          </Link>

          <button
            type="button"
            onClick={toggleLocale}
            title="Switch between English and Hindi"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-medium bg-white text-slate-700 border border-slate-200 hover:border-indigo-300 hover:text-indigo-700 transition-colors whitespace-nowrap"
          >
            <Languages className="h-3.5 w-3.5 text-indigo-500" />
            <span>{locale === "en" ? "हिं" : "EN"}</span>
          </button>

          <Link
            href="/system"
            title={
              apiOnline === true
                ? `${t("apiOnlinePrefix")}${apiVersion || "2.5.0"} ${t("apiOnlineSuffix")}`
                : apiOnline === false
                  ? t("apiOffline")
                  : t("apiChecking")
            }
            className={`hidden md:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-[11px] font-medium border transition-colors whitespace-nowrap ${
              apiOnline === true
                ? "bg-emerald-50/80 text-emerald-700 border-emerald-200/80 hover:bg-emerald-100/70"
                : apiOnline === false
                  ? "bg-rose-50/80 text-rose-700 border-rose-200/80 hover:bg-rose-100/70"
                  : "bg-slate-50 text-slate-600 border-slate-200"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                apiOnline === true
                  ? "bg-emerald-500"
                  : apiOnline === false
                    ? "bg-rose-500"
                    : "bg-slate-400 animate-pulse"
              }`}
            />
            <span className="hidden xl:inline">
              {apiOnline === true
                ? t("apiOnlineSuffix")
                : apiOnline === false
                  ? t("apiOffline")
                  : "..."}
            </span>
          </Link>

          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-label="Toggle navigation menu"
            className="lg:hidden p-2 rounded-xl text-slate-700 hover:bg-slate-100 transition-colors"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {/* Clean Categorized Mobile / Tablet Drawer */}
      {mobileOpen && (
        <div className="lg:hidden border-t border-slate-200/80 bg-white px-4 py-4 max-h-[80vh] overflow-y-auto shadow-lg">
          <div className="space-y-5">
            <Link
              href="/"
              className={`flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-sm font-semibold ${
                pathname === "/"
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-700 hover:bg-slate-50"
              }`}
            >
              <MapIcon className="h-4 w-4" />
              {t("navDashboard")}
            </Link>

            {NAV_GROUPS.map((group) => (
              <div key={group.id} className="space-y-1.5">
                <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  {t(group.labelKey)}
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    const active = pathname.startsWith(item.href);
                    const showBadge = item.href === "/watchlists" && unreadAlerts > 0;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        className={`flex items-center gap-3 px-3 py-2.5 rounded-xl transition-colors ${
                          active
                            ? "bg-indigo-50 text-indigo-800"
                            : "text-slate-700 hover:bg-slate-50"
                        }`}
                      >
                        <span
                          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${item.accent}`}
                        >
                          <Icon className="h-4 w-4" />
                        </span>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <span className="text-sm font-semibold truncate">
                              {t(item.labelKey)}
                            </span>
                            {showBadge && (
                              <span className="inline-flex items-center justify-center min-w-[16px] h-4 px-1 rounded-full bg-rose-600 text-white text-[10px] font-bold">
                                {badgeText}
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-slate-500 truncate">{item.desc}</p>
                        </div>
                      </Link>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </header>
  );
}
