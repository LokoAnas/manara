import { useEffect, useState } from "react";

import { getNotices, type Notice } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { Aushang, AudioButton } from "../components/ui";
import { Shell } from "../components/Shell";

export function Notices() {
  const { t, lang } = useI18n();
  const [notices, setNotices] = useState<Notice[]>([]);
  const [cached, setCached] = useState(false);

  useEffect(() => {
    getNotices(lang)
      .then((data) => {
        setNotices(data.notices);
        setCached(data.cached);
      })
      .catch(() => undefined);
  }, [lang]);

  return (
    <Shell title={t("notices.title")} back>
      <div className="space-y-4 p-4">
        {cached ? <p className="bg-beacon p-2 text-base font-bold">{t("common.offline")}</p> : null}
        {notices.length === 0 ? <p className="text-lg">{t("notices.empty")}</p> : null}
        {notices.map((notice) => (
          <Aushang key={notice.id} number={notice.number} label={t("notices.number")} tone={notice.kind}>
            <p className="mt-3 whitespace-pre-line text-xl leading-snug">{notice.text}</p>
            <p className="tnum mt-2 text-base text-muted">{notice.created_at.slice(11, 16)}</p>
            <div className="mt-3">
              <AudioButton src={notice.audio_url} label={t("ask.play")} />
            </div>
          </Aushang>
        ))}
      </div>
    </Shell>
  );
}
