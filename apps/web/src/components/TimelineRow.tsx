import { Pencil } from "lucide-react";
import { useT } from "../i18n";
import { hhmm, minutesBetween } from "../lib/time";
import type { Activity } from "../lib/types";
import { cn } from "../lib/utils";
import { FixedBadge } from "./FixedBadge";
import { ForecastChip } from "./ForecastChip";
import { Button } from "./ui/button";

export interface Scale { start: string; minutes: number; pxPerMinute: number }

/** Hour grid behind bars (one line per 60 minutes at the current zoom). */
export function trackStyle(scale: Scale): React.CSSProperties {
  const hour = 60 * scale.pxPerMinute;
  return {
    width: scale.minutes * scale.pxPerMinute,
    backgroundImage: `repeating-linear-gradient(90deg, transparent 0 ${hour - 1}px, var(--border) ${hour - 1}px ${hour}px)`,
  };
}

/** One activity on the timeline: bar plus duration, place, people, padlock and slack. */
export function TimelineRow({ activity, zone, scale, slack, onEdit, onDragTo }: {
  activity: Activity; zone: string; scale: Scale; slack?: number | null;
  onEdit?: (a: Activity) => void; onDragTo?: (a: Activity, deltaMinutes: number) => void;
}) {
  const { t } = useT();
  const slot = activity.published;
  const left = slot?.start ? minutesBetween(scale.start, slot.start) * scale.pxPerMinute : 0;
  const width = slot?.start && slot.end ? Math.max(minutesBetween(slot.start, slot.end) * scale.pxPerMinute, 4) : 0;
  const forecast = activity.forecast;
  const fLeft = forecast?.start ? minutesBetween(scale.start, forecast.start) * scale.pxPerMinute : 0;
  const fWidth = forecast?.start && forecast.end ? minutesBetween(forecast.start, forecast.end) * scale.pxPerMinute : 0;

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!onDragTo || activity.fixed) return;
    const x0 = e.clientX;
    const target = e.currentTarget;
    target.setPointerCapture(e.pointerId);
    const up = (ev: PointerEvent) => {
      target.removeEventListener("pointerup", up);
      const delta = Math.round((ev.clientX - x0) / scale.pxPerMinute / 5) * 5;
      if (delta !== 0) onDragTo(activity, delta);  // opens the same preview/validation as keyboard edits
    };
    target.addEventListener("pointerup", up);
  };

  return (
    <div className="grid grid-cols-1 items-center gap-2 border-b py-1 min-[601px]:grid-cols-[minmax(220px,320px)_auto_auto]"
      data-testid={`row-${activity.key}`} data-state={activity.state}>
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <strong>{activity.title}</strong>
          <FixedBadge fixed={activity.fixed} />
          <ForecastChip activity={activity} />
        </div>
        <div className="text-sm text-muted-foreground">
          <span data-testid={`time-${activity.key}`}>{hhmm(slot?.start, zone)}–{hhmm(slot?.end, zone)}</span>
          {" · "}{activity.minutes} min
          {activity.zone ? ` · ${activity.zone}` : ""}
          {activity.resources.length ? ` · ${activity.resources.map((r) => r.name).join(", ")}` : ""}
          {slack != null ? ` · ${t("plan.slack", { count: slack })}` : ""}
          {!slot ? ` · ${t("plan.noSlot")}` : ""}
        </div>
      </div>
      <div className="relative h-7 max-[600px]:hidden" style={trackStyle(scale)} aria-hidden="true">
        {forecast && forecast.delayMinutes > 0 && fWidth > 0 && (
          <div className="absolute top-1 h-5 rounded border-2 border-dashed border-destructive" style={{ left: fLeft, width: fWidth }} />
        )}
        {slot && (
          <div style={{ left, width }} onPointerDown={onPointerDown}
            className={cn("absolute top-1 h-5 touch-none rounded bg-[#1f6f5c]",
              onDragTo && !activity.fixed && "cursor-grab",
              activity.fixed && "border-2 border-ink bg-gold",
              activity.state === "ACTIVE" && "border-2 border-ink bg-mint",
              activity.state === "DONE" && "bg-[#9fb3ad]")} />
        )}
      </div>
      {onEdit && (
        <Button type="button" variant="outline" className="no-print justify-self-start" onClick={() => onEdit(activity)}
          aria-label={`${t("plan.edit")}: ${activity.title}`}>
          <Pencil aria-hidden="true" />{t("plan.edit")}
        </Button>
      )}
    </div>
  );
}
