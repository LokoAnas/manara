import { createContext, useContext } from "react";

export type Lang = "de" | "de-LS" | "en" | "ar" | "tr" | "uk" | "ru" | "pl";

export const LANGS: { code: Lang; native: string; dir: "ltr" | "rtl" }[] = [
  { code: "de", native: "Deutsch", dir: "ltr" },
  { code: "de-LS", native: "Leichte Sprache", dir: "ltr" },
  { code: "en", native: "English", dir: "ltr" },
  { code: "ar", native: "العربية", dir: "rtl" },
  { code: "tr", native: "Türkçe", dir: "ltr" },
  { code: "uk", native: "Українська", dir: "ltr" },
  { code: "ru", native: "Русский", dir: "ltr" },
  { code: "pl", native: "Polski", dir: "ltr" },
];

export type Dict = Record<string, string>;
/** JSON files carry `_checked: boolean` metadata next to the strings. */
type RawDict = Record<string, string | boolean>;

// Every language is bundled (no network at runtime) but split into its own
// chunk, so a phone downloads one language, not eight.
const LOADERS: Record<Lang, () => Promise<{ default: RawDict }>> = {
  de: () => import("../i18n/de.json"),
  "de-LS": () => import("../i18n/de-LS.json"),
  en: () => import("../i18n/en.json"),
  ar: () => import("../i18n/ar.json"),
  tr: () => import("../i18n/tr.json"),
  uk: () => import("../i18n/uk.json"),
  ru: () => import("../i18n/ru.json"),
  pl: () => import("../i18n/pl.json"),
};

const cache = new Map<Lang, Dict>();

export async function loadDict(lang: Lang): Promise<Dict> {
  const hit = cache.get(lang);
  if (hit) return hit;
  const mod = await LOADERS[lang]();
  const dict: Dict = {};
  for (const [key, value] of Object.entries(mod.default)) {
    if (typeof value === "string") dict[key] = value;
  }
  cache.set(lang, dict);
  return dict;
}

export function dirOf(lang: Lang): "ltr" | "rtl" {
  return LANGS.find((l) => l.code === lang)?.dir ?? "ltr";
}

export const STORAGE_KEY = "lf.lang";

export function savedLang(): Lang | null {
  try {
    const value = localStorage.getItem(STORAGE_KEY) as Lang | null;
    return value && LANGS.some((l) => l.code === value) ? value : null;
  } catch {
    return null;
  }
}

export function saveLang(lang: Lang) {
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    /* private mode: the choice simply does not persist */
  }
}

type I18n = { lang: Lang; dict: Dict; t: (key: string, fallback?: string) => string; setLang: (l: Lang) => void };

export const I18nContext = createContext<I18n>({
  lang: "de",
  dict: {},
  t: (k) => k,
  setLang: () => {},
});

export const useI18n = () => useContext(I18nContext);
