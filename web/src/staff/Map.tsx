import { useState } from "react";
import berlin from "./berlin-districts.json";
import { useStaffI18n } from "./i18n";
import type { Helper, Need, Overview, Task } from "./types";

const URGENCY: Record<string, string> = {
  critical: "var(--color-alarm)",
  high: "var(--color-beacon)",
  normal: "#4d8ce8",
  low: "var(--color-night-muted)",
};

// Simplified ALKIS Berlin Bezirke geometry (dl-de-zero-2.0).
// https://daten.berlin.de/datensaetze/alkis-berlin-bezirke-wfs-ced31d7d
const [min_lon, min_lat, max_lon, max_lat] = berlin.bbox;
const berlinBounds = { min_lon, min_lat, max_lon, max_lat };

export function MapPanel({
  map,
  needs,
  helpers,
  tasks,
}: {
  map: Overview["map"];
  needs: Need[];
  helpers: Helper[];
  tasks: Task[];
}) {
  const { t } = useStaffI18n();
  const [citywide, setCitywide] = useState(false);
  // No street data: fall back to the city outline instead of an empty panel.
  const localBounds = citywide ? null : map.bbox;
  const box = localBounds ?? berlinBounds;

  const W = 560;
  const H = 420;
  const pad = 28;
  const centerLon = (box.min_lon + box.max_lon) / 2;
  const centerLat = (box.min_lat + box.max_lat) / 2;
  const longitudeScale = Math.cos((centerLat * Math.PI) / 180);
  const scale = Math.min(
    (W - pad * 2) / Math.max((box.max_lon - box.min_lon) * longitudeScale, 0.001),
    (H - pad * 2) / Math.max(box.max_lat - box.min_lat, 0.001),
  );
  const x = (lon: number) => W / 2 + (lon - centerLon) * longitudeScale * scale;
  const y = (lat: number) => H / 2 - (lat - centerLat) * scale;

  const placed = needs.filter((n) => n.lat != null && n.lon != null);
  const helpersPlaced = helpers.filter((h) => h.lat != null && h.lon != null);
  const lines = tasks
    .map((task) => {
      const helper = helpers.find((h) => h.public_code === task.helper_code);
      if (helper?.lat == null || helper.lon == null || task.need_lat == null || task.need_lon == null) return null;
      return { id: task.id, x1: x(helper.lon), y1: y(helper.lat), x2: x(task.need_lon), y2: y(task.need_lat) };
    })
    .filter(Boolean) as { id: number; x1: number; y1: number; x2: number; y2: number }[];

  return (
    <>
      {map.bbox && (
        <div className="flex flex-wrap gap-2 p-2 text-sm" role="group" aria-label={t("Kartenausschnitt")}>
          {[{ citywide: false, label: "Einsatzgebiet" }, { citywide: true, label: "Ganz Berlin" }].map((view) => (
            <button
              key={view.label}
              type="button"
              aria-pressed={citywide === view.citywide}
              className="border border-night-rule px-2 py-1 aria-pressed:border-beacon aria-pressed:text-beacon"
              onClick={() => setCitywide(view.citywide)}
            >
              {t(view.label)}
            </button>
          ))}
        </div>
      )}
      <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full overflow-hidden" role="img" aria-label={t(localBounds ? "Lagekarte des Einsatzgebiets" : "Lagekarte der Berliner Bezirke")}>
        <rect width={W} height={H} fill="var(--color-panel)" />
        {Object.entries(berlin.districts).map(([district, rings]) => (
          <path
            key={district}
            d={rings.map((ring) => `M${ring.map(([lon, lat]) => `${x(lon).toFixed(1)},${y(lat).toFixed(1)}`).join("L")}Z`).join("")}
            fill="var(--color-night-rule)"
            fillOpacity="0.35"
            fillRule="evenodd"
            stroke="var(--color-night-muted)"
            strokeOpacity="0.65"
          >
            <title>{district}</title>
          </path>
        ))}

        {lines.map((line) => (
          <line
            key={line.id}
            x1={line.x1}
            y1={line.y1}
            x2={line.x2}
            y2={line.y2}
            stroke="var(--color-beacon)"
            strokeWidth="1.5"
            strokeDasharray="4 3"
            opacity="0.8"
          />
        ))}

        {helpersPlaced.map((helper) => (
          <circle
            key={`h${helper.id}`}
            cx={x(helper.lon!)}
            cy={y(helper.lat!)}
            r="6"
            fill="none"
            stroke={helper.status === "busy" ? "var(--color-beacon)" : "#5fd08a"}
            strokeWidth="2.5"
          />
        ))}

        {placed.map((need) => (
          <g key={`n${need.id}`}>
            <rect
              x={x(need.lon!) - 5}
              y={y(need.lat!) - 5}
              width="10"
              height="10"
              fill={URGENCY[need.urgency]}
            />
            {need.urgency === "critical" ? (
              <rect
                x={x(need.lon!) - 10}
                y={y(need.lat!) - 10}
                width="20"
                height="20"
                fill="none"
                stroke="var(--color-alarm)"
                strokeWidth="1.5"
              />
            ) : null}
          </g>
        ))}

        <g>
          <path
            d={`M ${x(map.leuchtturm.lon)} ${y(map.leuchtturm.lat) - 13} L ${x(map.leuchtturm.lon) + 8} ${y(map.leuchtturm.lat) + 7} L ${x(map.leuchtturm.lon) - 8} ${y(map.leuchtturm.lat) + 7} Z`}
            fill="#fff"
          />
          <text
            x={x(map.leuchtturm.lon)}
            y={y(map.leuchtturm.lat) + 22}
            textAnchor="middle"
            fill="#fff"
            fontSize="11"
            fontWeight="700"
          >
            Leuchtturm
          </text>
        </g>
      </svg>
      <p className="px-2 py-1 text-xs text-night-muted">
        {t("Bezirksgrenzen")} · Geoportal Berlin / ALKIS
      </p>
    </>
  );
}
