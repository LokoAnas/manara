import { useState } from "react";

import { useStaffI18n } from "./i18n";
import { LangToggle } from "./panels";

export function Login({ onPin }: { onPin: (pin: string) => void }) {
  const { t } = useStaffI18n();
  const [pin, setPin] = useState("");
  const [error, setError] = useState(false);

  const submit = async () => {
    const res = await fetch("/api/staff/power", { headers: { "X-Staff-Pin": pin } });
    if (res.ok) {
      sessionStorage.setItem("lf.pin", pin);
      onPin(pin);
    } else {
      setError(true);
    }
  };

  return (
    <div className="on-night flex min-h-screen items-center justify-center bg-night p-6 text-night-ink">
      <div className="w-full max-w-sm">
        <div className="beam mb-6 h-[6px]" aria-hidden />
        <div className="flex items-start gap-3">
          <h1 className="text-3xl">{t("Leitstelle")}</h1>
          <span className="ms-auto">
            <LangToggle />
          </span>
        </div>
        <p className="mt-1 text-night-muted">{t("Leuchtfeuer · Zugang nur für Personal")}</p>
        <input
          className="tnum mt-6 w-full border-[3px] border-night-rule bg-panel px-4 py-4 text-3xl tracking-[0.3em] outline-none focus:border-beacon"
          type="password"
          inputMode="numeric"
          placeholder="PIN"
          value={pin}
          onChange={(e) => {
            setPin(e.target.value);
            setError(false);
          }}
          onKeyDown={(e) => e.key === "Enter" && void submit()}
        />
        {error ? <p className="mt-3 font-bold text-alarm">{t("PIN stimmt nicht.")}</p> : null}
        <button
          className="mt-4 w-full bg-beacon py-4 text-xl font-extrabold text-ink"
          onClick={() => void submit()}
        >
          {t("Anmelden")}
        </button>
      </div>
    </div>
  );
}
