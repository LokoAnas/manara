import { useI18n } from "../lib/i18n";
import { Shell } from "../components/Shell";

export function Info() {
  const { t } = useI18n();
  const sections = [
    { key: "info.where", body: "info.where_text", stripe: "var(--color-signal)" },
    { key: "info.offers", body: "info.offers_text", stripe: "var(--color-beacon)" },
    { key: "info.emergency", body: "info.emergency_text", stripe: "var(--color-alarm)" },
    { key: "info.neighbours", body: "info.neighbours_text", stripe: "var(--color-go)" },
  ];
  return (
    <Shell title={t("info.title")} back>
      <div className="space-y-[3px] bg-ink">
        {sections.map((section) => (
          <section key={section.key} className="flex bg-paper">
            <span className="stripe" style={{ background: section.stripe }} aria-hidden />
            <div className="p-4">
              <h2 className="text-xl">{t(section.key)}</h2>
              <p className="mt-2 whitespace-pre-line text-lg leading-snug">{t(section.body)}</p>
            </div>
          </section>
        ))}
      </div>
    </Shell>
  );
}
