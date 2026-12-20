import { useT } from "../i18n";
import type { Activity } from "../lib/types";

export function ForecastChip({ activity }: { activity: Activity }) {
  const { t } = useT();
  const f = activity.forecast;
  if (!f || activity.state === "DONE" || activity.state === "CANCELLED") return null;
  if (activity.state === "ACTIVE" && activity.forecastEnd && activity.published?.end) {
    // running work: compare the reported end with the published end
    const over = Math.round((new Date(activity.forecastEnd).getTime() - new Date(activity.published.end).getTime()) / 60000);
    if (over > 0) return <span className="badge warn"><span aria-hidden="true">⏱</span>{t("live.overrun", { count: over })}</span>;
  }
  if (f.fixedAtRisk) return <span className="badge danger"><span aria-hidden="true">⚠</span>{t("forecast.atRisk")}</span>;
  if (f.delayMinutes > 0) {
    return <span className="badge warn"><span aria-hidden="true">⏱</span>{t("live.delay", { count: f.delayMinutes })}</span>;
  }
  return <span className="badge ok"><span aria-hidden="true">✓</span>{t("forecast.onTime")}</span>;
}
