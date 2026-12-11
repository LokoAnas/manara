import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "../lib/api";
import { connectStaff, type LfEvent } from "../lib/ws";
import { Login } from "./Login";
import { MapPanel } from "./Map";
import { NeedRow, Panel, PowerWidget, ProposalRow, RadarPanel, RumorCard, SmallButton } from "./panels";
import { AnnounceTab, DemoTab, HelpersTab, NeedsTab, QuestionsTab, ReportTab, SyncTab } from "./tabs";
import type { Overview } from "./types";

const TABS = ["Übersicht", "Fälle", "Helfer", "Durchsagen", "Fragen", "Lagemeldung", "Austausch", "Demo"] as const;
type Tab = (typeof TABS)[number];

type Toast = { id: number; text: string; tone: "alarm" | "beacon" | "go" };

export default function StaffApp() {
  const [pin, setPin] = useState<string | null>(sessionStorage.getItem("lf.pin"));
  const [tab, setTab] = useState<Tab>("Übersicht");
  const [data, setData] = useState<Overview | null>(null);
  const [live, setLive] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const toastId = useRef(0);

  // The control room is German and always left-to-right, even when the last
  // citizen on this machine picked Arabic.
  useEffect(() => {
    const previous = { dir: document.documentElement.dir, lang: document.documentElement.lang };
    document.documentElement.dir = "ltr";
    document.documentElement.lang = "de";
    return () => {
      document.documentElement.dir = previous.dir;
      document.documentElement.lang = previous.lang;
    };
  }, []);

  const load = useCallback(async () => {
    if (!pin) return;
    try {
      setData(await api.get<Overview>("/api/staff/overview", pin));
    } catch {
      /* keep the last picture on screen rather than blanking the wall */
    }
  }, [pin]);

  const toast = useCallback((text: string, tone: Toast["tone"] = "beacon") => {
    const id = ++toastId.current;
    setToasts((current) => [...current, { id, text, tone }]);
    setTimeout(() => setToasts((current) => current.filter((t) => t.id !== id)), 8000);
  }, []);

  useEffect(() => {
    if (!pin) return;
    void load();
    const timer = setInterval(() => void load(), 20000); // safety net under the WS
    const onEvent = (event: LfEvent) => {
      void load();
      const payload = event.data as Record<string, string>;
      if (event.type === "need.created") {
        const urgent = payload.urgency === "critical";
        toast(`Neuer Fall ${payload.public_code}: ${payload.summary_de}`, urgent ? "alarm" : "beacon");
        if (urgent) beep();
      }
      if (event.type === "rumor.detected") toast(`Gerücht erkannt: ${payload.claim_de}`, "alarm");
      if (event.type === "notice.published") toast(`Aushang Nr. ${payload.number} veröffentlicht`, "go");
      if (event.type === "sync.imported") toast("Bundle importiert", "go");
    };
    const close = connectStaff(pin, onEvent, setLive);
    return () => {
      clearInterval(timer);
      close();
    };
  }, [pin, load, toast]);

  if (!pin) return <Login onPin={setPin} />;
  if (!data) return <p className="on-night min-h-screen bg-night p-6 text-night-ink">Lade Lagebild …</p>;

  const patchNeed = async (id: number, change: Record<string, string>) => {
    await api.patch(`/api/staff/needs/${id}`, change, pin);
    void load();
  };
  const runMatcher = async () => {
    const res = await api.post<{ proposals: unknown[] }>("/api/staff/match/run", {}, pin);
    toast(`${res.proposals.length} Vorschläge erstellt`, "go");
    void load();
  };
  const confirmTask = async (id: number) => {
    await api.post(`/api/staff/tasks/${id}/confirm`, {}, pin);
    void load();
  };

  const { counts, power, ai, node } = data;

  return (
    <div className="on-night flex min-h-screen flex-col bg-night text-night-ink">
      <div className="beam h-[5px]" data-offline={!live} aria-hidden />

      <header className="flex flex-wrap items-center gap-x-5 gap-y-1 border-b border-night-rule bg-panel px-4 py-2 text-sm">
        <span className="text-lg font-extrabold">{node.name}</span>
        <span className="tnum text-night-muted">{node.clock.slice(11, 16)}</span>
        <span className="tnum">
          {power.percent}% {power.plugged ? "Netz" : "Akku"} ·{" "}
          <span style={{ color: power.mode === "saver" ? "var(--color-beacon)" : "var(--color-go)" }}>
            {power.mode === "saver" ? "Sparmodus" : "Leistung"}
          </span>
        </span>
        <span className="tnum text-night-muted">
          KI: {ai.mode} · {ai.model} · {ai.avg_ms} ms
          {ai.fallbacks > 0 ? ` · ${ai.fallbacks} Rückfall` : ""}
        </span>
        <span className="ms-auto flex items-center gap-2">
          <span
            className="inline-block h-2.5 w-2.5"
            style={{ background: live ? "var(--color-go)" : "var(--color-alarm)" }}
            aria-hidden
          />
          {live ? "Live" : "Verbindung getrennt"}
        </span>
        <span className="text-night-muted">Offline-fähig · 0 Byte in die Cloud</span>
      </header>

      <nav className="flex flex-wrap gap-px border-b border-night-rule bg-night-rule">
        {TABS.map((name) => (
          <button
            key={name}
            onClick={() => setTab(name)}
            className="min-h-[40px] px-4 text-sm font-bold"
            style={{
              background: tab === name ? "var(--color-beacon)" : "var(--color-panel)",
              color: tab === name ? "var(--color-ink)" : "var(--color-night-ink)",
            }}
          >
            {name}
          </button>
        ))}
      </nav>

      <main className="min-h-0 flex-1 p-3">
        {tab === "Übersicht" ? (
          <div className="grid h-full min-h-0 gap-3 xl:grid-cols-[minmax(0,35fr)_minmax(0,35fr)_minmax(0,30fr)]">
            <div className="flex min-h-0 flex-col gap-3">
              <Panel
                title={`Offene Fälle · ${counts.needs_open} (${counts.needs_critical} kritisch)`}
                right={<SmallButton tone="beacon" onClick={() => void runMatcher()}>Zuteilung rechnen</SmallButton>}
                scroll
              >
                {data.needs.map((need) => (
                  <NeedRow
                    key={need.id}
                    need={need}
                    onMatch={() => void runMatcher()}
                    onDone={() => void patchNeed(need.id, { status: "done" })}
                    onEscalate={() => void patchNeed(need.id, { urgency: "critical" })}
                  />
                ))}
                {data.needs.length === 0 ? <p className="p-3 text-night-muted">Keine offenen Fälle.</p> : null}
              </Panel>
              <Panel title={`Helfer · ${counts.helpers_free} frei, ${counts.helpers_busy} im Einsatz`}>
                <ul className="flex flex-wrap gap-1.5 p-3 text-sm">
                  {data.helpers.slice(0, 14).map((helper) => (
                    <li
                      key={helper.id}
                      className="border px-2 py-1"
                      style={{
                        borderColor: helper.status === "busy" ? "var(--color-beacon)" : "var(--color-night-rule)",
                      }}
                    >
                      {helper.name} · {helper.skills[0]}
                      {helper.has_car ? " · Auto" : ""}
                    </li>
                  ))}
                </ul>
              </Panel>
            </div>

            <div className="flex min-h-0 flex-col gap-3">
              <Panel title="Lagekarte">
                <MapPanel map={data.map} needs={data.needs} helpers={data.helpers} tasks={data.tasks} />
              </Panel>
              <Panel title={`Zuteilungs-Vorschläge · ${data.proposals.length}`} scroll>
                {data.proposals.map((task) => (
                  <ProposalRow key={task.id} task={task} onConfirm={() => void confirmTask(task.id)} />
                ))}
                {data.proposals.length === 0 ? (
                  <p className="p-3 text-night-muted">Keine offenen Vorschläge.</p>
                ) : null}
              </Panel>
            </div>

            <div className="flex min-h-0 flex-col gap-3">
              <Panel title={`Fragen-Radar · ${data.radar.total_questions}/60 min`}>
                <RadarPanel radar={data.radar} />
              </Panel>
              <Panel title="Gerüchte" scroll>
                <div className="space-y-2 p-3">
                  {data.radar.rumors
                    .filter((r) => r.status !== "dismissed")
                    .map((rumor) => (
                      <RumorCard
                        key={rumor.id}
                        rumor={rumor}
                        onPublish={async () => {
                          await api.post(`/api/staff/rumors/${rumor.id}/publish`, {}, pin);
                          toast("Richtigstellung wird übersetzt und ausgehängt", "go");
                          void load();
                        }}
                        onDismiss={async () => {
                          await api.post(`/api/staff/rumors/${rumor.id}/status`, { status: "dismissed" }, pin);
                          void load();
                        }}
                      />
                    ))}
                  {data.radar.rumors.length === 0 ? (
                    <p className="text-night-muted">Keine Gerüchte erkannt.</p>
                  ) : null}
                </div>
              </Panel>
              <Panel title="Stromversorgung">
                <PowerWidget
                  power={power}
                  onSimulate={async (percent, plugged) => {
                    await api.post("/api/staff/power/simulate", { percent, plugged }, pin);
                    void load();
                  }}
                  onOverride={async (mode) => {
                    await api.post("/api/staff/power/override", { mode }, pin);
                    void load();
                  }}
                />
              </Panel>
            </div>
          </div>
        ) : null}

        {tab === "Fälle" ? <NeedsTab needs={data.needs} onPatch={patchNeed} /> : null}
        {tab === "Helfer" ? <HelpersTab helpers={data.helpers} /> : null}
        {tab === "Durchsagen" ? <AnnounceTab pin={pin} /> : null}
        {tab === "Fragen" ? <QuestionsTab overview={data} /> : null}
        {tab === "Lagemeldung" ? <ReportTab pin={pin} /> : null}
        {tab === "Austausch" ? <SyncTab pin={pin} /> : null}
        {tab === "Demo" ? <DemoTab pin={pin} onReload={load} /> : null}
      </main>

      <div className="pointer-events-none fixed bottom-4 end-4 z-50 flex w-[360px] flex-col gap-2">
        {toasts.map((item) => (
          <p
            key={item.id}
            className="border-s-4 bg-panel p-3 text-sm font-bold shadow-none"
            style={{
              borderColor:
                item.tone === "alarm" ? "var(--color-alarm)"
                : item.tone === "go" ? "var(--color-go)"
                : "var(--color-beacon)",
            }}
          >
            {item.text}
          </p>
        ))}
      </div>
    </div>
  );
}

/** Short alarm tone for a critical case. No audio files to ship. */
function beep() {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = 880;
    gain.gain.value = 0.08;
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    setTimeout(() => {
      osc.frequency.value = 660;
    }, 140);
    setTimeout(() => {
      osc.stop();
      void ctx.close();
    }, 300);
  } catch {
    /* audio is a nicety, never a requirement */
  }
}
