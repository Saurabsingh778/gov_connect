"use client";

import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Landmark, ShieldCheck } from "lucide-react";

export type Locale = "en" | "hi";

const DICTIONARY: Record<Locale, Record<string, string>> = {
  en: {
    brandSubtitle: "India Public-Data Intelligence",
    navDashboard: "Home",
    navGroupFinance: "Budgets & Projects",
    navGroupProcurement: "Tenders & Works",
    navGroupLive: "Live & AI",
    navGroupMore: "More",
    navMoneyFlow: "Money Flow",
    navWorkforce: "Workforce",
    navScrapers: "Live Signals & Proofs",
    navIntelligence: "Ask AI",
    navWatchlists: "Watchlists",
    navTenders: "Tenders",
    navContractors: "Contractors",
    navClearances: "Clearances",
    navProjects: "Projects",
    navDirectory: "Directory",
    navDeveloper: "Developer API",
    navSystem: "System Health",
    navSearchPlaceholder: "Search modules or states...",
    apiOnlinePrefix: "API v",
    apiOnlineSuffix: "Online",
    apiOffline: "API Offline",
    apiChecking: "Checking API...",
    heroBadge: "DPDP 2023 Compliant • 15 Official Portals",
    heroTitle: "India's Public Money, Tenders & Projects — Made Simple.",
    heroSubtitle:
      "Explore Union Budgets, state borrowing, public tenders, contractor risk, environmental clearances, and official proof PDFs in one clean place.",
    heroSearchPlaceholder: "Jump to any module or state (e.g. Budget, Uttar Pradesh, Contractors, PDFs)...",
    modulesHeading: "Explore Everything in GovConnect",
    modulesSubtitle: "Every dataset organized simply — pick any area to dive in.",
    footerLead: "Independent open civic-data platform. Not affiliated with any government agency.",
    footerCompliance:
      "DPDP Act 2023 compliant: personal PII is scrubbed prior to indexing; every record links to its archived source.",
    devTitle: "Developer Portal & Open Data Exports",
    devSubtitle:
      "Bulk CSV, GeoJSON, and JSON exports, scoped API keys, Public Connector SDK catalog, and HMAC-signed webhook integrations.",
    devExportHeading: "Open Data Bulk Exports",
    devExportDesc: "Download filtered public tenders, investment projects, or DPDP-safe official directories.",
    devDownloadBtn: "Download Export",
    devKeysHeading: "Scoped Developer API Keys",
    devKeysDesc: "Authenticate with X-API-Key for higher rate limits (600 req/min) and programmatic access.",
    devCreateKeyBtn: "Generate API Key",
    devSdkHeading: "Registered Connector SDK Plugins",
    devQuickstartHeading: "API Quickstart (cURL & Python)",
  },
  hi: {
    brandSubtitle: "भारत लोक-डेटा इंटेलिजेंस प्लेटफ़ॉर्म",
    navDashboard: "होम",
    navGroupFinance: "बजट एवं परियोजनाएँ",
    navGroupProcurement: "निविदाएँ एवं कार्य",
    navGroupLive: "लाइव एवं AI",
    navGroupMore: "अन्य",
    navMoneyFlow: "धन प्रवाह",
    navWorkforce: "कर्मचारी वर्ग",
    navScrapers: "लाइव सिग्नल व प्रमाण",
    navIntelligence: "AI से पूछें",
    navWatchlists: "वॉचलिस्ट",
    navTenders: "निविदाएँ",
    navContractors: "ठेकेदार",
    navClearances: "मंज़ूरी",
    navProjects: "परियोजनाएँ",
    navDirectory: "निर्देशिका",
    navDeveloper: "डेवलपर API",
    navSystem: "सिस्टम स्थिति",
    navSearchPlaceholder: "मॉड्यूल या राज्य खोजें...",
    apiOnlinePrefix: "API v",
    apiOnlineSuffix: "ऑनलाइन",
    apiOffline: "API ऑफ़लाइन",
    apiChecking: "API जाँच जारी...",
    heroBadge: "DPDP 2023 अनुरूप • 15 आधिकारिक पोर्टल",
    heroTitle: "भारत का लोक-धन, निविदाएँ और परियोजनाएँ — सरल और पारदर्शी।",
    heroSubtitle:
      "केंद्रीय बजट, राज्य उधारी, सरकारी निविदाएँ, ठेकेदार जोखिम, पर्यावरणीय मंज़ूरी और आधिकारिक प्रमाण PDF एक ही स्थान पर देखें।",
    heroSearchPlaceholder: "कोई मॉड्यूल या राज्य खोजें (जैसे बजट, उत्तर प्रदेश, ठेकेदार, PDF)...",
    modulesHeading: "GovConnect के सभी मॉड्यूल",
    modulesSubtitle: "हर डेटासेट को सरल श्रेणी में देखें — किसी भी कार्ड पर क्लिक करें।",
    footerLead: "स्वतंत्र ओपन सिविक-डेटा प्लेटफ़ॉर्म। किसी भी सरकारी एजेंसी से संबद्ध नहीं।",
    footerCompliance:
      "DPDP अधिनियम 2023 अनुरूप: इंडेक्सिंग से पहले निजी PII हटाया जाता है; प्रत्येक रिकॉर्ड मूल स्रोत से जुड़ा है।",
    devTitle: "डेवलपर पोर्टल एवं ओपन डेटा एक्सपोर्ट",
    devSubtitle:
      "CSV, GeoJSON और JSON बल्क एक्सपोर्ट, स्कोप्ड API कुंजियाँ, पब्लिक कनेक्टर SDK और HMAC-हस्ताक्षरित वेबहुक।",
    devExportHeading: "ओपन डेटा बल्क एक्सपोर्ट",
    devExportDesc: "फ़िल्टर की गई सार्वजनिक निविदाएँ, परियोजनाएँ या DPDP-सुरक्षित आधिकारिक निर्देशिका डाउनलोड करें।",
    devDownloadBtn: "एक्सपोर्ट डाउनलोड करें",
    devKeysHeading: "स्कोप्ड डेवलपर API कुंजियाँ",
    devKeysDesc: "उच्च दर सीमा (600 req/min) और प्रोग्रामैटिक एक्सेस के लिए X-API-Key हेडर का उपयोग करें।",
    devCreateKeyBtn: "नई API कुंजी बनाएँ",
    devSdkHeading: "पंजीकृत कनेक्टर SDK प्लगइन्स",
    devQuickstartHeading: "API क्विकस्टार्ट (cURL और Python)",
  },
};

interface LanguageContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
  toggleLocale: () => void;
  t: (key: string) => string;
}

const LanguageContext = createContext<LanguageContextValue>({
  locale: "en",
  setLocale: () => {},
  toggleLocale: () => {},
  t: (key: string) => DICTIONARY.en[key] ?? key,
});

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("govconnect_locale");
      if (saved === "hi" || saved === "en") {
        setLocaleState(saved);
        document.documentElement.lang = saved;
      }
    } catch {
      // Ignore storage errors in restricted contexts
    }
  }, []);

  const setLocale = (next: Locale) => {
    setLocaleState(next);
    try {
      window.localStorage.setItem("govconnect_locale", next);
      document.documentElement.lang = next;
    } catch {
      // Ignore storage errors
    }
  };

  const value = useMemo<LanguageContextValue>(
    () => ({
      locale,
      setLocale,
      toggleLocale: () => setLocale(locale === "en" ? "hi" : "en"),
      t: (key: string) => DICTIONARY[locale][key] ?? DICTIONARY.en[key] ?? key,
    }),
    [locale]
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageContextValue {
  return useContext(LanguageContext);
}

export function BilingualFooter() {
  const { t } = useLanguage();
  return (
    <footer className="border-t border-slate-200/80 bg-white/80 backdrop-blur-sm mt-16">
      <div className="w-full max-w-[1920px] mx-auto px-4 sm:px-6 lg:px-8 2xl:px-10 py-10">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-8 pb-8 border-b border-slate-100">
          <div className="md:col-span-5 space-y-3">
            <Link href="/" className="inline-flex items-center gap-2.5 group">
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-sky-600 text-white shadow-sm">
                <Landmark className="h-4 w-4" />
              </span>
              <div>
                <span className="font-bold text-slate-900 tracking-tight text-sm block">
                  GovConnect
                </span>
                <span className="text-[11px] text-slate-500 block">{t("brandSubtitle")}</span>
              </div>
            </Link>
            <p className="text-xs text-slate-500 leading-relaxed max-w-md">{t("footerLead")}</p>
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200/80 text-[11px] font-medium">
              <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
              <span>DPDP Act 2023 Compliant</span>
            </div>
          </div>

          <div className="md:col-span-2 space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-900">
              {t("navGroupFinance")}
            </h3>
            <ul className="space-y-1.5 text-xs text-slate-600">
              <li>
                <Link href="/money-flow" className="hover:text-indigo-600 transition-colors">
                  {t("navMoneyFlow")}
                </Link>
              </li>
              <li>
                <Link href="/projects" className="hover:text-indigo-600 transition-colors">
                  {t("navProjects")}
                </Link>
              </li>
              <li>
                <Link href="/workforce" className="hover:text-indigo-600 transition-colors">
                  {t("navWorkforce")}
                </Link>
              </li>
            </ul>
          </div>

          <div className="md:col-span-2 space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-900">
              {t("navGroupProcurement")}
            </h3>
            <ul className="space-y-1.5 text-xs text-slate-600">
              <li>
                <Link href="/tenders" className="hover:text-indigo-600 transition-colors">
                  {t("navTenders")}
                </Link>
              </li>
              <li>
                <Link href="/contractors" className="hover:text-indigo-600 transition-colors">
                  {t("navContractors")}
                </Link>
              </li>
              <li>
                <Link href="/clearances" className="hover:text-indigo-600 transition-colors">
                  {t("navClearances")}
                </Link>
              </li>
            </ul>
          </div>

          <div className="md:col-span-3 space-y-2.5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-900">
              {t("navGroupLive")} &amp; Platform
            </h3>
            <ul className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs text-slate-600">
              <li>
                <Link href="/intelligence" className="hover:text-indigo-600 transition-colors">
                  {t("navIntelligence")}
                </Link>
              </li>
              <li>
                <Link href="/scrapers" className="hover:text-indigo-600 transition-colors">
                  {t("navScrapers")}
                </Link>
              </li>
              <li>
                <Link href="/watchlists" className="hover:text-indigo-600 transition-colors">
                  {t("navWatchlists")}
                </Link>
              </li>
              <li>
                <Link href="/directory" className="hover:text-indigo-600 transition-colors">
                  {t("navDirectory")}
                </Link>
              </li>
              <li>
                <Link href="/developer" className="hover:text-indigo-600 transition-colors">
                  {t("navDeveloper")}
                </Link>
              </li>
              <li>
                <Link href="/system" className="hover:text-indigo-600 transition-colors">
                  {t("navSystem")}
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="pt-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-[11px] text-slate-500">
          <p>{t("footerCompliance")}</p>
          <p className="shrink-0 font-medium text-slate-600">GovConnect v2.5</p>
        </div>
      </div>
    </footer>
  );
}
