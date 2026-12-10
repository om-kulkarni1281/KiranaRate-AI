import React, { createContext, useContext, useState } from "react";

export type AppLanguage = "en" | "hi" | "mr";

const STORAGE_KEY = "kiranaiq_v2_lang";

const DICT: Record<AppLanguage, Record<string, string>> = {
  en: {
    "nav.overview": "Overview",
    "nav.invoices": "Invoices",
    "nav.products": "Products",
    "nav.suppliers": "Suppliers",
    "nav.intelligence": "Price Intelligence",
    "nav.ledger": "Purchase Ledger",
    "nav.alerts": "Alerts",
    "nav.settings": "Settings",
  },
  hi: {
    "nav.overview": "ओवरव्यू",
    "nav.invoices": "बिल (Invoices)",
    "nav.products": "प्रोडक्ट्स",
    "nav.suppliers": "सप्लायर",
    "nav.intelligence": "रेट तुलना",
    "nav.ledger": "खरीद खाता",
    "nav.alerts": "अलर्ट",
    "nav.settings": "सेटिंग्स",
  },
  mr: {
    "nav.overview": "ओव्हरव्ह्यू",
    "nav.invoices": "बिले (Invoices)",
    "nav.products": "उत्पादने",
    "nav.suppliers": "पुरवठादार",
    "nav.intelligence": "दर तुलना",
    "nav.ledger": "खरेदी खाते",
    "nav.alerts": "अलर्ट्स",
    "nav.settings": "सेटिंग्ज",
  },
};

interface I18nContextValue {
  lang: AppLanguage;
  setLang: (next: AppLanguage) => void;
  t: (key: string, fallback?: string) => string;
}

const I18nContext = createContext<I18nContextValue>({
  lang: "en",
  setLang: () => undefined,
  t: (key, fallback) => fallback ?? DICT.en[key] ?? key,
});

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<AppLanguage>(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "hi" || saved === "mr" || saved === "en") return saved;
    } catch {
      // Ignore storage errors
    }
    return "en";
  });

  function setLang(next: AppLanguage) {
    setLangState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage errors
    }
  }

  function t(key: string, fallback?: string): string {
    return DICT[lang][key] ?? DICT.en[key] ?? fallback ?? key;
  }

  return <I18nContext.Provider value={{ lang, setLang, t }}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  return useContext(I18nContext);
}
