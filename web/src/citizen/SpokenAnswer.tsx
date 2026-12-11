import { useEffect, useRef, useState } from "react";
import { request, type AskResult } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { GhostButton } from "../components/ui";

export function SpokenAnswer({ result, autoPlay }: { result: AskResult; autoPlay: boolean }) {
  const { t } = useI18n();
  const audio = useRef<HTMLAudioElement>(null);
  const [phase, setPhase] = useState<"waiting" | "ready" | "playing" | "unavailable">("waiting");

  useEffect(() => {
    const player = audio.current!;
    const job = new AbortController();
    let timer: number | undefined;
    let attempts = 0;
    async function load() {
      try {
        const url = result.audio_url ?? (await request<{ audio_url: string | null }>(
          "/api/ask/" + result.question_id + "/audio", { signal: job.signal },
        )).audio_url;
        if (job.signal.aborted) return;
        if (!url) {
          if (++attempts < 30) timer = window.setTimeout(load, 1000);
          else setPhase("unavailable");
          return;
        }
        player.src = url;
        setPhase("ready");
        // Some mobile browsers require another tap after an asynchronous request.
        if (autoPlay) await player.play().catch(() => undefined);
      } catch {
        if (!job.signal.aborted) setPhase("unavailable");
      }
    }
    void load();
    return () => {
      job.abort();
      window.clearTimeout(timer);
      player.pause();
      player.removeAttribute("src");
      player.load();
    };
  }, [autoPlay, result]);

  return (
    <div aria-live="polite">
      <audio ref={audio} onPlaying={() => setPhase("playing")} onEnded={() => setPhase("ready")}
        onError={() => setPhase("unavailable")} onPause={() => setPhase((p) => p === "playing" ? "ready" : p)} />
      {phase === "unavailable" ? <p>{t("talk.unavailable")}</p> :
        phase === "waiting" ? <p>{t("talk.preparing")}</p> :
          <GhostButton onClick={() => {
            const player = audio.current!;
            if (player.paused) void player.play().catch(() => setPhase("unavailable"));
            else {
              player.pause();
              player.currentTime = 0;
            }
          }}>{t(phase === "playing" ? "talk.stop" : "ask.play")}</GhostButton>}
    </div>
  );
}
