import { request, type AskResult } from "./api";
import { transcribe } from "./recorder";
import { wav } from "./turnAudio";

type Turn = { question: string; answer: string };
export type ConversationView = {
  phase: "opening" | "listening" | "voice" | "transcribing" | "thinking" | "preparing" | "speaking";
  previous?: Turn;
  question?: string;
  result?: AskResult;
  simulated?: boolean;
  warning?: string;
};

export function canTalk() {
  return window.isSecureContext && !!navigator.mediaDevices?.getUserMedia
    && !!window.AudioContext && !!window.AudioWorkletNode;
}

export class Conversation {
  private view: ConversationView = { phase: "opening" };
  private context = new AudioContext({ sampleRate: 16000 });
  private stream?: MediaStream;
  private capture?: AudioWorkletNode;
  private player?: AudioBufferSourceNode;
  private job = new AbortController();
  private timer?: number;
  private history: Turn[] = [];
  private closed = false;
  private lang: string;
  private update: (view: ConversationView) => void;
  private exit: (reason?: string) => void;

  constructor(lang: string, update: (view: ConversationView) => void, exit: (reason?: string) => void) {
    this.lang = lang;
    this.update = update;
    this.exit = exit;
  }

  private show(patch: Partial<ConversationView>) {
    if (this.closed) return;
    this.view = { ...this.view, ...patch };
    this.update(this.view);
  }

  async start() {
    try {
      await this.context.resume();
      if (this.closed) return;
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      });
      if (this.closed) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      this.stream = stream;
      stream.getAudioTracks()[0].onended = () => this.end("ask.mic_unavailable");
      await this.context.audioWorklet.addModule("/turn-capture.js");
      if (this.closed) return;
      const capture = new AudioWorkletNode(this.context, "turn-capture");
      this.capture = capture;
      capture.onprocessorerror = () => this.end("talk.failed");
      this.context.createMediaStreamSource(stream).connect(capture);
      capture.connect(this.context.destination); // Worklet output is silent.
      capture.port.onmessage = ({ data }) => {
        if (this.closed) return;
        if (data === "voice") {
          window.clearTimeout(this.timer);
          this.stopPlayback();
          this.show({ phase: "voice", warning: undefined });
        } else if (data instanceof Float32Array) {
          void this.turn(data);
        }
      };
      this.listen();
    } catch {
      this.end("ask.mic_unavailable");
    }
  }

  private listen(warning?: string) {
    if (this.closed) return;
    this.capture?.port.postMessage("listening");
    this.show({ phase: "listening", warning });
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => this.end("talk.idle"), 60000);
  }

  private stopPlayback() {
    if (!this.player) return;
    this.player.onended = null;
    this.player.stop();
    this.player.disconnect();
    this.player = undefined;
  }

  interrupt() {
    if (this.view.phase === "speaking" || this.view.phase === "preparing") {
      this.job.abort();
      this.stopPlayback();
      this.listen();
    }
  }

  private async turn(samples: Float32Array) {
    this.job.abort();
    this.job = new AbortController();
    const { signal } = this.job;
    this.show({ phase: "transcribing" });
    const limit = window.setTimeout(() => {
      this.job.abort();
      this.listen("common.retry");
    }, 90000);
    try {
      const data = await transcribe(wav(samples, this.context.sampleRate), this.lang, signal);
      if (signal.aborted) return;
      const question = data.transcript.trim();
      if (!question) return this.listen("talk.failed");
      this.show({
        phase: "thinking", question, simulated: data.simulated,
        previous: this.history[this.history.length - 1], result: undefined,
      });
      const result = await request<AskResult>("/api/ask", {
        method: "POST", signal, headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: question, lang: this.lang, history: this.history }),
      });
      if (signal.aborted) return;
      this.history = [...this.history, { question: question.slice(0, 1200), answer: result.answer.slice(0, 1600) }].slice(-4);
      this.show({ phase: "preparing", result });
      let url = result.audio_url;
      for (let i = 0; !url && i < 45; i++) {
        if (i) await new Promise((resolve) => window.setTimeout(resolve, i < 6 ? 250 : 1000));
        if (signal.aborted) return;
        const status = await request<{ audio_url: string | null }>("/api/ask/" + result.question_id + "/audio", { signal });
        url = status.audio_url;
      }
      if (!url) throw new Error("Missing speech");
      const res = await fetch(url, { signal });
      if (!res.ok) throw new Error("Audio unavailable");
      const buffer = await this.context.decodeAudioData(await res.arrayBuffer());
      if (signal.aborted) return;
      const player = this.context.createBufferSource();
      this.player = player;
      player.buffer = buffer;
      player.connect(this.context.destination);
      player.onended = () => {
        if (this.player !== player) return;
        this.player = undefined;
        player.disconnect();
        this.listen();
      };
      player.start();
      this.capture?.port.postMessage("speaking");
      this.show({ phase: "speaking" });
    } catch {
      if (!signal.aborted) this.listen(this.view.phase === "preparing" ? "talk.unavailable"
        : this.view.phase === "transcribing" ? "talk.failed" : "common.retry");
    } finally {
      window.clearTimeout(limit);
    }
  }

  end(reason?: string) {
    if (this.closed) return;
    this.close();
    this.exit(reason);
  }

  close() {
    this.closed = true;
    window.clearTimeout(this.timer);
    this.job.abort();
    this.stopPlayback();
    this.capture?.port.close();
    this.capture?.disconnect();
    this.stream?.getTracks().forEach((track) => track.stop());
    this.history = [];
    if (this.context.state !== "closed") void this.context.close().catch(() => undefined);
  }
}
