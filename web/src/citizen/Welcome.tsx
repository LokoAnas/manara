import { useNavigate } from "react-router-dom";

import { LANGS } from "../lib/i18n";

const GREETING: Record<string, string> = {
  de: "Sie sind mit dem Notfall-Netz des Leuchtturms verbunden.",
  en: "You are connected to the emergency network of the Leuchtturm.",
  ar: "أنت متصل بشبكة الطوارئ الخاصة بمركز الحماية المدنية.",
  tr: "Leuchtturm'un acil durum ağına bağlandınız.",
  uk: "Ви підключені до аварійної мережі центру.",
  ru: "Вы подключены к аварийной сети центра.",
  pl: "Jesteś połączony z siecią awaryjną punktu pomocy.",
};

const VOICE_HINT: Record<string, string> = {
  de: "Für Sprachaufnahme: auf „Fertig“ tippen, dann im Browser 10.42.0.1 öffnen.",
  en: "For voice: tap “Done”, then open 10.42.0.1 in your browser.",
  ar: "للتسجيل الصوتي: اضغط «تم» ثم افتح 10.42.0.1 في المتصفح.",
};

/** Captive-portal landing page. Must work inside the sign-in mini browser,
 *  which may have no localStorage — so it holds no state at all. */
export function Welcome() {
  const navigate = useNavigate();
  return (
    <div className="mx-auto min-h-full w-full max-w-[560px] bg-sheet">
      <div className="beam h-[6px]" aria-hidden />
      <div className="bg-ink px-4 py-8 text-center text-white">
        <svg width="64" height="64" viewBox="0 0 32 32" className="mx-auto" aria-hidden>
          <path d="M16 3 L22 28 H10 Z" fill="#FFB000" />
          <circle cx="16" cy="7" r="4" fill="#fff" />
          <path d="M2 7h7M23 7h7" stroke="#FFB000" strokeWidth="2" />
        </svg>
        <h1 className="mt-3 text-3xl">Leuchtfeuer</h1>
        <p className="mt-1 text-beacon">Rathaus Zehlendorf</p>
      </div>

      <button
        className="w-full border-y-[3px] border-ink bg-beacon px-4 py-5 text-2xl font-extrabold"
        onClick={() => navigate("/")}
      >
        Leuchtfeuer öffnen · Open
      </button>

      <ul className="divide-y-[3px] divide-ink border-b-[3px] border-ink">
        {LANGS.filter((l) => l.code !== "de-LS").map((l) => (
          <li key={l.code} dir={l.dir} className="bg-paper px-4 py-3">
            <p className="text-base font-bold text-muted">{l.native}</p>
            <p className="text-lg leading-snug">{GREETING[l.code] ?? GREETING.en}</p>
          </li>
        ))}
      </ul>

      <div className="space-y-2 p-4">
        {["de", "en", "ar"].map((code) => (
          <p key={code} dir={code === "ar" ? "rtl" : "ltr"} className="text-base font-bold">
            {VOICE_HINT[code]}
          </p>
        ))}
      </div>

      <footer className="border-t-[3px] border-beacon bg-ink px-4 py-3 text-base font-bold text-beacon">
        Notfall? Sofort am Tresen melden. 112.
      </footer>
    </div>
  );
}
