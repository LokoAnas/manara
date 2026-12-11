import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api, OfflineError } from "../lib/api";
import { LANGS, useI18n } from "../lib/i18n";
import { Field, GhostButton, PrimaryButton, inputClass } from "../components/ui";
import { Shell } from "../components/Shell";

const CATEGORIES = [
  "medical_power", "medical_urgent", "medication", "mobility",
  "heat", "food_water", "child_care", "check_on_person", "information", "other",
] as const;

type NeedResponse = {
  public_code: string;
  summary_for_reporter: string;
  urgency_public: "urgent" | "normal";
  duplicate: boolean;
  next_steps: string;
};

const STEPS = 6;

export function ReportNeed() {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [forSelf, setForSelf] = useState(true);
  const [category, setCategory] = useState<string>("");
  const [text, setText] = useState("");
  const [address, setAddress] = useState("");
  const [floor, setFloor] = useState("");
  const [alone, setAlone] = useState<boolean | null>(null);
  const [age, setAge] = useState("");
  const [personLang, setPersonLang] = useState(lang);
  const [contact, setContact] = useState("");
  const [consent, setConsent] = useState(false);
  const [streets, setStreets] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [queued, setQueued] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<NeedResponse | null>(null);

  useEffect(() => {
    api.get<{ streets: string[] }>("/api/streets").then((d) => setStreets(d.streets)).catch(() => undefined);
  }, []);

  const submit = async () => {
    setBusy(true);
    setError(null);
    const body = {
      text: text || `${t(`cat.${category}`)} – ${address}`,
      lang,
      consent,
      contact: contact || null,
      for_self: forSelf,
      address: address || null,
      floor: floor || null,
      lives_alone: alone,
      age: age ? Number(age) : null,
      person_lang: personLang,
      category: category || null,
    };
    try {
      const result = await api.postOrQueue<NeedResponse>("/api/needs", body);
      if (result === "queued") setQueued(true);
      else setDone(result);
    } catch (err) {
      setError(err instanceof OfflineError ? t("common.offline") : (err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (queued) {
    return (
      <Shell title={t("need.title")} back>
        <div className="space-y-4 p-4">
          <div className="border-[3px] border-ink bg-beacon p-4">
            <h2 className="text-2xl">{t("need.done_title")}</h2>
            <p className="mt-2 whitespace-pre-line text-lg font-bold">{t("common.queued")}</p>
          </div>
          <PrimaryButton tone="ink" onClick={() => navigate("/")}>{t("common.back")}</PrimaryButton>
        </div>
      </Shell>
    );
  }

  if (done) {
    return (
      <Shell title={t("need.title")} back={false}>
        <div className="space-y-4 p-4">
          <div
            className="border-[6px] p-4"
            style={{
              borderColor: done.urgency_public === "urgent" ? "var(--color-alarm)" : "var(--color-ink)",
              background: "var(--color-paper)",
            }}
          >
            <h2 className="text-2xl">{t("need.done_title")}</h2>
            <p className="mt-3 text-base font-bold uppercase tracking-wide text-muted">
              {t("need.done_code")}
            </p>
            <p className="tnum text-5xl font-extrabold">{done.public_code}</p>
            <p className="mt-3 text-lg leading-snug">{done.next_steps}</p>
          </div>
          <PrimaryButton tone="ink" onClick={() => navigate("/")}>{t("common.back")}</PrimaryButton>
        </div>
      </Shell>
    );
  }

  return (
    <Shell title={`${t("common.step")} ${step}/${STEPS}`} back>
      <div className="h-[6px] bg-sheet">
        <div className="h-full bg-alarm" style={{ width: `${(step / STEPS) * 100}%` }} />
      </div>

      <div className="space-y-4 p-4">
        {step === 1 ? (
          <>
            <h2 className="text-2xl">{t("need.for_whom")}</h2>
            <PrimaryButton tone="ink" onClick={() => { setForSelf(true); setStep(2); }}>
              {t("need.me")}
            </PrimaryButton>
            <GhostButton onClick={() => { setForSelf(false); setStep(2); }}>
              {t("need.someone")}
            </GhostButton>
          </>
        ) : null}

        {step === 2 ? (
          <>
            <h2 className="text-2xl">{t("need.what")}</h2>
            <ul className="grid gap-[3px] bg-ink p-[3px]">
              {CATEGORIES.map((c) => (
                <li key={c}>
                  <button
                    className="min-h-[60px] w-full px-3 py-2 text-start text-lg font-bold"
                    style={{
                      background: category === c ? "var(--color-signal)" : "var(--color-paper)",
                      color: category === c ? "#fff" : "var(--color-ink)",
                    }}
                    onClick={() => { setCategory(c); setStep(3); }}
                  >
                    {t(`cat.${c}`)}
                  </button>
                </li>
              ))}
            </ul>
          </>
        ) : null}

        {step === 3 ? (
          <>
            <h2 className="text-2xl">{t("need.describe")}</h2>
            <textarea
              className={`${inputClass} min-h-[160px]`}
              placeholder={t("need.describe_placeholder")}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <PrimaryButton tone="ink" onClick={() => setStep(4)}>{t("common.next")}</PrimaryButton>
          </>
        ) : null}

        {step === 4 ? (
          <>
            <Field label={t("need.address")}>
              <input
                className={inputClass}
                list="streets"
                placeholder={t("need.address_placeholder")}
                value={address}
                onChange={(e) => setAddress(e.target.value)}
              />
              <datalist id="streets">
                {streets.map((s) => <option key={s} value={s} />)}
              </datalist>
            </Field>
            <Field label={t("need.floor")}>
              <input
                className={inputClass}
                placeholder={t("need.floor_placeholder")}
                value={floor}
                onChange={(e) => setFloor(e.target.value)}
              />
            </Field>
            <PrimaryButton tone="ink" onClick={() => setStep(5)}>{t("common.next")}</PrimaryButton>
          </>
        ) : null}

        {step === 5 ? (
          <>
            <h2 className="text-2xl">{t("need.alone")}</h2>
            <div className="grid grid-cols-3 gap-[3px] bg-ink p-[3px]">
              {[
                { label: t("common.yes"), value: true },
                { label: t("common.no"), value: false },
                { label: t("common.unknown"), value: null },
              ].map((option) => (
                <button
                  key={String(option.value)}
                  className="min-h-[60px] px-2 py-2 text-lg font-bold"
                  style={{
                    background: alone === option.value ? "var(--color-signal)" : "var(--color-paper)",
                    color: alone === option.value ? "#fff" : "var(--color-ink)",
                  }}
                  onClick={() => setAlone(option.value)}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <Field label={t("need.age")} hint={t("common.optional")}>
              <input className={inputClass} inputMode="numeric" value={age} onChange={(e) => setAge(e.target.value)} />
            </Field>
            <Field label={t("need.language")}>
              <select className={inputClass} value={personLang} onChange={(e) => setPersonLang(e.target.value as typeof lang)}>
                {LANGS.map((l) => <option key={l.code} value={l.code}>{l.native}</option>)}
              </select>
            </Field>
            <PrimaryButton tone="ink" onClick={() => setStep(6)}>{t("common.next")}</PrimaryButton>
          </>
        ) : null}

        {step === 6 ? (
          <>
            <Field label={t("need.contact")} hint={t("common.optional")}>
              <input className={inputClass} inputMode="tel" value={contact} onChange={(e) => setContact(e.target.value)} />
            </Field>
            <label className="flex items-start gap-3 border-[3px] border-ink bg-paper p-3">
              <input
                type="checkbox"
                className="mt-1 h-7 w-7 flex-none"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              <span className="whitespace-pre-line text-base font-bold">{t("need.consent")}</span>
            </label>
            {error ? <p className="border-[3px] border-alarm bg-paper p-3 font-bold">{error}</p> : null}
            <PrimaryButton tone="alarm" disabled={!consent || busy} onClick={() => void submit()}>
              {busy ? t("common.sending") : t("need.submit")}
            </PrimaryButton>
          </>
        ) : null}

        {step > 1 ? (
          <button className="min-h-[52px] w-full font-bold text-muted" onClick={() => setStep(step - 1)}>
            {t("common.back")}
          </button>
        ) : null}
      </div>
    </Shell>
  );
}
