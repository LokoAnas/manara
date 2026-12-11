import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { OfflineError, request, type AskResult } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { InlineRecorder, recorderLevel, transcribe, type Recording } from "../lib/recorder";
import { GhostButton, PrimaryButton, inputClass } from "../components/ui";
import { Shell } from "../components/Shell";
import { SpokenAnswer } from "./SpokenAnswer";

export function Ask() {
  const { t, lang } = useI18n();
  return (
    <Shell title={t("ask.title")} back>
      <Question key={lang} />
    </Shell>
  );
}

type Phase = "idle" | "opening" | "listening" | "transcribing" | "editing" | "asking";

export function Question({ compact = false }: { compact?: boolean }) {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [phase, setPhase] = useState<Phase>("idle");
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [voice, setVoice] = useState<"typed" | "live" | "demo">("typed");
  const [fileOnly, setFileOnly] = useState(false);
  const recorder = useRef<InlineRecorder | null>(null);
  const pending = useRef<AbortController | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const inline = !fileOnly && recorderLevel() === "inline";
  const collapsed = compact && phase === "idle";
  const busy = phase === "opening" || phase === "transcribing" || phase === "asking";

  function cancel() {
    pending.current?.abort();
    recorder.current?.cancel();
    recorder.current = null;
  }

  useEffect(() => {
    window.addEventListener("pagehide", cancel);
    return () => {
      window.removeEventListener("pagehide", cancel);
      cancel();
    };
  }, []);

  function reset() {
    cancel();
    setResult(null);
    setText("");
    setError("");
    setVoice("typed");
    setPhase("idle");
  }

  async function send() {
    const job = new AbortController();
    pending.current = job;
    setError("");
    setPhase("asking");
    try {
      const answer = await request<AskResult>("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text.trim(), lang }),
        signal: job.signal,
      });
      if (!job.signal.aborted) setResult(answer);
    } catch (err) {
      if (!job.signal.aborted) setError(t(err instanceof OfflineError ? "common.offline" : "common.retry"));
    } finally {
      if (!job.signal.aborted) setPhase("editing");
    }
  }

  async function processRecording(recording: Recording | Promise<Recording | null>) {
    const job = new AbortController();
    pending.current = job;
    setPhase("transcribing");
    setError("");
    try {
      const audio = await recording;
      if (!audio || job.signal.aborted) throw new Error("empty");
      const data = await transcribe(audio, lang, job.signal);
      const transcript = data.transcript.trim();
      if (!transcript) throw new Error("empty");
      if (!job.signal.aborted) {
        setText((draft) => [draft.trim(), transcript].filter(Boolean).join(" "));
        setVoice(data.simulated ? "demo" : "live");
      }
    } catch {
      if (!job.signal.aborted) setError(t("talk.failed"));
    } finally {
      if (!job.signal.aborted) setPhase("editing");
    }
  }

  async function toggle() {
    if (!inline) {
      fileInput.current?.click();
      return;
    }
    if (recorder.current) {
      const current = recorder.current;
      recorder.current = null;
      await processRecording(current.stop());
      return;
    }
    const current = new InlineRecorder();
    recorder.current = current;
    setPhase("opening");
    setError("");
    try {
      await current.start(() => {
        if (recorder.current === current) void toggle();
      });
      if (recorder.current === current) setPhase("listening");
    } catch {
      if (recorder.current !== current) return;
      recorder.current = null;
      setFileOnly(true);
      setError(t("ask.mic_unavailable"));
      setPhase("editing");
    }
  }

  const emergency = result?.suggest_action === "emergency";
  const label = phase === "listening" ? t("ask.listening")
    : busy ? t(phase === "asking" ? "ask.thinking" : "talk." + phase)
    : inline ? t("ask.mic") : t("ask.record_file");

  return (
    <section aria-label={t("ask.mic")} className={collapsed ? "border-b-[3px] border-ink" : "space-y-3 p-4"}>
      {voice === "demo" && <p className="font-bold text-muted">{t("app.simulated")}</p>}
      {result ? (
        <>
          <div role="status" className={emergency ? "border-[6px] border-alarm bg-paper p-4" : "border-[3px] border-ink bg-paper p-4"}>
            {emergency && <h2 className="text-2xl text-alarm">⚠ {t("ask.emergency_title")}</h2>}
            <p className="whitespace-pre-line text-xl leading-snug">{result.answer}</p>
            {result.sources.length > 0 && (
              <ul className="mt-3 flex flex-wrap gap-2">
                {result.sources.map((s) =>
                  s.type === "incident" ? (
                    // fictional demo incident: the title carries the SIMULATED label
                    <li key={s.id} className="rounded-[var(--radius-chip)] border-2 border-dashed border-alarm px-2 py-1 text-base font-bold text-alarm">
                      ⚠ {s.title}
                    </li>
                  ) : (
                    <li key={s.id} className="rounded-[var(--radius-chip)] border-2 border-ink px-2 py-1 text-base font-bold">
                      {t("ask.sources")}: {s.title}
                      {s.source_name ? <span className="block text-sm font-normal">{s.source_name}</span> : null}
                    </li>
                  ),
                )}
              </ul>
            )}
          </div>
          <SpokenAnswer result={result} autoPlay={voice !== "typed"} />
          {(emergency || result.suggest_action === "report_need") && (
            <PrimaryButton tone="alarm" onClick={() => navigate("/need")}>{t("ask.report_need")}</PrimaryButton>
          )}
          <PrimaryButton tone="ink" onClick={reset}>{t("ask.again")}</PrimaryButton>
        </>
      ) : (
        <>
          <PrimaryButton tone={phase === "listening" ? "ink" : "beacon"} disabled={busy} onClick={() => void toggle()}>
            <span className="flex items-center justify-center gap-3" aria-live="polite">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
                {phase === "listening" ? <rect x="5" y="5" width="14" height="14" fill="currentColor" /> :
                  <><rect x="9" y="2" width="6" height="13" rx="3" /><path d="M5 10v2a7 7 0 0014 0v-2M12 19v3M8 22h8" /></>}
              </svg>
              {label}
            </span>
          </PrimaryButton>
          <input ref={fileInput} type="file" accept="audio/*" capture hidden onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) void processRecording({ blob: file, filename: file.name });
          }} />
          {error && <p role="alert" className="border-[3px] border-alarm bg-paper p-3 font-bold">{error}</p>}
          {!collapsed && phase !== "listening" && !busy && (
            <>
              <textarea aria-label={t("ask.title")} className={inputClass + " min-h-[110px]"}
                placeholder={t("ask.placeholder")} value={text} onChange={(e) => setText(e.target.value)} />
              <PrimaryButton onClick={() => void send()} disabled={!text.trim()} tone="ink">{t("ask.send")}</PrimaryButton>
            </>
          )}
          {!collapsed && (compact || busy || phase === "listening") && (
            <GhostButton onClick={reset}>{t("talk.cancel")}</GhostButton>
          )}
        </>
      )}
    </section>
  );
}
