"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  Bell,
  Building2,
  Code2,
  FileText,
  FolderKanban,
  IndianRupee,
  Languages,
  Landmark,
  Map as MapIcon,
  Radar,
  Sparkles,
  Users,
} from "lucide-react";
import { fetchHealth } from "@/lib/api";
import { useLanguage } from "@/components/LanguageProvider";

const NAV_ITEMS = [
  { href: "/", labelKey: "navDashboard", icon: MapIcon },
  { href: "/money-flow", labelKey: "navMoneyFlow", icon: IndianRupee },
  { href: "/workforce", labelKey: "navWorkforce", icon: Users },
  { href: "/scrapers", labelKey: "navScrapers", icon: Radar },
  { href: "/intelligence", labelKey: "navIntelligence", icon: Sparkles },
  { href: "/watchlists", labelKey: "navWatchlists", icon: Bell },
  { href: "/tenders", labelKey: "navTenders", icon: FileText },
  { href: "/projects", labelKey: "navProjects", icon: FolderKanban },
  { href: "/directory", labelKey: "navDirectory", icon: Building2 },
  { href: "/developer", labelKey: "navDeveloper", icon: Code2 },
  { href: "/system", labelKey: "navSystem", icon: Activity },
];

export function Navbar() {
  const pathname = usePathname();
  const { locale, toggleLocale, t } = useLanguage();
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [apiVersion, setApiVersion] = useState<string>("");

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

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="max-w-[1600px] mx-auto px-3 sm:px-5 lg:px-6 h-16 flex items-center justify-between gap-2">
        <div className="flex items-center gap-3 min-w-0 flex-1">
          <Link href="/" className="flex items-center gap-2 group shrink-0">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm group-hover:bg-indigo-700 transition-colors">
              <Landmark className="h-4 w-4" />
            </span>
            <div className="leading-tight hidden sm:block">
              <span className="font-bold text-slate-900 tracking-tight text-sm block">
                GovConnect
              </span>
              <span className="text-[10px] text-slate-500 block whitespace-nowrap">
                {t("brandSubtitle")}
              </span>
            </div>
          </Link>

          <nav className="hidden xl:flex items-center gap-0.5 overflow-x-auto no-scrollbar min-w-0">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-1 px-2 py-1.5 rounded-lg text-[13px] font-medium transition-colors whitespace-nowrap shrink-0 ${
                    isActive
                      ? "bg-indigo-50 text-indigo-700"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 shrink-0" />
                  {t(item.labelKey)}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={toggleLocale}
            title="Switch between English and Hindi"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-full text-[11px] font-medium bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-200 hover:bg-indigo-50 hover:text-indigo-700 hover:ring-indigo-200 transition-colors whitespace-nowrap"
          >
            <Languages className="h-3 w-3" />
            <span>{locale === "en" ? "EN | हिं" : "हिं | EN"}</span>
          </button>

          <Link
            href="/system"
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium ring-1 ring-inset transition-colors whitespace-nowrap ${
              apiOnline === true
                ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                : apiOnline === false
                  ? "bg-rose-50 text-rose-700 ring-rose-200"
                  : "bg-slate-100 text-slate-600 ring-slate-200"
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
            {apiOnline === true
              ? `${t("apiOnlinePrefix")}${apiVersion || "2.0.0"} ${t("apiOnlineSuffix")}`
              : apiOnline === false
                ? t("apiOffline")
                : t("apiChecking")}
          </Link>
        </div>
      </div>

      {/* Laptop / Tablet / Mobile scrollable sub-nav */}
      <nav className="xl:hidden border-t border-slate-100 px-3 py-1.5 flex items-center gap-1 overflow-x-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive =
            item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-medium whitespace-nowrap shrink-0 ${
                isActive
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t(item.labelKey)}
            </Link>
          );
        })}
      </nav>
    </header>
  );
}
