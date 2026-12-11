/** Reconnecting WebSocket for the staff dashboard. */
export type LfEvent = { type: string; ts: string | null; data: Record<string, unknown> };

export function connectStaff(pin: string, onEvent: (e: LfEvent) => void, onState?: (up: boolean) => void) {
  let socket: WebSocket | null = null;
  let closed = false;
  let delay = 500;
  let timer: number | null = null;

  const open = () => {
    if (closed) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    socket = new WebSocket(`${proto}://${location.host}/ws/staff?pin=${encodeURIComponent(pin)}`);

    socket.onopen = () => {
      delay = 500;
      onState?.(true);
    };
    socket.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data) as LfEvent;
        if (payload.type !== "ping") onEvent(payload);
      } catch {
        /* ignore malformed frames */
      }
    };
    socket.onclose = () => {
      onState?.(false);
      if (closed) return;
      delay = Math.min(delay * 2, 10000);
      timer = window.setTimeout(open, delay);
    };
    socket.onerror = () => socket?.close();
  };

  open();
  return () => {
    closed = true;
    if (timer) window.clearTimeout(timer);
    socket?.close();
  };
}
