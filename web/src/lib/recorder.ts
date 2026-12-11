/**
 * Voice input with three fallback levels (PLAN WP10).
 *  1. getUserMedia + MediaRecorder  (needs a secure origin)
 *  2. <input type="file" accept="audio/*" capture>  (phone's own recorder)
 *  3. text only
 * http://10.42.0.1 is not a secure origin, so level 2 is the normal case on
 * the demo network unless the Chrome flag is set on the phone.
 */
export type RecorderLevel = "inline" | "file" | "none";

export function recorderLevel(): RecorderLevel {
  const secure = typeof window !== "undefined" && window.isSecureContext;
  const hasRecorder = typeof MediaRecorder !== "undefined";
  const hasMedia = !!navigator.mediaDevices?.getUserMedia;
  if (secure && hasRecorder && hasMedia) return "inline";
  if (typeof document !== "undefined") return "file";
  return "none";
}

export const MAX_SECONDS = 30;

export type Recording = { blob: Blob; filename: string };

export class InlineRecorder {
  private recorder: MediaRecorder | null = null;
  private chunks: BlobPart[] = [];
  private stream: MediaStream | null = null;
  private timer: number | null = null;

  private cancelled = false;

  cancel() {
    this.cancelled = true;
    if (this.timer !== null) window.clearTimeout(this.timer);
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
  }

  async start(onAutoStop: () => void) {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (this.cancelled) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    this.stream = stream;
    try {
      const mimeType = ["audio/webm", "audio/mp4", "audio/ogg"].find((m) => MediaRecorder.isTypeSupported?.(m));
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      this.recorder = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size) this.chunks.push(event.data);
      };
      recorder.onstop = () => {
        if (!this.cancelled) onAutoStop();
      };
      recorder.start();
      this.timer = window.setTimeout(onAutoStop, MAX_SECONDS * 1000);
    } catch (error) {
      this.cancel();
      throw error;
    }
  }

  async stop(): Promise<Recording | null> {
    const recorder = this.recorder;
    if (!recorder) return null;
    this.recorder = null;
    if (this.timer !== null) window.clearTimeout(this.timer);
    try {
      if (recorder.state !== "inactive") {
        await new Promise<void>((resolve) => {
          recorder.onstop = () => resolve();
          recorder.stop();
        });
      }
      const type = recorder.mimeType || "audio/webm";
      const ext = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
      const blob = new Blob(this.chunks, { type });
      return blob.size > 0 ? { blob, filename: "recording." + ext } : null;
    } finally {
      this.cancel();
    }
  }
}

export async function transcribe(recording: Recording, lang: string, signal?: AbortSignal, partial = false) {
  const form = new FormData();
  form.append("file", recording.blob, recording.filename);
  form.append("lang", lang);
  if (partial) form.append("partial", "true");
  const res = await fetch("/api/audio", { method: "POST", body: form, signal });
  if (!res.ok) throw new Error("stt_failed");
  return (await res.json()) as { transcript: string; simulated?: boolean };
}
