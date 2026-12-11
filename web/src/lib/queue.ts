/**
 * Offline queue. When the Brain is unreachable a submitted need or helper
 * sign-up is kept in localStorage and retried every 10 s, so nobody has to
 * fill the form twice.
 */
export type QueuedItem = {
  id: string;
  path: string;
  body: unknown;
  created: number;
  tries: number;
};

const KEY = "lf.queue";
const listeners = new Set<(items: QueuedItem[]) => void>();

export function readQueue(): QueuedItem[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "[]") as QueuedItem[];
  } catch {
    return [];
  }
}

function writeQueue(items: QueuedItem[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(items));
  } catch {
    /* ignore: the queue is a convenience, not a guarantee */
  }
  listeners.forEach((fn) => fn(items));
}

export function enqueue(path: string, body: unknown): QueuedItem {
  const item: QueuedItem = {
    id: Math.random().toString(36).slice(2),
    path,
    body,
    created: Date.now(),
    tries: 0,
  };
  writeQueue([...readQueue(), item]);
  return item;
}

export function onQueueChange(fn: (items: QueuedItem[]) => void) {
  listeners.add(fn);
  fn(readQueue());
  return () => listeners.delete(fn);
}

export async function flushQueue(): Promise<number> {
  const items = readQueue();
  if (items.length === 0) return 0;
  const left: QueuedItem[] = [];
  let sent = 0;
  for (const item of items) {
    try {
      const res = await fetch(item.path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(item.body),
      });
      if (res.ok) sent += 1;
      else if (res.status >= 500) left.push({ ...item, tries: item.tries + 1 });
      // 4xx means the Brain rejected it for good; retrying will not help
    } catch {
      left.push({ ...item, tries: item.tries + 1 });
    }
  }
  writeQueue(left);
  return sent;
}

export function startQueueWorker(intervalMs = 10000) {
  const timer = setInterval(() => {
    void flushQueue();
  }, intervalMs);
  window.addEventListener("online", () => void flushQueue());
  return () => clearInterval(timer);
}
