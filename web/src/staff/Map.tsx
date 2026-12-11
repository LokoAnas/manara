import { useStaffI18n } from "./i18n";
import type { Helper, Need, Overview, Task } from "./types";

const URGENCY: Record<string, string> = {
  critical: "var(--color-alarm)",
  high: "var(--color-beacon)",
  normal: "#4d8ce8",
  low: "var(--color-night-muted)",
};

/**
 * No internet means no map tiles. This is a plain lat/lon scatter over the
 * bounding box of streets.csv: needs by urgency, helpers as rings, confirmed
 * tasks as lines, the Leuchtturm as the anchor.
 */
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
  const box = map.bbox;
  if (!box) return <p className="p-4 text-night-muted">{t("Keine Straßendaten geladen.")}</p>;

  const W = 560;
  const H = 420;
  const pad = 18;
  const spanLon = box.max_lon - box.min_lon || 1;
  const spanLat = box.max_lat - box.min_lat || 1;
  const x = (lon: number) => pad + ((lon - box.min_lon) / spanLon) * (W - pad * 2);
  const y = (lat: number) => H - pad - ((lat - box.min_lat) / spanLat) * (H - pad * 2);

  const placed = needs.filter((n) => n.lat != null && n.lon != null);
  const helpersPlaced = helpers.filter((h) => h.lat != null && h.lon != null);
  const lines = tasks
    .map((task) => {
      const helper = helpers.find((h) => h.public_code === task.helper_code);
      if (!helper?.lat || !helper?.lon || task.need_lat == null || task.need_lon == null) return null;
      return { id: task.id, x1: x(helper.lon), y1: y(helper.lat), x2: x(task.need_lon), y2: y(task.need_lat) };
    })
    .filter(Boolean) as { id: number; x1: number; y1: number; x2: number; y2: number }[];

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={t("Lagekarte")}>
      <rect width={W} height={H} fill="var(--color-panel)" />
      {[0.25, 0.5, 0.75].map((f) => (
        <g key={f} stroke="var(--color-night-rule)" strokeWidth="1">
          <line x1={pad + f * (W - pad * 2)} y1={pad} x2={pad + f * (W - pad * 2)} y2={H - pad} />
          <line x1={pad} y1={pad + f * (H - pad * 2)} x2={W - pad} y2={pad + f * (H - pad * 2)} />
        </g>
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
  );
}
