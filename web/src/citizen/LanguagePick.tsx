import { useNavigate } from "react-router-dom";

import { LANGS, useI18n } from "../lib/i18n";

export function LanguagePick() {
  const { setLang, t } = useI18n();
  const navigate = useNavigate();

  return (
    <div className="mx-auto flex min-h-full w-full max-w-[560px] flex-col bg-sheet">
      <div className="beam h-[6px]" aria-hidden />
      <div className="bg-ink px-4 pt-6 pb-7 text-white">
        <h1 className="text-3xl">Leuchtfeuer</h1>
        <p className="mt-1 text-beacon">Katastrophenschutz-Leuchtturm</p>
      </div>
      <p className="border-b-[3px] border-ink bg-paper px-4 py-3 text-lg font-bold">
        {t("lang.pick", "Sprache wählen · Choose your language")}
      </p>
      <ul className="flex-1">
        {LANGS.map((l) => (
          <li key={l.code}>
            <button
              className="band flex items-center gap-4"
              dir={l.dir}
              onClick={() => {
                setLang(l.code);
                navigate("/");
              }}
            >
              <span className="stripe" style={{ background: "var(--color-signal)" }} aria-hidden />
              <span className="text-2xl font-extrabold">{l.native}</span>
              <span className="ms-auto pe-2 font-bold text-muted">{l.code.toUpperCase()}</span>
            </button>
          </li>
        ))}
      </ul>
      <footer className="border-t-[3px] border-beacon bg-ink px-4 py-3 text-base font-bold text-beacon">
        Notfall? Sofort am Tresen melden. 112.
      </footer>
    </div>
  );
}
