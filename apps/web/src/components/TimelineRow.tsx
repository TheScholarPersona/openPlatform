import { useT } from "../i18n";
import { hhmm, minutesBetween } from "../lib/time";
import type { Activity } from "../lib/types";
import { FixedBadge } from "./FixedBadge";
import { ForecastChip } from "./ForecastChip";

export interface Scale { start: string; minutes: number; pxPerMinute: number }

/** One activity on the timeline: bar plus duration, place, people, padlock and slack. */
export function TimelineRow({ activity, zone, scale, slack, onEdit, onDragTo, dark }: {
  activity: Activity; zone: string; scale: Scale; slack?: number | null; dark?: boolean;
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
    <div className="timeline-row" data-testid={`row-${activity.key}`} data-state={activity.state}>
      <div className="timeline-label">
        <div className="row">
          <strong>{activity.title}</strong>
          <FixedBadge fixed={activity.fixed} />
          <ForecastChip activity={activity} />
        </div>
        <div className="muted small">
          <span data-testid={`time-${activity.key}`}>{hhmm(slot?.start, zone)}–{hhmm(slot?.end, zone)}</span>
          {" · "}{activity.minutes} min
          {activity.zone ? ` · ${activity.zone}` : ""}
          {activity.resources.length ? ` · ${activity.resources.map((r) => r.name).join(", ")}` : ""}
          {slack != null ? ` · ${t("plan.slack", { count: slack })}` : ""}
          {!slot ? ` · ${t("plan.noSlot")}` : ""}
        </div>
      </div>
      <div className="timeline-track" style={{ width: scale.minutes * scale.pxPerMinute }} aria-hidden="true">
        {forecast && forecast.delayMinutes > 0 && fWidth > 0 && (
          <div className="bar forecast" style={{ left: fLeft, width: fWidth }} />
        )}
        {slot && (
          <div className={`bar ${activity.fixed ? "fixed" : ""} ${activity.state.toLowerCase()} ${dark ? "dark" : ""}`}
            style={{ left, width }} onPointerDown={onPointerDown} />
        )}
      </div>
      {onEdit && (
        <button type="button" className="no-print" onClick={() => onEdit(activity)}
          aria-label={`${t("plan.edit")}: ${activity.title}`}>{t("plan.edit")}</button>
      )}
    </div>
  );
}
