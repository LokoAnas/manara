import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { onConnectionChange } from "../lib/api";
import { onQueueChange } from "../lib/queue";
import { useI18n } from "../lib/i18n";

/**
 * The frame every citizen screen sits in: the beam (alive/offline), a black
 * title bar, and the emergency line that never scrolls away.
 */
export function Shell({
  title,
  children,
  back,
  footer = true,
}: {
  title?: string;
  children: ReactNode;
  back?: boolean;
  footer?: boolean;
}) {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [online, setOnline] = useState(true);
  const [queued, setQueued] = useState(0);

  useEffect(() => onConnectionChange(setOnline) as unknown as () => void, []);
  useEffect(() => onQueueChange((items) => setQueued(items.length)) as unknown as () => void, []);

  return (
    <div className="mx-auto flex min-h-full w-full max-w-[560px] flex-col bg-sheet">
      <div className="beam h-[6px]" data-offline={!online} aria-hidden />

      <header className="flex items-center gap-3 bg-ink px-4 py-3 text-white">
        {back ? (
          <button
            onClick={() => navigate(-1)}
            className="-ms-2 flex min-h-[44px] min-w-[44px] items-center gap-1 px-2 font-bold"
            aria-label={t("common.back")}
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden>
              <path d="M15 5l-7 7 7 7" stroke="currentColor" strokeWidth="2.5" strokeLinecap="square" />
            </svg>
            {t("common.back")}
          </button>
        ) : (
          <span className="text-xl font-extrabold tracking-tight">
            {t("app.title")}
          </span>
        )}
        {title ? <span className="ms-auto truncate text-lg font-bold">{title}</span> : null}
        {!title && !back ? (
          <button
            className="ms-auto min-h-[44px] px-2 text-base font-bold text-beacon"
            onClick={() => navigate("/language")}
          >
            {lang.toUpperCase()}
          </button>
        ) : null}
      </header>

      {!online ? (
        <p className="border-b-[3px] border-ink bg-beacon px-4 py-2 text-base font-bold">
          {t("common.offline")}
        </p>
      ) : null}
      {queued > 0 ? (
        <p className="border-b-[3px] border-ink bg-paper px-4 py-2 text-base font-bold">
          {t("common.queued")} ({queued})
        </p>
      ) : null}

      <main className="flex-1">{children}</main>

      {footer ? (
        <footer className="sticky bottom-0 border-t-[3px] border-beacon bg-ink px-4 py-3 text-base font-bold text-beacon">
          {t("home.emergency_footer")}
        </footer>
      ) : null}
    </div>
  );
}
