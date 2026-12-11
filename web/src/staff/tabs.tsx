import { useEffect, useRef, useState } from "react";

import { api } from "../lib/api";
import { useStaffI18n } from "./i18n";
import { Panel, SmallButton, URGENCY_COLOR, minutesAgo } from "./panels";
import type { Announcement, Helper, Need, Overview } from "./types";

/* ------------------------------------------------------------------ Announce */
const LANGS = ["de-LS", "en", "ar", "tr", "uk", "ru", "pl"];

export function AnnounceTab({ pin }: { pin: string }) {
  const { t, code } = useStaffI18n();
  const [text, setText] = useState("");
  const [langs, setLangs] = useState<string[]>(LANGS);
  const [asNotice, setAsNotice] = useState(true);
  const [current, setCurrent] = useState<Announcement | null>(null);
  const [list, setList] = useState<Announcement[]>([]);
  const playing = useRef(false);

  const refresh = async (id: number) => {
    const data = await api.get<Announcement>(`/api/staff/announcements/${id}`, pin);
    setCurrent(data);
    return data;
  };

  useEffect(() => {
    api.get<{ announcements: Announcement[] }>("/api/staff/announcements", pin)
      .then((d) => setList(d.announcements))
      .catch(() => undefined);
  }, [pin]);

  useEffect(() => {
    if (!current || current.status === "ready") return;
    const timer = setInterval(() => void refresh(current.id), 1200);
    return () => clearInterval(timer);
  }, [current?.id, current?.status]);

  const create = async () => {
    const res = await api.post<{ announcement_id: number }>(
      "/api/staff/announcements",
      { text_de: text, langs, publish_as_notice: asNotice },
      pin,
    );
    void refresh(res.announcement_id);
  };

  const playAll = async () => {
    if (!current || playing.current) return;
    playing.current = true;
    for (const variant of current.variants) {
      if (!variant.audio_url) continue;
      await new Promise<void>((resolve) => {
        const audio = new Audio(variant.audio_url!);
        audio.onended = () => setTimeout(resolve, 1000);
        audio.onerror = () => resolve();
        void audio.play();
      });
    }
    playing.current = false;
  };

  return (
    <div className="grid gap-3 lg:grid-cols-[minmax(0,380px)_1fr]">
      <Panel title={t("Neue Durchsage")}>
        <div className="space-y-3 p-3">
          <textarea
            className="min-h-[130px] w-full border border-night-rule bg-panel-2 p-2 text-[15px] text-night-ink outline-none focus:border-beacon"
            placeholder={t("Deutscher Text, z. B. Warme Mahlzeiten ab 20:00 Uhr im Leuchtturm. Bitte eigenen Becher mitbringen.")}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <p className="text-xs text-night-muted">
            {t("Die Durchsage wird auf Deutsch geschrieben und von dort in alle Sprachen übersetzt.")}
          </p>
          <ul className="flex flex-wrap gap-1.5">
            {LANGS.map((code) => (
              <li key={code}>
                <button
                  className="min-h-[34px] border px-2 text-sm font-bold"
                  style={{
                    borderColor: langs.includes(code) ? "var(--color-beacon)" : "var(--color-night-rule)",
                    background: langs.includes(code) ? "var(--color-beacon)" : "transparent",
                    color: langs.includes(code) ? "var(--color-ink)" : "var(--color-night-ink)",
                  }}
                  onClick={() =>
                    setLangs((c) => (c.includes(code) ? c.filter((x) => x !== code) : [...c, code]))
                  }
                >
                  {code}
                </button>
              </li>
            ))}
          </ul>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={asNotice} onChange={(e) => setAsNotice(e.target.checked)} />
            {t("Als Aushang veröffentlichen")}
          </label>
          <button
            className="w-full bg-beacon py-3 font-extrabold text-ink disabled:opacity-40"
            disabled={!text.trim()}
            onClick={() => void create()}
          >
            {t("Übersetzen und vertonen")}
          </button>

          {list.length > 0 ? (
            <ul className="space-y-1 border-t border-night-rule pt-2 text-sm">
              {list.slice(0, 5).map((item) => (
                <li key={item.id}>
                  <button className="truncate text-start text-night-muted" onClick={() => void refresh(item.id)}>
                    {minutesAgo(item.created_at, t("jetzt"))} · {item.text_de.slice(0, 48)}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </Panel>

      <Panel
        title={current ? t("Durchsage {id} · {status}", { id: current.id, status: code(current.status) }) : t("Sprachfassungen")}
        right={
          current ? (
            <>
              <SmallButton onClick={() => void playAll()}>{t("Alle abspielen")}</SmallButton>
              <SmallButton
                onClick={() => window.open(`/api/staff/announcements/${current.id}/flyer?pin=${pin}`, "_blank")}
              >
                {t("Aushang drucken")}
              </SmallButton>
            </>
          ) : null
        }
        scroll
      >
        {!current ? (
          <p className="p-3 text-night-muted">{t("Noch keine Durchsage ausgewählt.")}</p>
        ) : (
          <ul className="divide-y divide-night-rule">
            {current.variants.map((variant) => (
              <li key={variant.lang} className="p-3">
                <p className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-night-muted">
                  {variant.lang_name}
                  <span className="tnum">· {code(variant.status)}</span>
                  {variant.warn ? <span className="text-beacon">· {t("Qualität prüfen")}</span> : null}
                  {variant.quality != null ? (
                    <span className="tnum ms-auto">{Math.round(variant.quality * 100)}%</span>
                  ) : null}
                </p>
                <p dir={variant.dir} className="mt-1 whitespace-pre-line text-[15px] text-night-ink">
                  {variant.text ?? "…"}
                </p>
                {variant.back_translation_de && variant.lang !== "de" ? (
                  <p className="mt-1 text-sm italic text-night-muted">
                    {t("Rückübersetzung: {text}", { text: variant.back_translation_de })}
                  </p>
                ) : null}
                {variant.audio_url ? (
                  <button
                    className="mt-2 border border-night-rule px-2 py-1 text-sm font-bold"
                    onClick={() => void new Audio(variant.audio_url!).play()}
                  >
                    ▶ {t("Abspielen")}
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}

/* -------------------------------------------------------------------- Report */
export function ReportTab({ pin }: { pin: string }) {
  const { t } = useStaffI18n();
  const [report, setReport] = useState<{ text: string; source: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const create = async () => {
    setBusy(true);
    try {
      setReport(await api.post("/api/staff/report", { lang: "de" }, pin));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel
      title={t("Lagemeldung")}
      right={
        report ? (
          <>
            <SmallButton onClick={() => void navigator.clipboard?.writeText(report.text)}>{t("Kopieren")}</SmallButton>
            <SmallButton onClick={() => window.print()}>{t("Drucken")}</SmallButton>
          </>
        ) : null
      }
    >
      <div className="space-y-3 p-3">
        <button className="bg-beacon px-4 py-3 font-extrabold text-ink" onClick={() => void create()} disabled={busy}>
          {busy ? t("Wird erstellt …") : t("Lagemeldung erstellen")}
        </button>
        {report ? (
          <>
            <pre className="whitespace-pre-wrap border border-night-rule bg-panel-2 p-3 text-[15px] leading-relaxed text-night-ink">
              {report.text}
            </pre>
            <p className="text-xs text-night-muted">
              {report.source === "llm"
                ? t("Quelle: KI-Formulierung, Zahlen geprüft")
                : t("Quelle: Vorlage (KI nicht genutzt)")}
            </p>
          </>
        ) : null}
      </div>
    </Panel>
  );
}

/* ---------------------------------------------------------------------- Sync */
export function SyncTab({ pin }: { pin: string }) {
  const { t } = useStaffI18n();
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const importFile = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    try {
      setError(null);
      setReport(await api.upload("/api/sync/import", form, pin));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const exportBundle = async () => {
    const res = await fetch("/api/sync/export", { headers: { "X-Staff-Pin": pin } });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = res.headers.get("Content-Disposition")?.split('filename="')[1]?.replace('"', "") ?? "node.lfb";
    a.click();
    URL.revokeObjectURL(url);
  };

  const imported = report?.imported as Record<string, number> | undefined;
  const duplicates = (report?.duplicates ?? []) as { local_code: string; peer_code: string; summary_de: string }[];
  const conflicts = (report?.conflicts ?? []) as { name: string; message: string }[];

  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <Panel title={t("Export (USB-Stick)")}>
        <div className="space-y-3 p-3 text-sm text-night-muted">
          <p>{t("Alle Fälle, Helfer und Aushänge der letzten 72 Stunden, signiert mit dem Bezirksschlüssel.")}</p>
          <button className="bg-beacon px-4 py-3 font-extrabold text-ink" onClick={() => void exportBundle()}>
            {t("Bundle herunterladen")}
          </button>
        </div>
      </Panel>

      <Panel title={t("Import von anderem Leuchtturm")}>
        <div className="space-y-3 p-3 text-sm">
          <input
            type="file"
            accept=".lfb"
            className="w-full text-night-ink"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void importFile(file);
            }}
          />
          {error ? <p className="border border-alarm p-2 font-bold text-alarm">{error}</p> : null}
          {imported ? (
            <div className="space-y-2">
              <p className="tnum text-[15px] font-bold text-night-ink">
                {t("{needs} Fälle · {helpers} Helfer · {notices} Aushänge · {dups} Dubletten · {conflicts} Konflikte", {
                  needs: imported.needs,
                  helpers: imported.helpers,
                  notices: imported.notices,
                  dups: duplicates.length,
                  conflicts: conflicts.length,
                })}
              </p>
              {duplicates.map((d) => (
                <p key={d.peer_code} className="border-s-4 border-beacon ps-2 text-night-muted">
                  {t("Dublette: {local} ↔ {peer} · {summary}", { local: d.local_code, peer: d.peer_code, summary: d.summary_de })}
                </p>
              ))}
              {conflicts.map((c) => (
                <p key={c.name} className="border-s-4 border-alarm ps-2 font-bold text-night-ink">
                  {c.message}
                </p>
              ))}
            </div>
          ) : null}
        </div>
      </Panel>
    </div>
  );
}

/* ---------------------------------------------------------------------- Demo */
export function DemoTab({ pin, onReload }: { pin: string; onReload: () => void }) {
  const { t } = useStaffI18n();
  const [log, setLog] = useState<string[]>([]);
  const run = async (key: string, path: string) => {
    const label = t(key);
    setLog((l) => [`${label} …`, ...l]);
    try {
      await api.post(path, {}, pin);
      setLog((l) => [t("{label}: fertig", { label }), ...l]);
      onReload();
    } catch (err) {
      setLog((l) => [`${label}: ${(err as Error).message}`, ...l]);
    }
  };

  return (
    <Panel title={t("Demo-Steuerung")}>
      <div className="space-y-3 p-3">
        <p className="text-sm text-night-muted">
          {t("Alle hier erzeugten Daten sind simuliert und in den Listen als „simuliert“ markiert.")}
        </p>
        <div className="flex flex-wrap gap-2">
          <SmallButton onClick={() => void run("Zurücksetzen", "/api/demo/reset")}>Reset</SmallButton>
          <SmallButton onClick={() => void run("Seed", "/api/demo/seed")}>Seed</SmallButton>
          <SmallButton tone="beacon" onClick={() => void run("Gerüchtewelle", "/api/demo/inject/rumor_wave?seconds=20")}>
            {t("Gerüchtewelle")}
          </SmallButton>
          <SmallButton onClick={() => void run("Akku fällt", "/api/demo/inject/battery_drop")}>{t("Akku 80→40 %")}</SmallButton>
          <SmallButton onClick={() => void run("Steglitz-Bundle", "/api/demo/bundle")}>{t("Bundle bauen")}</SmallButton>
        </div>
        <ul className="tnum space-y-1 text-sm text-night-muted">
          {log.slice(0, 8).map((line, index) => <li key={index}>{line}</li>)}
        </ul>
      </div>
    </Panel>
  );
}

/* -------------------------------------------------------------- Lists (tabs) */
export function NeedsTab({ needs, onPatch }: { needs: Need[]; onPatch: (id: number, change: Record<string, string>) => void }) {
  const { t, code } = useStaffI18n();
  return (
    <Panel title={t("Fälle ({n})", { n: needs.length })} scroll>
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-panel text-start text-xs uppercase text-night-muted">
          <tr>
            {["Code", "Dringlichkeit", "Kategorie", "Zusammenfassung", "Adresse", "Status", ""].map((h) => (
              <th key={h} className="px-2 py-2 text-start font-bold">{h ? t(h) : ""}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {needs.map((need) => (
            <tr key={need.id} className="border-t border-night-rule align-top">
              <td className="tnum px-2 py-2 font-bold">{need.public_code}</td>
              <td className="px-2 py-2 font-bold" style={{ color: URGENCY_COLOR[need.urgency] }}>
                {code(need.urgency)}
              </td>
              <td className="px-2 py-2 text-night-muted">{code(need.category)}</td>
              <td className="px-2 py-2 text-night-ink">{need.summary_de}</td>
              <td className="px-2 py-2 text-night-muted">{[need.address, need.floor].filter(Boolean).join(", ")}</td>
              <td className="px-2 py-2 text-night-muted">{code(need.status)}</td>
              <td className="px-2 py-2">
                <select
                  className="border border-night-rule bg-panel-2 p-1"
                  value={need.urgency}
                  onChange={(e) => onPatch(need.id, { urgency: e.target.value })}
                >
                  {["critical", "high", "normal", "low"].map((u) => <option key={u} value={u}>{code(u)}</option>)}
                </select>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

export function HelpersTab({ helpers }: { helpers: Helper[] }) {
  const { t, code } = useStaffI18n();
  return (
    <Panel title={t("Helfer ({n})", { n: helpers.length })} scroll>
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-panel text-xs uppercase text-night-muted">
          <tr>
            {["Code", "Name", "Fähigkeiten", "Sprachen", "Auto", "Status", "Knoten"].map((h) => (
              <th key={h} className="px-2 py-2 text-start font-bold">{t(h)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {helpers.map((helper) => (
            <tr key={helper.id} className="border-t border-night-rule">
              <td className="tnum px-2 py-2 font-bold">{helper.public_code}</td>
              <td className="px-2 py-2 text-night-ink">{helper.name}</td>
              <td className="px-2 py-2 text-night-muted">{helper.skills.map(code).join(", ")}</td>
              <td className="px-2 py-2 text-night-muted">{helper.languages.join(", ")}</td>
              <td className="px-2 py-2">{helper.has_car ? t("ja") : "–"}</td>
              <td className="px-2 py-2 text-night-muted">{code(helper.status)}</td>
              <td className="px-2 py-2 text-night-muted">{helper.origin_node}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

export function QuestionsTab({ overview }: { overview: Overview }) {
  const { t, code } = useStaffI18n();
  return (
    <Panel title={t("Fragen-Radar · {n} in 60 min", { n: overview.radar.total_questions })} scroll>
      <div className="grid gap-3 p-3 lg:grid-cols-2">
        <ul className="space-y-2">
          {overview.radar.clusters.map((cluster) => (
            <li key={cluster.cluster_id} className="border border-night-rule p-2">
              <p className="flex items-center gap-2 text-sm">
                <span className="tnum font-extrabold text-night-ink">{cluster.count_60m}</span>
                <span className="text-night-ink">{cluster.label_de}</span>
                {cluster.trending ? <span className="ms-auto text-xs font-bold text-beacon">{t("im Anstieg")}</span> : null}
              </p>
              <p className="text-xs text-night-muted">
                {code(cluster.topic)}
                {cluster.is_claim ? ` · ${t("Behauptung")}` : ""}
                {cluster.verdict ? ` · ${code(cluster.verdict)}` : ""}
              </p>
            </li>
          ))}
        </ul>
        <div className="space-y-2">
          {overview.radar.rumors.map((rumor) => (
            <p key={rumor.id} className="border-s-4 border-alarm ps-2 text-sm text-night-ink">
              {rumor.claim_de} · {code(rumor.status)}
            </p>
          ))}
        </div>
      </div>
    </Panel>
  );
}
