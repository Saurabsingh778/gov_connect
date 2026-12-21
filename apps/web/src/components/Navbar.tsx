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
  Sparkles,
} from "lucide-react";
import { fetchHealth } from "@/lib/api";
import { useLanguage } from "@/components/LanguageProvider";

const NAV_ITEMS = [
  { href: "/", labelKey: "navDashboard", icon: MapIcon },
  { href: "/money-flow", labelKey: "navMoneyFlow", icon: IndianRupee },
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
      <div className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 xl:px-10 h-16 flex items-center justify-between gap-4">
        <div className="flex items-center gap-5">
          <Link href="/" className="flex items-center gap-2.5 group shrink-0">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm group-hover:bg-indigo-700 transition-colors">
              <Landmark className="h-5 w-5" />
            </span>
            <div className="leading-tight">
              <span className="font-bold text-slate-900 tracking-tight text-base block">
                GovConnect
              </span>
              <span className="text-[11px] text-slate-500 block">
                {t("brandSubtitle")}
              </span>
            </div>
          </Link>

          <nav className="hidden lg:flex items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-1.5 px-2.5 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap ${
                    isActive
                      ? "bg-indigo-50 text-indigo-700"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {t(item.labelKey)}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={toggleLocale}
            title="Switch between English and Hindi"
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-200 hover:bg-indigo-50 hover:text-indigo-700 hover:ring-indigo-200 transition-colors"
          >
            <Languages className="h-3.5 w-3.5" />
            <span>{locale === "en" ? "EN | हिं" : "हिं | EN"}</span>
          </button>

          <Link
            href="/system"
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ring-1 ring-inset transition-colors ${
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

      {/* Tablet / Mobile Nav */}
      <nav className="lg:hidden border-t border-slate-100 px-2 py-1.5 flex items-center gap-1 overflow-x-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive =
            item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-medium whitespace-nowrap ${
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
