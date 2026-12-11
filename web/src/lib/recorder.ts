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

  async start(onAutoStop: () => void): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mime = ["audio/webm", "audio/mp4", "audio/ogg"].find((m) => MediaRecorder.isTypeSupported(m));
    this.recorder = new MediaRecorder(this.stream, mime ? { mimeType: mime } : undefined);
    this.chunks = [];
    this.recorder.ondataavailable = (e) => e.data.size > 0 && this.chunks.push(e.data);
    this.recorder.start();
    this.timer = window.setTimeout(onAutoStop, MAX_SECONDS * 1000);
  }

  async stop(): Promise<Recording | null> {
    if (!this.recorder) return null;
    const recorder = this.recorder;
    const done = new Promise<void>((resolve) => {
      recorder.onstop = () => resolve();
    });
    recorder.stop();
    await done;
    if (this.timer) window.clearTimeout(this.timer);
    this.stream?.getTracks().forEach((t) => t.stop());
    this.recorder = null;
    const type = recorder.mimeType || "audio/webm";
    const ext = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
    const blob = new Blob(this.chunks, { type });
    return blob.size > 0 ? { blob, filename: `aufnahme.${ext}` } : null;
  }
}

export async function transcribe(recording: Recording, lang: string): Promise<string> {
  const form = new FormData();
  form.append("file", recording.blob, recording.filename);
  form.append("lang", lang);
  const res = await fetch("/api/audio", { method: "POST", body: form });
  if (!res.ok) throw new Error("stt_failed");
  const data = (await res.json()) as { transcript: string };
  return data.transcript;
}
