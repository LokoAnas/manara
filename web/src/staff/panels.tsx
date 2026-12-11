import type { ReactNode } from "react";

import { useStaffI18n, type StaffLang } from "./i18n";
import type { Need, Power, Radar, Rumor, Task } from "./types";

export const URGENCY_COLOR: Record<string, string> = {
  critical: "var(--color-alarm)",
  high: "var(--color-beacon)",
  normal: "#4d8ce8",
  low: "var(--color-night-muted)",
};

/** DE | EN switch for the control room. */
export function LangToggle() {
  const { lang, setLang, t } = useStaffI18n();
  const options: StaffLang[] = ["de", "en"];
  return (
    <span className="inline-flex border border-night-rule" role="group" aria-label={t("Sprache")}>
      {options.map((code) => (
        <button
          key={code}
          onClick={() => setLang(code)}
          aria-pressed={lang === code}
          className="min-h-[28px] px-2 text-xs font-extrabold uppercase"
          style={{
            background: lang === code ? "var(--color-beacon)" : "transparent",
            color: lang === code ? "var(--color-ink)" : "var(--color-night-ink)",
          }}
        >
          {code}
        </button>
      ))}
    </span>
  );
}

export function Panel({
  title,
  right,
  children,
  scroll,
}: {
  title: string;
  right?: ReactNode;
  children: ReactNode;
  scroll?: boolean;
}) {
  return (
    <section className="flex min-h-0 flex-col border border-night-rule bg-panel">
      <header className="flex items-center gap-2 border-b border-night-rule px-3 py-2">
        <h2 className="text-sm font-extrabold uppercase tracking-wider text-night-muted">{title}</h2>
        <div className="ms-auto flex items-center gap-2 text-sm">{right}</div>
      </header>
      <div className={scroll ? "min-h-0 flex-1 overflow-auto" : ""}>{children}</div>
    </section>
  );
}

export function minutesAgo(iso: string, nowLabel = "jetzt"): string {
  const diff = (Date.now() - new Date(iso).getTime()) / 60000;
  if (diff < 1) return nowLabel;
  if (diff < 60) return `${Math.round(diff)} min`;
  return `${Math.floor(diff / 60)} h`;
}

export function NeedRow({
  need,
  onMatch,
  onDone,
  onEscalate,
}: {
  need: Need;
  onMatch: () => void;
  onDone: () => void;
  onEscalate: () => void;
}) {
  const { t, code } = useStaffI18n();
  return (
    <article className="flex gap-3 border-b border-night-rule px-3 py-2.5">
      <span className="w-1.5 flex-none" style={{ background: URGENCY_COLOR[need.urgency] }} aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 text-xs font-bold">
          <span style={{ color: URGENCY_COLOR[need.urgency] }}>{code(need.urgency)}</span>
          <span className="tnum text-night-muted">{need.public_code}</span>
          <span className="tnum text-night-muted">· {minutesAgo(need.created_at, t("jetzt"))}</span>
          <span className="text-night-muted">· {code(need.category)}</span>
          {need.origin_node !== "zehlendorf-rathaus" ? (
            <span className="text-night-muted">· {need.origin_node}</span>
          ) : null}
          {need.source === "demo" ? <span className="text-night-muted">· {t("simuliert")}</span> : null}
        </p>
        <p className="truncate text-[15px] font-bold text-night-ink">{need.summary_de}</p>
        <p className="truncate text-sm text-night-muted">
          {[need.address, need.floor, need.urgency_reason].filter(Boolean).join(" · ")}
        </p>
      </div>
      <div className="flex flex-none items-start gap-1">
        <SmallButton onClick={onMatch}>{t("Zuteilen")}</SmallButton>
        <SmallButton onClick={onEscalate} title={t("Eskalieren")}>↑</SmallButton>
        <SmallButton onClick={onDone}>{t("Fertig")}</SmallButton>
      </div>
    </article>
  );
}

export function SmallButton({
  children,
  onClick,
  tone,
  title,
}: {
  children: ReactNode;
  onClick: () => void;
  tone?: "beacon" | "go";
  title?: string;
}) {
  const style =
    tone === "beacon"
      ? { background: "var(--color-beacon)", color: "var(--color-ink)", borderColor: "var(--color-beacon)" }
      : tone === "go"
        ? { background: "var(--color-go)", color: "#fff", borderColor: "var(--color-go)" }
        : { borderColor: "var(--color-night-rule)" };
  return (
    <button
      onClick={onClick}
      title={title}
      aria-label={title}
      className="min-h-[34px] border px-2 text-sm font-bold text-night-ink"
      style={style}
    >
      {children}
    </button>
  );
}

export function ProposalRow({ task, onConfirm }: { task: Task; onConfirm: () => void }) {
  const { t } = useStaffI18n();
  return (
    <article className="border-b border-night-rule px-3 py-2.5">
      <p className="flex items-center gap-2 text-[15px] font-bold">
        <span>{task.helper_name}</span>
        <span className="text-night-muted">→</span>
        <span className="tnum">{task.need_code}</span>
        <span
          className="tnum ms-auto px-1.5 text-sm font-extrabold"
          style={{ background: "var(--color-beacon)", color: "var(--color-ink)" }}
        >
          {Math.round(task.score)}
        </span>
      </p>
      <p className="mt-0.5 truncate text-sm text-night-muted">{task.summary_de}</p>
      <p className="mt-0.5 text-sm text-night-ink">{task.reason}</p>
      <div className="mt-2 flex gap-2">
        <SmallButton tone="go" onClick={onConfirm}>{t("Bestätigen")}</SmallButton>
      </div>
    </article>
  );
}

export function Sparkline({ values, color }: { values: number[]; color: string }) {
  const max = Math.max(1, ...values);
  return (
    <span className="inline-flex h-5 items-end gap-[2px]" aria-hidden>
      {values.map((value, index) => (
        <span
          key={index}
          style={{ height: `${Math.max(2, (value / max) * 20)}px`, background: color, width: "5px" }}
        />
      ))}
    </span>
  );
}

export function RadarPanel({ radar }: { radar: Radar }) {
  const { t, code } = useStaffI18n();
  const max = Math.max(1, ...radar.topics.map((topic) => topic.count));
  return (
    <div className="p-3">
      {radar.spikes.map((spike) => (
        <p
          key={spike.topic}
          className="mb-2 border-s-4 px-2 py-1.5 text-sm font-bold"
          style={{ borderColor: "var(--color-beacon)", background: "#2a2008", color: "var(--color-beacon)" }}
        >
          {t("Anstieg: {label} · {n} Fragen · ×{factor}", {
            label: code(spike.topic),
            n: spike.count,
            factor: spike.factor,
          })}
        </p>
      ))}
      <ul className="space-y-1.5">
        {radar.topics.slice(0, 7).map((topic) => (
          <li key={topic.topic} className="flex items-center gap-2 text-sm">
            <span className="w-28 flex-none truncate text-night-ink">{code(topic.topic)}</span>
            <span className="h-3 flex-1" style={{ background: "var(--color-panel-2)" }}>
              <span
                className="block h-3"
                style={{ width: `${(topic.count / max) * 100}%`, background: "#4d8ce8" }}
              />
            </span>
            <span className="tnum w-8 text-end font-bold text-night-ink">{topic.count}</span>
            <Sparkline values={radar.sparkline.series[topic.topic] ?? []} color="#4d8ce8" />
          </li>
        ))}
      </ul>
      {radar.topics.length === 0 ? <p className="text-sm text-night-muted">{t("Noch keine Fragen.")}</p> : null}
    </div>
  );
}

export function RumorCard({
  rumor,
  onPublish,
  onDismiss,
}: {
  rumor: Rumor;
  onPublish: () => void;
  onDismiss: () => void;
}) {
  const { t } = useStaffI18n();
  return (
    <article className="border-s-4 border-alarm bg-[#2a0b11] p-3">
      <p className="text-xs font-extrabold uppercase tracking-wider text-alarm">
        {t("Gerücht · {n} Fragen/60 min", { n: rumor.count_60m })}
      </p>
      <p className="mt-1 text-[15px] font-bold text-night-ink">{rumor.claim_de}</p>
      <p className="mt-1 text-sm text-night-muted">
        {rumor.verdict === "contradicted"
          ? t("Widerlegt durch Aushang Nr. {n}", { n: rumor.evidence_notice_id })
          : t("Keine bestätigte Information in den Quellen")}
      </p>
      {rumor.correction_de ? (
        <p className="mt-2 border border-night-rule bg-panel p-2 text-sm text-night-ink">
          {rumor.correction_de}
        </p>
      ) : null}
      <div className="mt-2 flex gap-2">
        <SmallButton tone="beacon" onClick={onPublish}>{t("Richtigstellung aushängen")}</SmallButton>
        <SmallButton onClick={onDismiss}>{t("Verwerfen")}</SmallButton>
      </div>
    </article>
  );
}

export function PowerWidget({
  power,
  onSimulate,
  onOverride,
}: {
  power: Power;
  onSimulate: (percent: number, plugged: boolean) => void;
  onOverride: (mode: string | null) => void;
}) {
  const { t } = useStaffI18n();
  return (
    <div className="space-y-3 p-3 text-sm">
      <p className="flex items-baseline gap-2">
        <span className="tnum text-4xl font-extrabold text-night-ink">{power.percent}%</span>
        <span className="text-night-muted">{power.plugged ? t("am Netz") : t("Akku")}</span>
        <span
          className="ms-auto px-2 py-0.5 text-xs font-extrabold"
          style={{
            background: power.mode === "saver" ? "var(--color-beacon)" : "var(--color-go)",
            color: power.mode === "saver" ? "var(--color-ink)" : "#fff",
          }}
        >
          {(power.mode === "saver" ? t("Sparmodus") : t("Leistung")).toUpperCase()}
        </span>
      </p>
      <p className="text-night-muted">{t("Modell: {model}", { model: power.model_in_use })}</p>
      <dl className="grid grid-cols-2 gap-2">
        <div className="border border-night-rule p-2">
          <dt className="text-xs uppercase text-night-muted">{t("Laufzeit Leistung")}</dt>
          <dd className="tnum text-xl font-bold text-night-ink">{power.runtime_min_performance} min</dd>
        </div>
        <div className="border border-night-rule p-2">
          <dt className="text-xs uppercase text-night-muted">{t("Laufzeit Sparmodus")}</dt>
          <dd className="tnum text-xl font-bold text-night-ink">{power.runtime_min_saver} min</dd>
        </div>
      </dl>
      <p className="text-xs text-night-muted">
        {t(power.runtime_label)}
        {power.measured_on ? ` (${power.measured_on})` : ""} · {t("Quelle: {source}", { source: power.source })}
      </p>

      {power.simulate ? (
        <div className="border border-night-rule p-2">
          <p className="mb-1 font-bold text-beacon">{t("Simulation aktiv")}</p>
          <input
            type="range"
            min={0}
            max={100}
            value={power.percent}
            className="w-full"
            onChange={(e) => onSimulate(Number(e.target.value), power.plugged)}
          />
          <div className="mt-2 flex gap-2">
            <SmallButton onClick={() => onSimulate(power.percent, !power.plugged)}>
              {power.plugged ? t("Netzstecker ziehen") : t("Einstecken")}
            </SmallButton>
            <SmallButton onClick={() => onOverride(power.override ? null : "saver")}>
              {power.override ? t("Automatik") : t("Sparmodus erzwingen")}
            </SmallButton>
          </div>
        </div>
      ) : null}
    </div>
  );
}
