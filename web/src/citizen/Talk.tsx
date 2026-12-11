import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useI18n } from "../lib/i18n";
import { canTalk, Conversation, type ConversationView } from "../lib/conversation";
import { GhostButton, PrimaryButton } from "../components/ui";
import { Question } from "./Ask";

export function Talk() {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const session = useRef<Conversation | null>(null);
  const [view, setView] = useState<ConversationView | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const stop = () => session.current?.end();
    const visibility = () => { if (document.hidden) stop(); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") stop(); };
    window.addEventListener("pagehide", stop);
    document.addEventListener("visibilitychange", visibility);
    document.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("pagehide", stop);
      document.removeEventListener("visibilitychange", visibility);
      document.removeEventListener("keydown", escape);
      session.current?.close();
    };
  }, []);

  function start() {
    if (session.current) return;
    setError("");
    try {
      const current = new Conversation(lang, setView, (reason) => {
        session.current = null;
        setView(null);
        setError(reason ?? "");
      });
      session.current = current;
      setView({ phase: "opening" });
      void current.start();
    } catch {
      setError("ask.mic_unavailable");
    }
  }

  if (!canTalk()) return <Question compact />;
  const answer = view?.result;
  const emergency = answer?.suggest_action === "emergency";
  return (
    <section className="border-b-[3px] border-ink" aria-label={t("talk.start")}>
      {!view ? (
        <>
          <PrimaryButton tone="beacon" onClick={start}>
            <span className="flex items-center justify-center gap-3">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
                <rect x="9" y="2" width="6" height="13" rx="3" /><path d="M5 10v2a7 7 0 0014 0v-2M12 19v3M8 22h8" />
              </svg>
              {t("talk.start")}
            </span>
          </PrimaryButton>
          {error && <p role="status" className="p-3">{t(error)}</p>}
        </>
      ) : (
        <div className="space-y-3 bg-paper p-4">
          <div className="flex items-center gap-3" role="status">
            <span aria-hidden className="h-4 w-4 shrink-0 rounded-full bg-beacon motion-safe:animate-pulse" />
            <strong className="text-xl">{t(view.phase === "thinking" ? "ask.thinking" : "talk." + view.phase)}</strong>
          </div>
          <PrimaryButton tone="ink" onClick={() => session.current?.end()}>{t("talk.end")}</PrimaryButton>
          {(view.phase === "speaking" || view.phase === "preparing") && (
            <GhostButton onClick={() => session.current?.interrupt()}>
              {t("talk.interrupt")}
            </GhostButton>
          )}
          {view.draft !== undefined && (
            <p className="border-s-4 border-beacon bg-sheet p-3 text-xl leading-snug [overflow-wrap:anywhere]" aria-live="off">
              <strong>{t("talk.you")} · </strong>
              <bdi>{view.draft.length > 180 ? "…" + view.draft.slice(-180) : view.draft}</bdi>
              <span aria-hidden className="ms-1 inline-block h-5 w-0.5 animate-pulse bg-ink align-middle motion-reduce:animate-none" />
            </p>
          )}
          {view.warning && <p role="alert">{t(view.warning)}</p>}
          {view.simulated && <p className="font-bold">{t("app.simulated")}</p>}
          {view.question && (
            <section aria-label={t("talk.transcript")} className="space-y-2 [overflow-wrap:anywhere]">
              <h2 className="text-sm font-extrabold uppercase tracking-wide text-muted">{t("talk.transcript")}</h2>
              {view.previous && (
                <div className="border-s-4 border-sheet ps-3 text-base leading-snug text-muted">
                  <p className="line-clamp-1"><strong>{t("talk.you")} · </strong><bdi>{view.previous.question}</bdi></p>
                  <p className="line-clamp-2"><strong>{t("app.title")} · </strong><bdi>{view.previous.answer}</bdi></p>
                </div>
              )}
              <div aria-live="polite" className="space-y-2 leading-snug">
                <p className="border-s-4 border-beacon ps-3">
                  <strong>{t("talk.you")} · </strong><bdi>{view.question}</bdi>
                </p>
                {answer && (
                  <div className={emergency ? "border-4 border-alarm p-3" : "border-s-4 border-signal ps-3"}>
                    {emergency && <h3 className="font-bold text-alarm">{t("ask.emergency_title")}</h3>}
                    <p className="whitespace-pre-line"><strong>{t("app.title")} · </strong><bdi>{answer.answer}</bdi></p>
                  </div>
                )}
              </div>
            </section>
          )}
          {answer && (
            <div className="space-y-2">
              {answer.sources.map((s) => <p key={s.id} className="font-bold">{t("ask.sources")}: {s.title}</p>)}
              {(emergency || answer.suggest_action === "report_need") && (
                <PrimaryButton tone="alarm" onClick={() => navigate("/need")}>{t("ask.report_need")}</PrimaryButton>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
