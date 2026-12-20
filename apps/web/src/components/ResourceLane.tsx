import { AlertTriangle } from "lucide-react";
import { useT } from "../i18n";
import { hhmm, minutesBetween } from "../lib/time";
import type { Activity } from "../lib/types";
import { cn } from "../lib/utils";
import { trackStyle, type Scale } from "./TimelineRow";

/** One resource with its assignments; overlapping slots beyond capacity are flagged (icon + text, not color alone). */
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
    <div className="grid grid-cols-1 items-center gap-2 py-1 min-[601px]:grid-cols-[160px_auto]" data-testid={`lane-${name}`}>
      <div className="font-medium">{name}</div>
      <div className="relative h-7" style={trackStyle(scale)}>
        {items.map(({ activity: a, start, end }) => (
          <div key={a.key} title={`${a.title} ${hhmm(start, zone)}–${hhmm(end, zone)}`}
            className={cn("absolute top-1 flex h-5 items-center gap-1 overflow-hidden whitespace-nowrap rounded bg-[#1f6f5c] px-1 text-xs text-white",
              collisions.has(a.key) && "bg-destructive outline-2 outline-ink")}
            style={{ left: minutesBetween(scale.start, start) * scale.pxPerMinute,
              width: Math.max(minutesBetween(start, end) * scale.pxPerMinute, 4) }}>
            {collisions.has(a.key) && <AlertTriangle className="size-3 shrink-0" aria-hidden="true" />}
            <span>{a.title}{collisions.has(a.key) ? ` · ${t("plan.collision")}` : ""}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
