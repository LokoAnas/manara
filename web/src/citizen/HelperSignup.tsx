import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { api, OfflineError } from "../lib/api";
import { LANGS, useI18n } from "../lib/i18n";
import { Field, PrimaryButton, inputClass } from "../components/ui";
import { Shell } from "../components/Shell";

type HelperResponse = { public_code: string; normalized_skills: string[]; message: string };

export function HelperSignup() {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [skills, setSkills] = useState("");
  const [languages, setLanguages] = useState<string[]>([lang]);
  const [hasCar, setHasCar] = useState(false);
  const [until, setUntil] = useState("");
  const [street, setStreet] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [queued, setQueued] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<HelperResponse | null>(null);

  const toggleLang = (code: string) =>
    setLanguages((current) =>
      current.includes(code) ? current.filter((c) => c !== code) : [...current, code],
    );

  const submit = async () => {
    setBusy(true);
    setError(null);
    const untilIso = until ? new Date(`${new Date().toISOString().slice(0, 10)}T${until}:00`).toISOString() : null;
    try {
      const result = await api.postOrQueue<HelperResponse>("/api/helpers", {
        name,
        contact: phone || null,
        skills_text: skills,
        languages: languages.length ? languages : [lang],
        has_car: hasCar,
        available_until: untilIso,
        street: street || null,
        consent,
      });
      if (result === "queued") setQueued(true);
      else {
        setDone(result);
        try {
          localStorage.setItem("lf.helper", result.public_code);
        } catch { /* ignore */ }
      }
    } catch (err) {
      setError(err instanceof OfflineError ? t("common.offline") : (err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (queued) {
    return (
      <Shell title={t("helper.title")} back>
        <div className="space-y-4 p-4">
          <p className="border-[3px] border-ink bg-beacon p-4 text-lg font-bold">{t("common.queued")}</p>
          <PrimaryButton tone="ink" onClick={() => navigate("/")}>{t("common.back")}</PrimaryButton>
        </div>
      </Shell>
    );
  }

  if (done) {
    return (
      <Shell title={t("helper.title")}>
        <div className="space-y-4 p-4">
          <div className="border-[6px] border-signal bg-paper p-4">
            <h2 className="text-2xl">{t("helper.done_title")}</h2>
            <p className="mt-3 text-base font-bold uppercase tracking-wide text-muted">{t("helper.code")}</p>
            <p className="tnum text-5xl font-extrabold">{done.public_code}</p>
            <p className="mt-2 text-lg">{done.message}</p>
          </div>
          <PrimaryButton tone="signal" onClick={() => navigate(`/helper/${done.public_code}`)}>
            {t("helper.my_tasks")}
          </PrimaryButton>
        </div>
      </Shell>
    );
  }

  return (
    <Shell title={t("helper.title")} back>
      <div className="space-y-4 p-4">
        <Field label={t("helper.name")}>
          <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label={t("helper.phone")} hint={t("common.optional")}>
          <input className={inputClass} inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
        </Field>
        <Field label={t("helper.skills")}>
          <textarea
            className={`${inputClass} min-h-[110px]`}
            placeholder={t("helper.skills_placeholder")}
            value={skills}
            onChange={(e) => setSkills(e.target.value)}
          />
        </Field>
        <Field label={t("helper.languages")}>
          <ul className="flex flex-wrap gap-2">
            {LANGS.filter((l) => l.code !== "de-LS").map((l) => (
              <li key={l.code}>
                <button
                  className="min-h-[52px] rounded-[var(--radius-chip)] border-[3px] border-ink px-3 font-bold"
                  style={{
                    background: languages.includes(l.code) ? "var(--color-signal)" : "var(--color-paper)",
                    color: languages.includes(l.code) ? "#fff" : "var(--color-ink)",
                  }}
                  onClick={() => toggleLang(l.code)}
                >
                  {l.native}
                </button>
              </li>
            ))}
          </ul>
        </Field>
        <label className="flex items-center gap-3 border-[3px] border-ink bg-paper p-3">
          <input type="checkbox" className="h-7 w-7" checked={hasCar} onChange={(e) => setHasCar(e.target.checked)} />
          <span className="text-lg font-bold">{t("helper.car")}</span>
        </label>
        <Field label={t("helper.until")} hint={t("common.optional")}>
          <input className={inputClass} type="time" value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
        <Field label={t("helper.street")} hint={t("common.optional")}>
          <input className={inputClass} value={street} onChange={(e) => setStreet(e.target.value)} />
        </Field>
        <label className="flex items-start gap-3 border-[3px] border-ink bg-paper p-3">
          <input
            type="checkbox"
            className="mt-1 h-7 w-7 flex-none"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          <span className="whitespace-pre-line text-base font-bold">{t("helper.consent")}</span>
        </label>
        {error ? <p className="border-[3px] border-alarm bg-paper p-3 font-bold">{error}</p> : null}
        <PrimaryButton tone="signal" disabled={!consent || !name.trim() || busy} onClick={() => void submit()}>
          {busy ? t("common.sending") : t("helper.submit")}
        </PrimaryButton>
        <button className="min-h-[52px] w-full font-bold text-muted" onClick={() => navigate("/helper/tasks")}>
          {t("helper.my_tasks")}
        </button>
      </div>
    </Shell>
  );
}
