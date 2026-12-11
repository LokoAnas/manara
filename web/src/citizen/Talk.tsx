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
          {["voice", "speaking", "preparing"].includes(view.phase) && (
            <GhostButton onClick={() => session.current?.interrupt()}>
              {t(view.phase === "voice" ? "ask.send" : "talk.interrupt")}
            </GhostButton>
          )}
          {view.warning && <p role="alert">{t(view.warning)}</p>}
          {view.simulated && <p className="font-bold">{t("app.simulated")}</p>}
          {view.question && <p className="border-s-4 border-beacon ps-3 text-muted">{view.question}</p>}
          {answer && (
            <div className={emergency ? "border-4 border-alarm p-3" : "space-y-2"}>
              {emergency && <h2 className="text-alarm">{t("ask.emergency_title")}</h2>}
              <p className="whitespace-pre-line text-xl leading-snug">{answer.answer}</p>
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
