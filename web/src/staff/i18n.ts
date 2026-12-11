import { createContext, useContext } from "react";

/**
 * Staff dashboard language. The control room is German by default; English is
 * a UI-only translation. Keys are the German source strings, so an untranslated
 * key simply falls back to German. `{name}` placeholders are filled from params.
 *
 * Free text produced by the Brain (case summaries, rumour claims, AI reasons,
 * the situation report) stays German: it is data, not interface.
 */
export type StaffLang = "de" | "en";

const STORAGE_KEY = "lf.staff.lang";

export function savedStaffLang(): StaffLang {
  try {
    return localStorage.getItem(STORAGE_KEY) === "en" ? "en" : "de";
  } catch {
    return "de";
  }
}

export function saveStaffLang(lang: StaffLang) {
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    /* private mode: the choice just isn't remembered */
  }
}

const EN: Record<string, string> = {
  // login
  "Leitstelle": "Control room",
  "Leuchtfeuer · Zugang nur für Personal": "Leuchtfeuer · Staff only",
  "PIN stimmt nicht.": "Wrong PIN.",
  "Anmelden": "Sign in",

  // header / shell
  "Lade Lagebild …": "Loading situation …",
  "Netz": "Mains",
  "Akku": "Battery",
  "Sparmodus": "Saver mode",
  "Leistung": "Performance",
  "KI": "AI",
  "{n} Rückfall": "{n} fallback",
  "Live": "Live",
  "Verbindung getrennt": "Disconnected",
  "Offline-fähig · 0 Byte in die Cloud": "Works offline · 0 bytes to the cloud",
  "Sprache": "Language",

  // tabs
  "Übersicht": "Overview",
  "Fälle": "Cases",
  "Helfer": "Helpers",
  "Durchsagen": "Announcements",
  "Fragen": "Questions",
  "Lagemeldung": "Situation report",
  "Austausch": "Exchange",
  "Demo": "Demo",

  // toasts
  "Neuer Fall {code}: {summary}": "New case {code}: {summary}",
  "Gerücht erkannt: {claim}": "Rumour detected: {claim}",
  "Aushang Nr. {n} veröffentlicht": "Notice no. {n} published",
  "Bundle importiert": "Bundle imported",
  "{n} Vorschläge erstellt": "{n} proposals created",
  "Richtigstellung wird übersetzt und ausgehängt": "Correction is being translated and posted",

  // overview panels
  "Offene Fälle · {open} ({critical} kritisch)": "Open cases · {open} ({critical} critical)",
  "Zuteilung rechnen": "Run matching",
  "Keine offenen Fälle.": "No open cases.",
  "Helfer · {free} frei, {busy} im Einsatz": "Helpers · {free} free, {busy} deployed",
  "Auto": "Car",
  "Lagekarte": "Situation map",
  "Lagekarte des Einsatzgebiets": "Situation map of the response area",
  "Lagekarte der Berliner Bezirke": "Situation map of the Berlin districts",
  "Kartenausschnitt": "Map view",
  "Einsatzgebiet": "Response area",
  "Ganz Berlin": "All of Berlin",
  "Bezirksgrenzen": "District boundaries",
  "Zuteilungs-Vorschläge · {n}": "Match proposals · {n}",
  "Keine offenen Vorschläge.": "No open proposals.",
  "Fragen-Radar · {n}/60 min": "Question radar · {n}/60 min",
  "Gerüchte": "Rumours",
  "Keine Gerüchte erkannt.": "No rumours detected.",
  "Stromversorgung": "Power supply",

  // panels.tsx
  "jetzt": "now",
  "simuliert": "simulated",
  "Zuteilen": "Assign",
  "Fertig": "Done",
  "Eskalieren": "Escalate",
  "Bestätigen": "Confirm",
  "Anstieg: {label} · {n} Fragen · ×{factor}": "Spike: {label} · {n} questions · ×{factor}",
  "Noch keine Fragen.": "No questions yet.",
  "Gerücht · {n} Fragen/60 min": "Rumour · {n} questions/60 min",
  "Widerlegt durch Aushang Nr. {n}": "Contradicted by notice no. {n}",
  "Keine bestätigte Information in den Quellen": "No confirmed information in the sources",
  "Richtigstellung aushängen": "Post correction",
  "Verwerfen": "Dismiss",
  "am Netz": "on mains",
  "Modell: {model}": "Model: {model}",
  "Laufzeit Leistung": "Runtime performance",
  "Laufzeit Sparmodus": "Runtime saver",
  "Quelle: {source}": "Source: {source}",
  "Simulation aktiv": "Simulation active",
  "Netzstecker ziehen": "Unplug",
  "Einstecken": "Plug in",
  "Automatik": "Automatic",
  "Sparmodus erzwingen": "Force saver mode",
  "Schätzung": "Estimate",
  "Schaetzung": "Estimate",
  "gemessen": "measured",

  // announce
  "Neue Durchsage": "New announcement",
  "Deutscher Text, z. B. Warme Mahlzeiten ab 20:00 Uhr im Leuchtturm. Bitte eigenen Becher mitbringen.":
    "German text, e.g. Warme Mahlzeiten ab 20:00 Uhr im Leuchtturm. Bitte eigenen Becher mitbringen.",
  "Die Durchsage wird auf Deutsch geschrieben und von dort in alle Sprachen übersetzt.":
    "Write the announcement in German; it is translated from German into every language.",
  "Als Aushang veröffentlichen": "Publish as notice",
  "Übersetzen und vertonen": "Translate and voice",
  "Durchsage {id} · {status}": "Announcement {id} · {status}",
  "Sprachfassungen": "Language versions",
  "Alle abspielen": "Play all",
  "Aushang drucken": "Print notice",
  "Noch keine Durchsage ausgewählt.": "No announcement selected yet.",
  "Qualität prüfen": "Check quality",
  "Rückübersetzung: {text}": "Back-translation: {text}",
  "Abspielen": "Play",

  // report
  "Kopieren": "Copy",
  "Drucken": "Print",
  "Wird erstellt …": "Generating …",
  "Lagemeldung erstellen": "Create situation report",
  "Quelle: KI-Formulierung, Zahlen geprüft": "Source: AI wording, numbers checked",
  "Quelle: Vorlage (KI nicht genutzt)": "Source: template (AI not used)",

  // sync
  "Export (USB-Stick)": "Export (USB stick)",
  "Alle Fälle, Helfer und Aushänge der letzten 72 Stunden, signiert mit dem Bezirksschlüssel.":
    "All cases, helpers and notices from the last 72 hours, signed with the district key.",
  "Bundle herunterladen": "Download bundle",
  "Import von anderem Leuchtturm": "Import from another Leuchtturm",
  "{needs} Fälle · {helpers} Helfer · {notices} Aushänge · {dups} Dubletten · {conflicts} Konflikte":
    "{needs} cases · {helpers} helpers · {notices} notices · {dups} duplicates · {conflicts} conflicts",
  "Dublette: {local} ↔ {peer} · {summary}": "Duplicate: {local} ↔ {peer} · {summary}",

  // demo
  "Demo-Steuerung": "Demo controls",
  "Alle hier erzeugten Daten sind simuliert und in den Listen als „simuliert“ markiert.":
    "All data created here is simulated and marked “simulated” in the lists.",
  "Zurücksetzen": "Reset",
  "Gerüchtewelle": "Rumour wave",
  "Akku fällt": "Battery drops",
  "Akku 80→40 %": "Battery 80→40 %",
  "Steglitz-Bundle": "Steglitz bundle",
  "Bundle bauen": "Build bundle",
  "{label}: fertig": "{label}: done",

  // tables
  "Fälle ({n})": "Cases ({n})",
  "Helfer ({n})": "Helpers ({n})",
  "Code": "Code",
  "Dringlichkeit": "Urgency",
  "Kategorie": "Category",
  "Zusammenfassung": "Summary",
  "Adresse": "Address",
  "Status": "Status",
  "Name": "Name",
  "Fähigkeiten": "Skills",
  "Sprachen": "Languages",
  "Knoten": "Node",
  "ja": "yes",
  "Fragen-Radar · {n} in 60 min": "Question radar · {n} in 60 min",
  "im Anstieg": "rising",
  "Behauptung": "claim",

  // map
  "Keine Straßendaten geladen.": "No street data loaded.",
  "Leuchtturm": "Leuchtturm",
};

/** Codes the Brain sends (urgency, category, status, topic …) → readable labels. */
const CODE_LABELS: Record<StaffLang, Record<string, string>> = {
  de: {
    // urgency
    critical: "KRITISCH", high: "DRINGEND", normal: "NORMAL", low: "NIEDRIG",
    // need categories
    medical_power: "Medizingerät/Strom", medical_urgent: "Akut medizinisch", medication: "Medikamente",
    mobility: "Mobilität", heat: "Wärme", food_water: "Essen/Wasser", child_care: "Kinderbetreuung",
    information: "Information", check_on_person: "Nach Person sehen", other: "Sonstiges",
    // statuses
    open: "offen", assigned: "zugeteilt", in_progress: "in Arbeit", done: "erledigt", cancelled: "storniert",
    available: "verfügbar", busy: "im Einsatz", off: "abgemeldet",
    proposed: "vorgeschlagen", confirmed: "bestätigt", accepted: "angenommen", declined: "abgelehnt",
    new: "neu", acknowledged: "gesehen", corrected: "richtiggestellt", dismissed: "verworfen",
    processing: "in Arbeit", ready: "fertig", failed: "fehlgeschlagen",
    pending: "wartet", text_ready: "Text fertig", audio_ready: "Audio fertig",
    // verdicts
    supported: "bestätigt", contradicted: "widerlegt", unknown: "unklar",
    // radar topics
    water: "Wasser", power_eta: "Strom-Prognose", food: "Essen", medical: "Medizin",
    phone_network: "Mobilfunk", transport: "Verkehr", safety: "Sicherheit", shelter: "Unterkunft",
    money_compensation: "Geld/Entschädigung",
    // skills
    nurse: "Pflege", doctor: "Arzt/Ärztin", first_aid: "Erste Hilfe", driver: "Fahrer/in",
    heavy_lifting: "Tragen", electrician: "Elektrik", translator: "Dolmetschen", elder_care: "Altenpflege",
    // power
    performance: "Leistung", saver: "Sparmodus",
  },
  en: {
    critical: "CRITICAL", high: "URGENT", normal: "NORMAL", low: "LOW",
    medical_power: "Medical device/power", medical_urgent: "Acute medical", medication: "Medication",
    mobility: "Mobility", heat: "Heating", food_water: "Food/water", child_care: "Child care",
    information: "Information", check_on_person: "Check on person", other: "Other",
    open: "open", assigned: "assigned", in_progress: "in progress", done: "done", cancelled: "cancelled",
    available: "available", busy: "deployed", off: "off duty",
    proposed: "proposed", confirmed: "confirmed", accepted: "accepted", declined: "declined",
    new: "new", acknowledged: "acknowledged", corrected: "corrected", dismissed: "dismissed",
    processing: "processing", ready: "ready", failed: "failed",
    pending: "pending", text_ready: "text ready", audio_ready: "audio ready",
    supported: "supported", contradicted: "contradicted", unknown: "unknown",
    water: "Water", power_eta: "Power forecast", food: "Food", medical: "Medical",
    phone_network: "Mobile network", transport: "Transport", safety: "Safety", shelter: "Shelter",
    money_compensation: "Money/compensation",
    nurse: "Nursing", doctor: "Doctor", first_aid: "First aid", driver: "Driver",
    heavy_lifting: "Heavy lifting", electrician: "Electrician", translator: "Interpreter", elder_care: "Elder care",
    performance: "Performance", saver: "Saver mode",
  },
};

type Params = Record<string, string | number | null | undefined>;

function fill(text: string, params?: Params): string {
  if (!params) return text;
  return text.replace(/\{(\w+)\}/g, (_, key: string) => String(params[key] ?? ""));
}

export function translate(lang: StaffLang, key: string, params?: Params): string {
  return fill(lang === "en" ? (EN[key] ?? key) : key, params);
}

/** Label for a code from the Brain; unknown codes are shown as they are. */
export function codeLabel(lang: StaffLang, code: string | null | undefined): string {
  if (!code) return "";
  return CODE_LABELS[lang][code] ?? code;
}

export type StaffI18n = {
  lang: StaffLang;
  setLang: (lang: StaffLang) => void;
  t: (key: string, params?: Params) => string;
  code: (code: string | null | undefined) => string;
};

export function makeStaffI18n(lang: StaffLang, setLang: (lang: StaffLang) => void): StaffI18n {
  return {
    lang,
    setLang,
    t: (key, params) => translate(lang, key, params),
    code: (c) => codeLabel(lang, c),
  };
}

export const StaffI18nContext = createContext<StaffI18n>(makeStaffI18n("de", () => undefined));
export const useStaffI18n = () => useContext(StaffI18nContext);
