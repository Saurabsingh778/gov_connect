"use client";

import React, { createContext, useContext, useEffect, useMemo, useState } from "react";

export type Locale = "en" | "hi";

const DICTIONARY: Record<Locale, Record<string, string>> = {
  en: {
    brandSubtitle: "India Public-Data Intelligence",
    navDashboard: "Dashboard",
    navMoneyFlow: "Money Flow",
    navWorkforce: "Workforce",
    navScrapers: "Scrapers",
    navIntelligence: "Intelligence",
    navWatchlists: "Watchlists",
    navTenders: "Tenders",
    navContractors: "Contractors",
    navClearances: "Clearances",
    navProjects: "Projects",
    navDirectory: "Directory",
    navDeveloper: "Developer API",
    navSystem: "System Health",
    apiOnlinePrefix: "API v",
    apiOnlineSuffix: "Online",
    apiOffline: "API Offline",
    apiChecking: "Checking API...",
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
    navDashboard: "डैशबोर्ड",
    navMoneyFlow: "धन प्रवाह",
    navWorkforce: "कर्मचारी वर्ग",
    navScrapers: "स्क्रेपर्स",
    navIntelligence: "इंटेलिजेंस",
    navWatchlists: "वॉचलिस्ट",
    navTenders: "निविदाएँ",
    navContractors: "ठेकेदार",
    navClearances: "मंज़ूरी",
    navProjects: "परियोजनाएँ",
    navDirectory: "निर्देशिका",
    navDeveloper: "डेवलपर API",
    navSystem: "सिस्टम स्थिति",
    apiOnlinePrefix: "API v",
    apiOnlineSuffix: "ऑनलाइन",
    apiOffline: "API ऑफ़लाइन",
    apiChecking: "API जाँच जारी...",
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
    <footer className="border-t border-slate-200 bg-white mt-12">
      <div className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 xl:px-10 py-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs text-slate-500">
        <p>
          <strong className="text-slate-700">GovConnect v2.0</strong> — {t("footerLead")}
        </p>
        <p>{t("footerCompliance")}</p>
      </div>
    </footer>
  );
}
