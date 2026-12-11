import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api, OfflineError, type AskResult } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { InlineRecorder, recorderLevel, transcribe, type Recording } from "../lib/recorder";
import { AudioButton, PrimaryButton, Spinner, inputClass } from "../components/ui";
import { Shell } from "../components/Shell";

export function Ask() {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AskResult | null>(null);
  const [audio, setAudio] = useState<string | null>(null);
  const recorder = useRef(new InlineRecorder());
  const fileInput = useRef<HTMLInputElement>(null);
  const level = recorderLevel();

  const pollAudio = (questionId: number) => {
    let tries = 0;
    const timer = setInterval(async () => {
      tries += 1;
      try {
        const data = await api.get<{ audio_url: string | null }>(`/api/ask/${questionId}/audio`);
        if (data.audio_url) {
          setAudio(data.audio_url);
          clearInterval(timer);
        }
      } catch {
        clearInterval(timer);
      }
      if (tries >= 10) clearInterval(timer);
    }, 1500);
  };

  const send = async (question: string) => {
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    setAudio(null);
    try {
      const data = await api.post<AskResult>("/api/ask", { text: question, lang });
      setResult(data);
      if (data.audio_url) setAudio(data.audio_url);
      else pollAudio(data.question_id);
    } catch (err) {
      setError(err instanceof OfflineError ? t("common.offline") : (err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const useRecording = async (recording: Recording) => {
    setBusy(true);
    try {
      const transcript = await transcribe(recording, lang);
      setText(transcript);
      await send(transcript);
    } catch {
      setError(t("ask.mic_unavailable"));
    } finally {
      setBusy(false);
    }
  };

  const toggleRecording = async () => {
    if (listening) {
      setListening(false);
      const recording = await recorder.current.stop();
      if (recording) await useRecording(recording);
      return;
    }
    try {
      await recorder.current.start(() => void toggleRecording());
      setListening(true);
    } catch {
      setError(t("ask.mic_unavailable"));
    }
  };

  const emergency = result?.suggest_action === "emergency";

  return (
    <Shell title={t("ask.title")} back>
      <div className="space-y-4 p-4">
        {!result ? (
          <>
            <textarea
              className={`${inputClass} min-h-[140px]`}
              placeholder={t("ask.placeholder")}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <div className="grid gap-3">
              <PrimaryButton onClick={() => void send(text)} disabled={busy || !text.trim()} tone="ink">
                {busy ? t("ask.thinking") : t("ask.send")}
              </PrimaryButton>

              {level === "inline" ? (
                <PrimaryButton onClick={() => void toggleRecording()} tone="beacon">
                  {listening ? t("ask.listening") : `🎤 ${t("ask.mic")}`}
                </PrimaryButton>
              ) : level === "file" ? (
                <>
                  <PrimaryButton onClick={() => fileInput.current?.click()} tone="beacon">
                    🎤 {t("ask.record_file")}
                  </PrimaryButton>
                  <input
                    ref={fileInput}
                    type="file"
                    accept="audio/*"
                    capture
                    className="hidden"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) void useRecording({ blob: file, filename: file.name });
                    }}
                  />
                </>
              ) : null}
            </div>
            {busy ? <Spinner label={t("ask.thinking")} /> : null}
            {error ? <p className="border-[3px] border-alarm bg-paper p-3 font-bold">{error}</p> : null}
          </>
        ) : (
          <>
            {emergency ? (
              <div className="border-[6px] border-alarm bg-paper p-4">
                <h2 className="text-2xl text-alarm">⚠ {t("ask.emergency_title")}</h2>
                <p className="mt-2 text-xl font-bold leading-snug">{result.answer}</p>
              </div>
            ) : (
              <div className="border-[3px] border-ink bg-paper p-4">
                <p className="whitespace-pre-line text-xl leading-snug">{result.answer}</p>
                {result.sources.length > 0 ? (
                  <ul className="mt-3 flex flex-wrap gap-2">
                    {result.sources.map((s) =>
                      s.type === "incident" ? (
                        // fictional demo incident: the title carries the SIMULATED label
                        <li
                          key={s.id}
                          className="rounded-[var(--radius-chip)] border-2 border-dashed border-alarm px-2 py-1 text-base font-bold text-alarm"
                        >
                          ⚠ {s.title}
                        </li>
                      ) : (
                        <li
                          key={s.id}
                          className="rounded-[var(--radius-chip)] border-2 border-ink px-2 py-1 text-base font-bold"
                        >
                          {t("ask.sources")}: {s.title}
                          {s.source_name ? (
                            <span className="block text-sm font-normal">{s.source_name}</span>
                          ) : null}
                        </li>
                      ),
                    )}
                  </ul>
                ) : null}
                <div className="mt-3">
                  <AudioButton src={audio} label={t("ask.play")} />
                </div>
              </div>
            )}

            <div className="grid gap-3">
              {result.suggest_action === "report_need" || emergency ? (
                <PrimaryButton tone="alarm" onClick={() => navigate("/need")}>
                  {t("ask.report_need")}
                </PrimaryButton>
              ) : null}
              <PrimaryButton
                tone="ink"
                onClick={() => {
                  setResult(null);
                  setText("");
                  setAudio(null);
                }}
              >
                {t("ask.again")}
              </PrimaryButton>
            </div>
          </>
        )}
      </div>
    </Shell>
  );
}
