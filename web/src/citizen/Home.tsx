import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { getNotices, type Notice } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { Question } from "./Ask";
import { Band } from "../components/ui";
import { Shell } from "../components/Shell";

export function Home() {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [latest, setLatest] = useState<Notice | null>(null);

  useEffect(() => {
    let alive = true;
    getNotices(lang)
      .then((data) => alive && setLatest(data.notices[0] ?? null))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [lang]);

  return (
    <Shell>
      {latest ? (
        <button
          className="block w-full border-b-[3px] border-ink bg-beacon px-4 py-3 text-start"
          onClick={() => navigate("/notices")}
        >
          <span className="text-sm font-extrabold uppercase tracking-wide">
            {t("home.notice")} · {t("notices.number")} {latest.number}
          </span>
          <span className="mt-1 block text-lg font-bold leading-snug">{latest.ticker}</span>
        </button>
      ) : null}

      <Question key={lang} compact />

      <nav>
        <Band
          stripe="var(--color-beacon)"
          title={t("home.ask")}
          sub={t("home.ask_sub")}
          onClick={() => navigate("/ask")}
          icon={
            <svg width="34" height="34" viewBox="0 0 24 24" fill="none" aria-hidden>
              <path d="M12 3a7 7 0 017 7c0 4-3 5-3 8H8c0-3-3-4-3-8a7 7 0 017-7z" stroke="currentColor" strokeWidth="2" />
              <path d="M9 21h6" stroke="currentColor" strokeWidth="2.5" />
            </svg>
          }
        />
        <Band
          stripe="var(--color-alarm)"
          title={t("home.need_help")}
          sub={t("home.need_help_sub")}
          onClick={() => navigate("/need")}
          icon={
            <svg width="34" height="34" viewBox="0 0 24 24" fill="none" aria-hidden>
              <path d="M12 3l9 16H3l9-16z" stroke="currentColor" strokeWidth="2" />
              <path d="M12 9v5M12 16.5v.6" stroke="currentColor" strokeWidth="2.5" />
            </svg>
          }
        />
        <Band
          stripe="var(--color-signal)"
          title={t("home.want_help")}
          sub={t("home.want_help_sub")}
          onClick={() => navigate("/helper")}
          icon={
            <svg width="34" height="34" viewBox="0 0 24 24" fill="none" aria-hidden>
              <circle cx="9" cy="8" r="3" stroke="currentColor" strokeWidth="2" />
              <path d="M3 20c0-3.3 2.7-5 6-5s6 1.7 6 5" stroke="currentColor" strokeWidth="2" />
              <path d="M18 7v6M15 10h6" stroke="currentColor" strokeWidth="2.5" />
            </svg>
          }
        />
      </nav>

      <div className="grid grid-cols-2 gap-[3px] border-b-[3px] border-ink bg-ink">
        <button className="min-h-[64px] bg-paper px-3 py-3 font-bold" onClick={() => navigate("/notices")}>
          {t("home.notices")}
        </button>
        <button className="min-h-[64px] bg-paper px-3 py-3 font-bold" onClick={() => navigate("/info")}>
          {t("home.info")}
        </button>
      </div>
    </Shell>
  );
}
