import type { ReactNode } from "react";

export const URGENCY_COLOR: Record<string, string> = {
  critical: "var(--color-alarm)",
  high: "var(--color-beacon)",
  normal: "var(--color-signal)",
  low: "var(--color-muted)",
};

/** A full-bleed destination. The stripe colour encodes what it does. */
export function Band({
  stripe,
  title,
  sub,
  icon,
  onClick,
}: {
  stripe: string;
  title: string;
  sub?: string;
  icon?: ReactNode;
  onClick: () => void;
}) {
  return (
    <button className="band flex items-center gap-4" onClick={onClick}>
      <span className="stripe" style={{ background: stripe }} aria-hidden />
      {icon ? <span className="flex-none text-ink">{icon}</span> : null}
      <span className="min-w-0">
        <span className="block text-2xl font-extrabold leading-tight">{title}</span>
        {sub ? <span className="mt-1 block text-base text-muted">{sub}</span> : null}
      </span>
      <span className="ms-auto flex-none pe-1 text-muted" aria-hidden>
        <Chevron />
      </span>
    </button>
  );
}

export function Chevron() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M9 5l7 7-7 7" stroke="currentColor" strokeWidth="2.5" strokeLinecap="square" />
    </svg>
  );
}

export function PrimaryButton({
  children,
  onClick,
  disabled,
  tone = "signal",
  type = "button",
}: {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  tone?: "signal" | "alarm" | "beacon" | "ink";
  type?: "button" | "submit";
}) {
  const bg =
    tone === "alarm" ? "var(--color-alarm)"
    : tone === "beacon" ? "var(--color-beacon)"
    : tone === "ink" ? "var(--color-ink)"
    : "var(--color-signal)";
  const fg = tone === "beacon" ? "var(--color-ink)" : "#fff";
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className="w-full min-h-[60px] px-4 py-3 text-xl font-extrabold disabled:opacity-40"
      style={{ background: bg, color: fg }}
    >
      {children}
    </button>
  );
}

export function GhostButton({ children, onClick }: { children: ReactNode; onClick?: () => void }) {
  return (
    <button
      onClick={onClick}
      className="w-full min-h-[60px] border-[3px] border-ink bg-paper px-4 py-3 text-xl font-bold"
    >
      {children}
    </button>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="block text-lg font-bold">{label}</span>
      {hint ? <span className="mb-1 block text-base text-muted">{hint}</span> : null}
      <span className="mt-1 block">{children}</span>
    </label>
  );
}

export const inputClass =
  "w-full min-h-[56px] border-[3px] border-ink bg-paper px-3 py-2 text-lg outline-none focus:border-signal";

/** Paper notice pinned to the wall — the real-world artifact this replaces. */
export function Aushang({
  number,
  children,
  label,
  tone = "info",
}: {
  number: number;
  children: ReactNode;
  label: string;
  tone?: string;
}) {
  const stamp =
    tone === "correction" ? "var(--color-alarm)"
    : tone === "service" ? "var(--color-signal)"
    : "var(--color-beacon)";
  return (
    <article className="aushang">
      <span className="aushang-stamp tnum" style={{ color: stamp }}>
        {label} {number}
      </span>
      {children}
    </article>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <p className="flex items-center gap-3 text-lg text-muted" role="status">
      <span
        className="inline-block h-4 w-4 animate-pulse"
        style={{ background: "var(--color-beacon)" }}
        aria-hidden
      />
      {label}
    </p>
  );
}

export function AudioButton({ src, label }: { src: string | null; label: string }) {
  if (!src) return null;
  return (
    <button
      className="inline-flex min-h-[48px] items-center gap-2 border-[3px] border-ink bg-paper px-3 font-bold"
      onClick={() => {
        void new Audio(src).play();
      }}
    >
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden>
        <path d="M5 9h4l5-4v14l-5-4H5z" fill="currentColor" />
        <path d="M17 8c1.6 1.2 1.6 6.8 0 8" stroke="currentColor" strokeWidth="2" fill="none" />
      </svg>
      {label}
    </button>
  );
}
