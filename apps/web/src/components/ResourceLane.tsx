import { useT } from "../i18n";
import { hhmm, minutesBetween } from "../lib/time";
import type { Activity } from "../lib/types";
import type { Scale } from "./TimelineRow";

/** One resource with its assignments; overlapping slots on capacity-one resources are flagged. */
export function ResourceLane({ name, capacity, activities, zone, scale }: {
  name: string; capacity: number; activities: Activity[]; zone: string; scale: Scale;
}) {
  const { t } = useT();
  const items = activities
    .filter((a) => a.published?.start && a.published.end && a.state !== "CANCELLED")
    .map((a) => ({ activity: a, start: a.published!.start!, end: a.published!.end! }))
    .sort((a, b) => (a.start < b.start ? -1 : 1));
  const collisions = new Set<string>();
  for (const x of items) {
    const overlapping = items.filter((y) => y.start < x.end && x.start < y.end).length;
    if (overlapping > capacity) collisions.add(x.activity.key);
  }
  return (
    <div className="lane" data-testid={`lane-${name}`}>
      <div className="lane-name">{name}</div>
      <div className="timeline-track" style={{ width: scale.minutes * scale.pxPerMinute }}>
        {items.map(({ activity: a, start, end }) => (
          <div key={a.key} className={`bar lane-bar ${collisions.has(a.key) ? "collision" : ""}`}
            title={`${a.title} ${hhmm(start, zone)}–${hhmm(end, zone)}`}
            style={{ left: minutesBetween(scale.start, start) * scale.pxPerMinute,
              width: Math.max(minutesBetween(start, end) * scale.pxPerMinute, 4) }}>
            <span className="lane-text">{a.title}{collisions.has(a.key) ? ` · ⚠ ${t("plan.collision")}` : ""}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
