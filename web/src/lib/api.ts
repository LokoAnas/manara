import { enqueue } from "./queue";

export class OfflineError extends Error {
  constructor() {
    super("brain_offline");
  }
}

const online = { value: true };
const listeners = new Set<(ok: boolean) => void>();

export function isOnline() {
  return online.value;
}

export function onConnectionChange(fn: (ok: boolean) => void) {
  listeners.add(fn);
  fn(online.value);
  return () => listeners.delete(fn);
}

function setOnline(value: boolean) {
  if (online.value !== value) {
    online.value = value;
    listeners.forEach((fn) => fn(value));
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  try {
    // Our own cache layer decides what is stale; the browser's heuristic
    // cache would otherwise hide that the Brain is gone.
    const res = await fetch(path, { cache: "no-store", ...init });
    if (!res.ok) {
      const detail = await res.json().catch(() => ({}));
      // 502/503/504 is what nginx on the Pi returns while the Brain is down
      // (and what a dev proxy returns), so it means offline, not "bad request".
      const offline = res.status >= 502 || detail?.error === "brain_offline";
      if (offline) {
        setOnline(false);
        throw new OfflineError();
      }
      setOnline(true);
      throw new Error(detail?.detail?.message ?? detail?.message ?? `HTTP ${res.status}`);
    }
    setOnline(true);
    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof OfflineError) throw err;
    if (err instanceof TypeError) {
      setOnline(false);
      throw new OfflineError();
    }
    throw err;
  }
}

export const api = {
  get: <T>(path: string, pin?: string) =>
    request<T>(path, pin ? { headers: { "X-Staff-Pin": pin } } : undefined),

  post: <T>(path: string, body: unknown, pin?: string) =>
    request<T>(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(pin ? { "X-Staff-Pin": pin } : {}) },
      body: JSON.stringify(body),
    }),

  patch: <T>(path: string, body: unknown, pin?: string) =>
    request<T>(path, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...(pin ? { "X-Staff-Pin": pin } : {}) },
      body: JSON.stringify(body),
    }),

  upload: <T>(path: string, form: FormData, pin?: string) =>
    request<T>(path, { method: "POST", body: form, ...(pin ? { headers: { "X-Staff-Pin": pin } } : {}) }),

  /** Submit, or keep it safe on the phone until the Brain answers again. */
  postOrQueue: async <T>(path: string, body: unknown): Promise<T | "queued"> => {
    try {
      return await api.post<T>(path, body);
    } catch (err) {
      if (err instanceof OfflineError) {
        enqueue(path, body);
        return "queued";
      }
      throw err;
    }
  },
};

export type Notice = {
  id: number;
  number: number;
  kind: "info" | "warning" | "service" | "correction";
  text: string;
  created_at: string;
  audio_url: string | null;
  is_translated: boolean;
  ticker: string;
};

export type Source = {
  id: string;
  type: "notice" | "kb" | "incident";
  title: string;
  snippet: string;
  reliability?: "official_notice" | "verified_guidance" | "simulated_incident";
  source_name?: string;
  source_url?: string;
  /** true for fictional demo incidents; their title starts with the SIMULATED label */
  is_simulated?: boolean;
};

export type AskResult = {
  question_id: number;
  answer: string;
  sources: Source[];
  confidence: number;
  suggest_action: "none" | "report_need" | "ask_staff" | "emergency";
  audio_url: string | null;
};

const NOTICE_CACHE = "lf.notices";

export async function getNotices(lang: string): Promise<{ notices: Notice[]; cached: boolean }> {
  try {
    const data = await api.get<{ notices: Notice[] }>(`/api/notices?lang=${encodeURIComponent(lang)}`);
    try {
      localStorage.setItem(NOTICE_CACHE, JSON.stringify({ lang, notices: data.notices }));
    } catch {
      /* ignore */
    }
    return { notices: data.notices, cached: false };
  } catch (err) {
    if (err instanceof OfflineError) {
      try {
        const raw = JSON.parse(localStorage.getItem(NOTICE_CACHE) ?? "null");
        if (raw?.notices) return { notices: raw.notices as Notice[], cached: true };
      } catch {
        /* ignore */
      }
    }
    throw err;
  }
}
